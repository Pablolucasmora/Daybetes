"""Queries for the `manual_intake` table (H1, H3, H4, H5, H7, H11, H16 of
audit/audits/audit_manual_intake.md).

Visibility and ownership always travel inside the SQL: there is no prior
Python check that could diverge from the database rule (§11.4). The partial
unique indexes are the authority on uniqueness (§6.1), and their violation is
translated to `ConflictError` without revealing other users' data (§6.2).
A quick add (is_quick_add) only exists through its portion: no function here
returns, edits, archives or publishes it (code_conventions.md §11.2.3).
"""

from psycopg import sql
from psycopg.errors import UniqueViolation

from DayBetes_food.database.mappers import manual_intake_read_from_row
from DayBetes_food.database.queries.crud import (
    _pg_trgm_enabled,
    RawSQL,
    _build_fuzzy_search,
    _build_update_query,
    _execute_query,
    _execute_query_many,
    _food_visibility_sql,
)
from DayBetes_food.domain.constants import PortionOrigin
from DayBetes_food.domain.food import normalize_food_text
from DayBetes_food.domain.manual_intake import (
    MANUAL_INTAKE_NAME_MAX_LENGTH,
    ManualIntakeCreate,
    ManualIntakeRead,
    ManualIntakeUpdate,
)
from DayBetes_food.errors import ConflictError, NotFoundError

_MANUAL_INTAKE_COLUMNS = """
    entity.id, entity.created_by, entity.origin_root_id, entity.name, entity.description,
    entity.subtype, entity.origin, entity.default_portion,
    entity.calories_100g, entity.carbs_100g, entity.sugars_100g, entity.fats_100g,
    entity.saturated_100g, entity.proteins_100g, entity.fiber_100g,
    entity.caffeine, entity.alcohol, entity.glycemic_index, entity.ig_confidence,
    entity.macros_confidence, entity.macros_source, entity.default_amount_method, entity.serving_method,
    entity.is_quick_add, entity.needs_review, entity.is_published, entity.created_at, entity.updated_at, entity.deleted_at,
    entity.estimate_basis, entity.estimate_reference_id,
    EXISTS (SELECT 1 FROM user_favorites uf
            WHERE uf.user_id = %(visibility_user_id)s AND uf.manual_intake_id = entity.id) AS is_favorite,
    (entity.created_by = %(visibility_user_id)s AND entity.deleted_at IS NULL) AS can_edit,
    (entity.deleted_at IS NULL AND (entity.is_published OR entity.created_by = %(visibility_user_id)s)) AS is_listable
"""
_MANUAL_INTAKE_FROM = "FROM manual_intake entity"

_MANUAL_INTAKE_CREATE_COLUMNS = (
    "created_by",
    "origin_root_id",
    "name",
    "description",
    "subtype",
    "origin",
    "default_portion",
    "calories_100g",
    "carbs_100g",
    "sugars_100g",
    "fats_100g",
    "saturated_100g",
    "proteins_100g",
    "fiber_100g",
    "caffeine",
    "alcohol",
    "glycemic_index",
    "ig_confidence",
    "macros_confidence",
    "macros_source",
    "default_amount_method",
    "serving_method",
    "is_quick_add",
    "needs_review",
    "estimate_basis",
    "estimate_reference_id",
)

# §6.2: never reveals another user's personal data.
_MANUAL_INTAKE_UNIQUE_MESSAGES = {
    "uq_manual_intake_personal_name_origin": "You already have a dish with that name and origin.",
    "uq_manual_intake_published_name_origin": "A published dish with that name and origin already exists.",
}

# A quick add is never editable, archivable or publishable (§11.2.3).
_OWNER_WRITABLE = (
    "manual_intake.created_by = %(user_id)s "
    "AND manual_intake.deleted_at IS NULL "
    "AND NOT manual_intake.is_quick_add"
)


def _conflict_from(exc: UniqueViolation) -> ConflictError:
    name = getattr(exc.diag, "constraint_name", None)
    return ConflictError(_MANUAL_INTAKE_UNIQUE_MESSAGES.get(name, "That dish already exists."))


def _nutrient_params(nutrients) -> dict:
    return {
        "calories_100g": nutrients.calories_100g,
        "carbs_100g": nutrients.carbs_100g,
        "sugars_100g": nutrients.sugars_100g,
        "fats_100g": nutrients.fats_100g,
        "saturated_100g": nutrients.saturated_100g,
        "proteins_100g": nutrients.proteins_100g,
        "fiber_100g": nutrients.fiber_100g,
        "caffeine": nutrients.caffeine,
        "alcohol": nutrients.alcohol,
    }


def _editable_fields(payload: ManualIntakeCreate | ManualIntakeUpdate) -> dict:
    return {
        "name": payload.name,
        "description": payload.description,
        "subtype": payload.subtype,
        "origin": payload.origin,
        "default_portion": payload.default_portion,
        "glycemic_index": payload.glycemic_index.value if payload.glycemic_index else None,
        "ig_confidence": payload.ig_confidence,
        "macros_confidence": payload.macros_confidence,
        "macros_source": payload.macros_source.value if payload.macros_source is not None else None,
        "default_amount_method": (
            payload.default_amount_method.value if payload.default_amount_method is not None else None
        ),
        "serving_method": payload.serving_method.value if payload.serving_method is not None else None,
        **_nutrient_params(payload.nutrients),
    }


def create_manual_intake(connection, payload: ManualIntakeCreate, commit: bool = True) -> int:
    """Insert a new dish, personal by default (no is_published, §11.4.1).

    Repeating the same insert of a reusable dish -> UniqueViolation -> 409
    (§9.6). A quick add never collides: it is outside the unique indexes.
    """
    params = {
        "created_by": payload.created_by,
        "origin_root_id": payload.origin_root_id,
        "is_quick_add": payload.is_quick_add,
        "needs_review": payload.needs_review,
        "estimate_basis": payload.estimate_basis.value if payload.estimate_basis is not None else None,
        "estimate_reference_id": payload.estimate_reference_id,
        **_editable_fields(payload),
    }
    query = (
        "INSERT INTO manual_intake ("
        + ", ".join(_MANUAL_INTAKE_CREATE_COLUMNS)
        + ") VALUES ("
        + ", ".join(f"%({column})s" for column in _MANUAL_INTAKE_CREATE_COLUMNS)
        + ") RETURNING id;"
    )
    try:
        result = _execute_query(connection, query, params, commit=commit)
    except UniqueViolation as exc:
        raise _conflict_from(exc) from exc
    return result["id"]


def get_manual_intake(connection, user_id: int, manual_intake_id: int) -> ManualIntakeRead | None:
    """Get one visible dish, or None: it does not exist, is not visible or is a
    quick add (§3.3, §5.4). Includes what the viewer retains (archived or
    unpublished but kept in favorites or in one of their recipes)."""
    params = {"manual_intake_id": manual_intake_id, "visibility_user_id": user_id}
    query = f"""
        SELECT {_MANUAL_INTAKE_COLUMNS}
        {_MANUAL_INTAKE_FROM}
        WHERE entity.id = %(manual_intake_id)s
          AND {_food_visibility_sql(PortionOrigin.MANUAL_INTAKE, "entity", include_retained=True)};
    """
    row = _execute_query(connection, query, params, commit=False)
    return manual_intake_read_from_row(row) if row else None


def list_manual_intakes(
    connection,
    user_id: int,
    *,
    search: str | None = None,
    owned_only: bool = False,
    favorites_only: bool = False,
    include_retained: bool = False,
) -> list[ManualIntakeRead]:
    """List the dishes the viewer may see, never quick adds.

    The search matches the name or the origin (decision 2026-10-09).
    `include_retained=True` explicitly includes archived or unpublished dishes
    the viewer keeps in favorites or in one of their recipes (§11.3).
    """
    conditions = [
        _food_visibility_sql(PortionOrigin.MANUAL_INTAKE, "entity", include_retained=include_retained)
    ]
    params = {"visibility_user_id": user_id}
    normalized = (search or "").strip()
    if normalized:
        name_condition, name_params, _ = _build_fuzzy_search(
            connection, "entity.name", normalized, param_prefix="manual_name"
        )
        # The bare column, so the expression matches idx_manual_intake_origin_trgm
        # (lower(origin), §11.7). A NULL origin makes this branch NULL, and the OR
        # then rests on the name alone.
        origin_condition, origin_params, _ = _build_fuzzy_search(
            connection, "entity.origin", normalized, param_prefix="manual_origin"
        )
        conditions.append(f"({name_condition} OR {origin_condition})")
        params.update(name_params)
        params.update(origin_params)
    if favorites_only:
        conditions.append(
            "EXISTS (SELECT 1 FROM user_favorites uf "
            "WHERE uf.user_id = %(visibility_user_id)s AND uf.manual_intake_id = entity.id)"
        )
    if owned_only:
        conditions.append("entity.created_by = %(visibility_user_id)s")
    where_clause = " AND ".join(conditions)
    query = f"""
        SELECT {_MANUAL_INTAKE_COLUMNS}
        {_MANUAL_INTAKE_FROM}
        WHERE {where_clause}
        ORDER BY entity.name, entity.id;
    """
    rows = _execute_query_many(connection, query, params, commit=False)
    return [manual_intake_read_from_row(row) for row in rows]


def update_manual_intake(
    connection, user_id: int, manual_intake_id: int, payload: ManualIntakeUpdate, commit: bool = True
) -> bool:
    """Full replacement of the editable fields of a reusable dish (H1): every
    field that is None is written as NULL.

    Last write wins: the edit replaces every editable field; two tabs editing
    the same dish keep the last save (§6.7 single user, §6.10 documented
    exception for reference data, code_conventions.md §11.2.3). No version
    column. Repeating it -> same final state.
    No row -> NotFoundError (does not exist, is not yours, is archived or is a
    quick add: the same external result, §3.4 and §5.4).
    """
    set_fields = _editable_fields(payload)
    null_fields = {field for field, value in set_fields.items() if value is None}
    query = _build_update_query(
        "manual_intake",
        {**set_fields, "id": manual_intake_id},
        # Saving the owner's edit form is the review of a provisional dish (§11.2.3).
        raw_fields={"updated_at": RawSQL.NOW, "needs_review": RawSQL.FALSE},
        null_fields=null_fields,
        extra_where=sql.SQL(_OWNER_WRITABLE),
    )
    try:
        result = _execute_query(
            connection,
            query,
            {**set_fields, "id": manual_intake_id, "user_id": user_id},
            commit=commit,
        )
    except UniqueViolation as exc:
        raise _conflict_from(exc) from exc
    if result is None:
        raise NotFoundError("Dish not found or no longer editable.")
    return True


def _owned_reusable_exists(connection, user_id: int, manual_intake_id: int, *, active_only: bool) -> bool:
    active = " AND entity.deleted_at IS NULL" if active_only else ""
    row = _execute_query(
        connection,
        "SELECT 1 FROM manual_intake entity "
        "WHERE entity.id = %(manual_intake_id)s AND entity.created_by = %(user_id)s "
        "AND NOT entity.is_quick_add" + active + ";",
        {"manual_intake_id": manual_intake_id, "user_id": user_id},
        commit=False,
    )
    return row is not None


def archive_manual_intake(connection, user_id: int, manual_intake_id: int, commit: bool = True) -> bool:
    """Archive (irreversible, no restore_, §11.2.3).

    Returns True when it archived now, False when it was already archived
    (no-op, §9.6), NotFoundError otherwise (not yours, does not exist or is a
    quick add). Removing it from the owner's favorites is the caller's job, in
    the same transaction.
    """
    query = f"""
        UPDATE manual_intake
        SET deleted_at = NOW(), updated_at = NOW()
        WHERE manual_intake.id = %(manual_intake_id)s
          AND {_OWNER_WRITABLE}
        RETURNING manual_intake.id;
    """
    result = _execute_query(
        connection, query, {"manual_intake_id": manual_intake_id, "user_id": user_id}, commit=commit
    )
    if result is not None:
        return True
    if _owned_reusable_exists(connection, user_id, manual_intake_id, active_only=False):
        return False
    raise NotFoundError("Dish not found.")


def _set_manual_intake_published(
    connection, user_id: int, manual_intake_id: int, published: bool, commit: bool
) -> bool:
    query = f"""
        UPDATE manual_intake
        SET is_published = %(published)s, updated_at = NOW()
        WHERE manual_intake.id = %(manual_intake_id)s
          AND {_OWNER_WRITABLE}
          AND manual_intake.is_published = %(current)s
          AND NOT (%(published)s AND manual_intake.needs_review)
        RETURNING manual_intake.id;
    """
    params = {
        "published": published,
        "current": not published,
        "manual_intake_id": manual_intake_id,
        "user_id": user_id,
    }
    try:
        result = _execute_query(connection, query, params, commit=commit)
    except UniqueViolation as exc:
        raise _conflict_from(exc) from exc
    if result is not None:
        return True
    if published and _needs_review(connection, user_id, manual_intake_id):
        raise ConflictError("Review this dish and save it before publishing it.")
    if _owned_reusable_exists(connection, user_id, manual_intake_id, active_only=True):
        return False
    raise NotFoundError("Dish not found.")


def _needs_review(connection, user_id: int, manual_intake_id: int) -> bool:
    row = _execute_query(
        connection,
        "SELECT 1 FROM manual_intake entity WHERE entity.id = %(manual_intake_id)s "
        "AND entity.created_by = %(user_id)s AND entity.deleted_at IS NULL AND entity.needs_review;",
        {"manual_intake_id": manual_intake_id, "user_id": user_id},
        commit=False,
    )
    return row is not None


def publish_manual_intake(connection, user_id: int, manual_intake_id: int, commit: bool = True) -> bool:
    """Publish an owned, active, still-personal reusable dish.

    Repeating it -> False (already published, idempotent).
    Publishing a duplicate of a published dish -> ConflictError (409).
    """
    return _set_manual_intake_published(connection, user_id, manual_intake_id, True, commit)


def unpublish_manual_intake(connection, user_id: int, manual_intake_id: int, commit: bool = True) -> bool:
    """Unpublish an owned, active, still-published dish.

    Repeating it -> False (already personal, idempotent).
    Unpublishing a duplicate of one of the owner's personal dishes -> ConflictError.
    """
    return _set_manual_intake_published(connection, user_id, manual_intake_id, False, commit)


def _fit_copy_name(base: str, suffix: str) -> str:
    max_base = MANUAL_INTAKE_NAME_MAX_LENGTH - len(suffix)
    return base[:max_base].rstrip() + suffix


def _manual_intake_name_taken(connection, user_id: int, name: str, origin: str | None) -> bool:
    """Same key as uq_manual_intake_personal_name_origin."""
    row = _execute_query(
        connection,
        """
        SELECT 1 FROM manual_intake entity
        WHERE entity.created_by = %(user_id)s
          AND entity.deleted_at IS NULL
          AND NOT entity.is_quick_add
          AND lower(entity.name) = lower(%(name)s)
          AND lower(COALESCE(entity.origin, '')) = lower(COALESCE(%(origin)s, ''))
        LIMIT 1;
        """,
        {"user_id": user_id, "name": name, "origin": origin},
        commit=False,
    )
    return row is not None


def next_manual_intake_copy_name(connection, user_id: int, base_name: str, origin: str | None) -> str:
    """Suggest a free "<base> (copy)" name for the owner (H16, §1.1).

    Only a better error message: if two simultaneous copies compute the same
    name, the partial unique index returns 409. The base is normalized with the
    single normalization of food names (domain/food.py).
    """
    base = normalize_food_text(base_name) or "Dish"
    candidate = _fit_copy_name(base, " (copy)")
    if not _manual_intake_name_taken(connection, user_id, candidate, origin):
        return candidate
    index = 2
    while True:
        candidate = _fit_copy_name(base, f" (copy {index})")
        if not _manual_intake_name_taken(connection, user_id, candidate, origin):
            return candidate
        index += 1


def get_manual_origin_suggestions(
    connection, user_id: int, *, search: str = "", limit: int = 50
) -> list[str]:
    """Distinct origins for the autocomplete (H7, decision 2026-10-09): only
    active dishes of the viewer and published ones; never another user's
    personal dishes nor quick adds, because an origin is often a personal place
    or person ("grandma Geno")."""
    search_condition, search_params, search_order = _build_fuzzy_search(
        connection, "source.name", search
    )
    params = {
        **search_params,
        "visibility_user_id": user_id,
        "limit": max(1, min(int(limit or 50), 500)),
    }
    query = f"""
        WITH source AS (
            SELECT DISTINCT entity.origin AS name
            FROM manual_intake entity
            WHERE {_food_visibility_sql(PortionOrigin.MANUAL_INTAKE, "entity", include_retained=False)}
              AND entity.origin IS NOT NULL
        )
        SELECT source.name
        FROM source
        WHERE {search_condition or "TRUE"}
        ORDER BY {search_order}
        LIMIT %(limit)s;
    """
    rows = _execute_query_many(connection, query, params, commit=False)
    return [str(row["name"]) for row in rows if row and row.get("name")]


# Repetitions (§8.12, decision 2026-11-21): how close a name must be to count.
_REPEAT_NAME_SIMILARITY = 0.5


def count_similar_quick_adds(
    connection, user_id: int, name: str, origin: str | None, days: int
) -> int:
    """The user's quick adds of the last `days` days with a similar name or the
    same origin (§8.12, "Repeticiones"), the new one included. Without pg_trgm
    the name must match ignoring case."""
    if _pg_trgm_enabled(connection):
        name_sql = "similarity(lower(entity.name), lower(%(name)s)) >= %(similarity)s"
    else:
        name_sql = "lower(entity.name) = lower(%(name)s)"
    row = _execute_query(
        connection,
        f"""
        SELECT count(*) AS repeats
        FROM manual_intake entity
        WHERE entity.created_by = %(user_id)s
          AND entity.is_quick_add
          AND entity.created_at >= NOW() - make_interval(days => %(days)s)
          AND ({name_sql}
               OR (%(origin)s::text IS NOT NULL AND lower(entity.origin) = lower(%(origin)s::text)));
        """,
        {"user_id": user_id, "name": name, "origin": origin, "days": days, "similarity": _REPEAT_NAME_SIMILARITY},
        commit=False,
    )
    return int(row["repeats"]) if row else 0


def get_owned_quick_add(connection, user_id: int, manual_intake_id: int) -> ManualIntakeRead | None:
    """One of the user's own quick adds, or None (§11.2.3: it only exists for its owner)."""
    params = {"manual_intake_id": manual_intake_id, "visibility_user_id": user_id}
    row = _execute_query(
        connection,
        f"SELECT {_MANUAL_INTAKE_COLUMNS} {_MANUAL_INTAKE_FROM} "
        "WHERE entity.id = %(manual_intake_id)s AND entity.created_by = %(visibility_user_id)s "
        "AND entity.is_quick_add;",
        params,
        commit=False,
    )
    return manual_intake_read_from_row(row) if row else None


def delete_unused_quick_add(connection, user_id: int, manual_intake_id: int) -> bool:
    """Delete one of the user's quick adds once no portion points at it: it only
    exists through its portion (§11.2.3), so a row whose food was changed
    (frontend §7.1, Change food) leaves nothing behind. False if it is not a
    quick add of theirs or something still uses it.

    The first row of an estimate group leaves its group to the oldest of the
    rest (code §8.12, "Referencias de estimación"), so the group survives."""
    _execute_query(
        connection,
        """
        WITH gone AS (
            SELECT entity.id FROM manual_intake entity
            WHERE entity.id = %(manual_intake_id)s AND entity.created_by = %(user_id)s
              AND entity.is_quick_add AND entity.estimate_reference_id IS NULL
              AND NOT EXISTS (SELECT 1 FROM portion_detail pd WHERE pd.manual_intake_id = entity.id)
        ),
        heir AS (
            SELECT min(member.id) AS id FROM manual_intake member JOIN gone ON member.estimate_reference_id = gone.id
        )
        UPDATE manual_intake member
        SET estimate_reference_id = CASE WHEN member.id = heir.id THEN NULL ELSE heir.id END
        FROM gone, heir
        WHERE member.estimate_reference_id = gone.id
        RETURNING member.id;
        """,
        {"manual_intake_id": manual_intake_id, "user_id": user_id},
        commit=False,
    )
    row = _execute_query(
        connection,
        """
        DELETE FROM manual_intake entity
        WHERE entity.id = %(manual_intake_id)s AND entity.created_by = %(user_id)s AND entity.is_quick_add
          AND NOT EXISTS (SELECT 1 FROM portion_detail pd WHERE pd.manual_intake_id = entity.id)
        RETURNING entity.id;
        """,
        {"manual_intake_id": manual_intake_id, "user_id": user_id},
        commit=False,
    )
    return row is not None


# Rank of each estimate basis in SQL (ESTIMATE_BASIS_RANK): the reference of a
# group is its highest one, and the most recent among equals (code §8.12).
_ESTIMATE_RANK_SQL = (
    "CASE entity.estimate_basis WHEN 'user_corrected' THEN 2 WHEN 'ingredients' THEN 1 ELSE 0 END"
)
_ESTIMATE_GROUP_SQL = "COALESCE(entity.estimate_reference_id, entity.id)"


def list_estimate_references(
    connection, user_id: int, name: str, days: int, limit: int
) -> list[ManualIntakeRead]:
    """The current reference of each of the user's estimate groups with a member
    of the last `days` days whose name is similar to `name` (the Repeticiones
    search, code §8.12), the most recently used first. Without pg_trgm the name
    must match ignoring case."""
    if _pg_trgm_enabled(connection):
        name_sql = "similarity(lower(member.name), lower(%(name)s)) >= %(similarity)s"
    else:
        name_sql = "lower(member.name) = lower(%(name)s)"
    rows = _execute_query_many(
        connection,
        f"""
        SELECT refs.* FROM (
            SELECT DISTINCT ON ({_ESTIMATE_GROUP_SQL}) {_MANUAL_INTAKE_COLUMNS},
                   (SELECT max(last.created_at) FROM manual_intake last
                    WHERE COALESCE(last.estimate_reference_id, last.id) = {_ESTIMATE_GROUP_SQL}) AS last_used_at
            {_MANUAL_INTAKE_FROM}
            WHERE entity.created_by = %(user_id)s AND entity.is_quick_add AND entity.estimate_basis IS NOT NULL
              AND {_ESTIMATE_GROUP_SQL} IN (
                  SELECT COALESCE(member.estimate_reference_id, member.id) FROM manual_intake member
                  WHERE member.created_by = %(user_id)s AND member.is_quick_add
                    AND member.estimate_basis IS NOT NULL
                    AND member.created_at >= NOW() - make_interval(days => %(days)s)
                    AND {name_sql})
            ORDER BY {_ESTIMATE_GROUP_SQL}, {_ESTIMATE_RANK_SQL} DESC, entity.created_at DESC, entity.id DESC
        ) refs
        ORDER BY refs.last_used_at DESC
        LIMIT %(limit)s;
        """,
        {
            "user_id": user_id,
            "visibility_user_id": user_id,
            "name": name,
            "days": days,
            "limit": limit,
            "similarity": _REPEAT_NAME_SIMILARITY,
        },
        commit=False,
    )
    return [manual_intake_read_from_row(row) for row in rows or []]


def get_estimate_reference(connection, user_id: int, quick_add_id: int) -> ManualIntakeRead | None:
    """The current reference of the estimate group of one of the user's quick
    adds (code §8.12), or None if it is not an AI quick add of theirs with a basis."""
    row = _execute_query(
        connection,
        f"""
        SELECT {_MANUAL_INTAKE_COLUMNS}
        {_MANUAL_INTAKE_FROM}
        WHERE entity.created_by = %(user_id)s AND entity.is_quick_add AND entity.estimate_basis IS NOT NULL
          AND {_ESTIMATE_GROUP_SQL} = (
              SELECT COALESCE(chosen.estimate_reference_id, chosen.id) FROM manual_intake chosen
              WHERE chosen.id = %(quick_add_id)s AND chosen.created_by = %(user_id)s
                AND chosen.is_quick_add AND chosen.estimate_basis IS NOT NULL)
        ORDER BY {_ESTIMATE_RANK_SQL} DESC, entity.created_at DESC, entity.id DESC
        LIMIT 1;
        """,
        {"user_id": user_id, "visibility_user_id": user_id, "quick_add_id": quick_add_id},
        commit=False,
    )
    return manual_intake_read_from_row(row) if row else None


def correct_quick_add_estimate(connection, user_id: int, quick_add_id: int, nutrients) -> bool:
    """The user's correction of an AI quick add, through DiaBot (code §8.12): its
    nutrients replaced and its basis `user_corrected`. The only edit of a quick
    add (§11.2.3). False if it is not an AI quick add of theirs."""
    params = {"quick_add_id": quick_add_id, "user_id": user_id, **_nutrient_params(nutrients)}
    columns = ", ".join(f"{field} = %({field})s" for field in _nutrient_params(nutrients))
    row = _execute_query(
        connection,
        f"""
        UPDATE manual_intake
        SET {columns}, estimate_basis = 'user_corrected', updated_at = NOW()
        WHERE id = %(quick_add_id)s AND created_by = %(user_id)s AND is_quick_add
          AND macros_source = 'ai_estimate'
        RETURNING id;
        """,
        params,
        commit=False,
    )
    return row is not None
