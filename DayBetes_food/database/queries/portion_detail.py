"""Queries for the `portion_detail` table.

Rewritten in T2 of `audit/plan.md` (option A, decision 2026-09-22): the unit of
edition is the row (`portion_id`), not a "group". The unique index of
`measurement_conventions.md` 4.6.4 already guarantees one row per
`(plate, origin, preparation)`, so the old group helpers existed only to repair
duplicates the insert no longer creates.

Every function receives `user_id` and enforces ownership inside the SQL
(code_conventions.md 5.3, 6.9): the row is not read and then filtered in
Python. A row that does not exist or does not belong to the user raises
`NotFoundError`.
"""

from psycopg import sql
from psycopg.errors import CheckViolation, ForeignKeyViolation, NumericValueOutOfRange

from DayBetes_food.database.mappers import portion_detail_read_from_row
from DayBetes_food.database.queries.crud import (
    _execute_query,
    _execute_query_many,
)
from DayBetes_food.database.queries.insulin_pen import DEFAULT_RAPID_PEN_SQL
from DayBetes_food.domain.constants import CLEAR, FractionMethod, InsulinMethod, IntakeEventState, PortionDestination, PortionOrigin
from DayBetes_food.domain.insulin import auto_insulin_dose
from DayBetes_food.domain.intake_plate import MAX_EATEN_FRACTION
from DayBetes_food.domain.portion_detail import (
    PORTION_DETAIL_AMOUNT_MAX_G,
    PORTION_DETAIL_OFFSET_MAX_MINUTES,
    PORTION_DETAIL_OFFSET_MIN_MINUTES,
    PortionDetailCreate,
    PortionDetailRead,
    PortionDetailUpdate,
    conservation_applies,
    cooking_applies,
    parse_amount_grams,
    ripeness_applies,
    validate_preparation_choice,
)
from DayBetes_food.errors import NotFoundError, ValidationError


_PREPARATION_FIELDS = ("cooking", "conservation", "final_state", "ripeness")
# The origin of the macros is not a portion field since 2026-10-09: it is the
# food's (measurement §6.11). portion_detail.macros_quality is kept unused.
# amount_method (U2, study §6.3) travels as its code, or None for "not given".
_FLAG_FIELDS = ("amount_method", "is_cooked_weight")

# The split method of two amounts joined into one row, in SQL: the least precise
# (combine_split_methods, study §6.3). `{a}` and `{b}` are column expressions.
_COMBINED_SPLIT_SQL = (
    "CASE WHEN {a} = 'eyeball' OR {b} = 'eyeball' THEN 'eyeball' "
    "ELSE COALESCE({a}, {b}) END"
)

_DESTINATION_TABLE = {
    PortionDestination.INTAKE_EVENT: "intake_event",
    PortionDestination.RECIPE: "recipe",
    PortionDestination.FRIDGE: "fridge",
}

# Explicit column list: the read contract is declared, not inherited from the
# physical table (finding 13).
_PORTION_COLUMNS = """
    pd.id,
    pd.catalog_id,
    pd.manual_intake_id,
    pd.intake_event_id,
    pd.recipe_id,
    pd.fridge_id,
    pd.plate_id,
    pd.recipe_plate_id,
    pd.amount,
    pd.cooking,
    pd.conservation,
    pd.final_state,
    pd.ripeness,
    pd.amount_method,
    pd.split_method,
    pd.is_cooked_weight,
    pd.offset_minutes,
    pd.eaten_at,
    pd.source_fridge_id,
    pd.recipe_group,
    pd.recipe_group_serving_g,
    pd.created_at,
    pd.updated_at,
    COALESCE(c.name, im.name) AS source_name,
    COALESCE(c.default_portion, im.default_portion) AS source_unit_g,
    c.category AS source_category,
    im.subtype AS source_subtype,
    COALESCE(im.is_quick_add, FALSE) AS source_is_quick_add,
    c.cooking_factor AS source_cooking_factor,
    COALESCE(c.macros_source, im.macros_source) AS source_macros_source,
    COALESCE(c.calories_100g, im.calories_100g) AS source_calories_100g,
    COALESCE(c.carbs_100g, im.carbs_100g) AS source_carbs_100g,
    COALESCE(c.sugars_100g, im.sugars_100g) AS source_sugars_100g,
    COALESCE(c.fats_100g, im.fats_100g) AS source_fats_100g,
    COALESCE(c.saturated_100g, im.saturated_100g) AS source_saturated_100g,
    COALESCE(c.proteins_100g, im.proteins_100g) AS source_proteins_100g,
    COALESCE(c.fiber_100g, im.fiber_100g) AS source_fiber_100g,
    COALESCE(c.caffeine, im.caffeine) AS source_caffeine,
    COALESCE(c.alcohol, im.alcohol) AS source_alcohol
"""
_PORTION_FROM = """
    FROM portion_detail pd
    LEFT JOIN catalog c ON pd.catalog_id = c.id
    LEFT JOIN manual_intake im ON pd.manual_intake_id = im.id
"""

# Ownership of the destination arc (5.3, 6.9). Written once: every read and
# mutation appends it to its WHERE, the `fridge` branch included (§11.2.6).
_PORTION_OWNED_BY_USER = """
    AND (
        EXISTS (
            SELECT 1 FROM intake_event ie
            WHERE ie.id = pd.intake_event_id
              AND ie.users_id = %(user_id)s
              AND ie.deleted_at IS NULL
        )
        OR EXISTS (
            SELECT 1 FROM recipe r
            WHERE r.id = pd.recipe_id AND r.users_id = %(user_id)s
        )
        OR EXISTS (
            SELECT 1 FROM fridge f
            WHERE f.id = pd.fridge_id AND f.users_id = %(user_id)s
        )
    )
"""

# Visibility of a recipe portion for reading it (5.4): a published recipe
# (is_published) is readable by anyone, but only its owner may mutate it.
# This fragment is used by list_viewable_recipe_portions and never by a
# mutation.
_PORTION_VISIBLE_RECIPE = """
    AND EXISTS (
        SELECT 1 FROM recipe r
        WHERE r.id = pd.recipe_id
          AND (r.users_id = %(user_id)s OR r.is_published)
    )
"""


def _rows_to_reads(rows) -> list[PortionDetailRead]:
    return [portion_detail_read_from_row(row) for row in (rows or [])]


def _ensure_destination_owned(connection, user_id: int, destination: PortionDestination, destination_id: int) -> None:
    table = _DESTINATION_TABLE.get(destination)
    if table is None:
        raise ValidationError("invalid_destination")
    # An archived event or a closed container takes no new portions (§11.2.6).
    still_open = {
        PortionDestination.INTAKE_EVENT: " AND deleted_at IS NULL",
        PortionDestination.FRIDGE: " AND closed_at IS NULL",
    }.get(destination, "")
    query = sql.SQL(
        "SELECT 1 AS ok FROM {} WHERE id = %(id)s AND users_id = %(user_id)s" + still_open + ";"
    ).format(sql.Identifier(table))
    row = _execute_query(
        connection, query, {"id": destination_id, "user_id": user_id}, commit=False
    )
    if not row:
        raise NotFoundError("portion_destination_not_found")


def _plate_row(connection, plate_id: int):
    return _execute_query(
        connection,
        "SELECT intake_event_id, offset_minutes, eaten_at FROM intake_plate WHERE id = %(plate_id)s;",
        {"plate_id": plate_id},
        commit=False,
    )


def _amount_limit_error(exc: Exception) -> Exception:
    """The sum of a merge is done by the database, so its limit is only known here:
    public message instead of a 500 (§6.2, 4.6.4). Any other violation stays as it is."""
    if isinstance(exc, NumericValueOutOfRange) or (
        getattr(exc.diag, "constraint_name", None) == "ck_portion_detail_amount_range"
    ):
        return ValidationError(
            f"An ingredient cannot have more than {PORTION_DETAIL_AMOUNT_MAX_G:g} g.", fields={"amount": "out_of_range"}
        )
    return exc


_NOT_A_FRUIT = "Ripeness can only be given to a fruit of a meal."


_NOT_STARCHY = "Conservation is only kept for starchy foods, fruit and dishes."
_NO_PREPARATION = "This food takes no cooking or conservation."


def _origin_kind(connection, origin: PortionOrigin, origin_id: int) -> tuple[str | None, str | None]:
    """The `catalog` category and subtype of a portion's food; a dish has neither
    (its subtype does not decide anything here)."""
    if origin is not PortionOrigin.CATALOG:
        return None, None
    row = _execute_query(
        connection,
        "SELECT c.category, c.subtype FROM catalog c WHERE c.id = %(id)s;",
        {"id": origin_id},
        commit=False,
    )
    return (row["category"], row["subtype"]) if row else (None, None)


def _origin_category(connection, origin: PortionOrigin, origin_id: int) -> str | None:
    """The `catalog` category of a portion's food; a dish has none."""
    return _origin_kind(connection, origin, origin_id)[0]


def _ensure_ripeness_applies(connection, destination: PortionDestination, origin: PortionOrigin, origin_id: int) -> None:
    """A ripeness needs a meal portion of a `fruits` food (study §6.3). The CHECK
    covers the destination; the category lives in `catalog`, so it is checked here."""
    if not ripeness_applies(destination, _origin_category(connection, origin, origin_id)):
        raise ValidationError(_NOT_A_FRUIT, fields={"ripeness": "not_a_fruit"})


def _portion_plate_key(portion: PortionDetailRead) -> int | None:
    """The plate that holds the uniqueness key of a portion (4.6.4, 4.7)."""
    return portion.recipe_plate_id if portion.destination is PortionDestination.RECIPE else portion.plate_id


def create_portion_detail(connection, user_id: int, payload: PortionDetailCreate, commit: bool = True) -> int:
    """Insert one portion, merging into an existing row when the key matches (4.6.4).

    The key includes `is_cooked_weight` (decision 2026-09-23). The existing
    row wins: its data quality flags and offset are kept, only `amount` is
    summed (decision 2026-09-19).
    """
    amount = parse_amount_grams(payload.amount)
    cooking = validate_preparation_choice("cooking", payload.cooking)
    conservation = validate_preparation_choice("conservation", payload.conservation)
    final_state = validate_preparation_choice("final_state", payload.final_state)
    ripeness = validate_preparation_choice("ripeness", payload.ripeness)

    origin = PortionOrigin(payload.origin)
    destination = PortionDestination(payload.destination)
    is_event = destination is PortionDestination.INTAKE_EVENT
    is_recipe = destination is PortionDestination.RECIPE

    if is_recipe and payload.recipe_plate_id is None:
        raise ValidationError("recipe_plate_required")
    if not is_recipe and payload.recipe_plate_id is not None:
        raise ValidationError("recipe_plate_only_for_recipe")
    if is_event and payload.plate_id is None:
        raise ValidationError("plate_required")
    if not is_event and payload.plate_id is not None:
        raise ValidationError("plate_only_for_event")
    if (payload.offset_minutes is not None or payload.eaten_at is not None) and not is_event:
        raise ValidationError("offset_only_for_event")
    if payload.source_fridge_id is not None and not is_event:
        raise ValidationError("source_fridge_only_for_event")
    if payload.recipe_group is not None and not is_event:
        raise ValidationError("recipe_group_only_for_event")
    if payload.recipe_group_serving_g is not None and payload.recipe_group is None:
        raise ValidationError("recipe_group_serving_without_group")

    _ensure_destination_owned(connection, user_id, destination, payload.destination_id)
    if ripeness is not None:
        _ensure_ripeness_applies(connection, destination, origin, payload.origin_id)
    # Copies (a container, a recipe, DiaBot) carry the conservation of where the
    # food came from; a food that does not keep one stores none (study §2.1).
    # A food with no preparation (a coffee) stores neither cooking nor
    # conservation, whatever the copy carried (study §2.1, 2026-12-12).
    if cooking is not None or conservation is not None:
        category, subtype = _origin_kind(connection, origin, payload.origin_id)
        if not cooking_applies(origin, category, subtype):
            cooking = conservation = None
        elif conservation is not None and not conservation_applies(origin, category):
            conservation = None

    offset_minutes = payload.offset_minutes
    eaten_at = payload.eaten_at
    if is_event:
        plate = _plate_row(connection, payload.plate_id)
        if not plate or int(plate["intake_event_id"]) != int(payload.destination_id):
            raise NotFoundError("portion_plate_not_found")
        # Neither given: the portion inherits the plate's offset and its exact
        # time together (measurement §4.6.2, §4.5.1).
        if offset_minutes is None and eaten_at is None:
            offset_minutes = plate["offset_minutes"]
            eaten_at = plate["eaten_at"]
    if is_recipe:
        # The composite FK guarantees it; this gives a 404 instead of a violation.
        recipe_plate = _execute_query(
            connection,
            "SELECT 1 AS found FROM recipe_plate rp WHERE rp.id = %(id)s AND rp.recipe_id = %(recipe_id)s;",
            {"id": payload.recipe_plate_id, "recipe_id": payload.destination_id},
            commit=False,
        )
        if recipe_plate is None:
            raise NotFoundError("portion_plate_not_found")

    data = {
        "amount": amount,
        "catalog_id": payload.origin_id if origin is PortionOrigin.CATALOG else None,
        "manual_intake_id": payload.origin_id if origin is PortionOrigin.MANUAL_INTAKE else None,
        "intake_event_id": payload.destination_id if is_event else None,
        "recipe_id": payload.destination_id if destination is PortionDestination.RECIPE else None,
        "fridge_id": payload.destination_id if destination is PortionDestination.FRIDGE else None,
        "plate_id": payload.plate_id,
        "recipe_plate_id": payload.recipe_plate_id,
        "cooking": cooking.value if cooking is not None else None,
        "conservation": conservation.value if conservation is not None else None,
        "final_state": final_state.value if final_state is not None else None,
        "ripeness": ripeness.value if ripeness is not None else None,
        "amount_method": payload.amount_method.value if payload.amount_method is not None else None,
        "split_method": payload.split_method.value if payload.split_method is not None else None,
        "is_cooked_weight": bool(payload.is_cooked_weight),
        "offset_minutes": offset_minutes,
        "eaten_at": eaten_at,
        "source_fridge_id": payload.source_fridge_id,
        "recipe_group": payload.recipe_group,
        "recipe_group_serving_g": payload.recipe_group_serving_g,
    }

    # ON CONFLICT over the partial unique index of 4.6.4 or 4.7: the inference needs
    # to repeat its columns and its WHERE. Fridge portions enter neither index and
    # never merge. Only an event plate has the source container in its key.
    plate_column = "recipe_plate_id" if is_recipe else "plate_id"
    key_columns = f"{plate_column}, catalog_id, manual_intake_id, cooking, conservation, final_state, is_cooked_weight"
    if not is_recipe:
        key_columns += ", source_fridge_id, ripeness, recipe_group"
    conflict = (
        f"ON CONFLICT ({key_columns}) "
        f"WHERE {plate_column} IS NOT NULL "
        "DO UPDATE SET amount = portion_detail.amount + EXCLUDED.amount, "
        f"split_method = {_COMBINED_SPLIT_SQL.format(a='portion_detail.split_method', b='EXCLUDED.split_method')}, "
        "updated_at = NOW()"
    )
    query = f"""
        INSERT INTO portion_detail (
            amount, catalog_id, manual_intake_id,
            intake_event_id, recipe_id, fridge_id, plate_id, recipe_plate_id,
            cooking, conservation, final_state, ripeness,
            amount_method, split_method,
            is_cooked_weight, offset_minutes, eaten_at, source_fridge_id, recipe_group, recipe_group_serving_g
        )
        VALUES (
            %(amount)s, %(catalog_id)s, %(manual_intake_id)s,
            %(intake_event_id)s, %(recipe_id)s, %(fridge_id)s, %(plate_id)s, %(recipe_plate_id)s,
            %(cooking)s, %(conservation)s, %(final_state)s, %(ripeness)s,
            %(amount_method)s, %(split_method)s,
            %(is_cooked_weight)s, %(offset_minutes)s, %(eaten_at)s, %(source_fridge_id)s, %(recipe_group)s,
            %(recipe_group_serving_g)s
        )
        {conflict}
        RETURNING id;
    """
    try:
        result = _execute_query(connection, query, data, commit=commit)
    except (CheckViolation, NumericValueOutOfRange) as exc:
        raise _amount_limit_error(exc) from exc
    except ForeignKeyViolation as exc:
        # The destination or its plate was deleted by another request meanwhile.
        raise NotFoundError("portion_destination_not_found") from exc
    if not result:
        raise NotFoundError("portion_not_found")
    if is_event:
        sync_auto_insulin_dose(connection, int(payload.destination_id), commit=commit)
    return int(result["id"])


def sync_auto_insulin_dose(connection, event_id: int, *, commit: bool = True) -> None:
    """Follow the carbs with `insulin_dose` of a planned meal whose insulin the user
    has not touched yet (measurement_conventions.md §8.2). Called after the foods of
    the meal or their amounts change; turning it on also gives the meal its default
    pen, as ticking the box does (§8.4). A no-op for any other meal.

    The event's owner comes from the row: the caller already resolved the meal
    through its ownership filter."""
    try:
        event = _execute_query(
            connection,
            f"""
            SELECT ie.users_id, ie.insulin_dose, u.auto_insulin_min_carbs
            FROM intake_event ie
            JOIN users u ON u.id = ie.users_id
            WHERE ie.id = %(event_id)s
              AND ie.state = '{IntakeEventState.PLANNED.value}'
              AND ie.insulin_dose_by_user = FALSE
              AND ie.deleted_at IS NULL
              -- No insulin: nothing turns on by itself (frontend_conventions.md §9.28).
              AND u.insulin_method IS DISTINCT FROM '{InsulinMethod.NONE.value}'
            FOR UPDATE OF ie;
            """,
            {"event_id": event_id},
            commit=False,
        )
        if event is not None:
            user_id = int(event["users_id"])
            wanted = auto_insulin_dose(list_portions_by_event(connection, user_id, event_id), event["auto_insulin_min_carbs"])
            if wanted != bool(event["insulin_dose"]):
                _execute_query(
                    connection,
                    f"""
                    UPDATE intake_event
                    SET insulin_dose = %(wanted)s,
                        insulin_pen_id = CASE WHEN %(wanted)s
                            THEN COALESCE(insulin_pen_id, {DEFAULT_RAPID_PEN_SQL})
                            ELSE insulin_pen_id END,
                        updated_at = NOW()
                    WHERE id = %(event_id)s AND insulin_dose_by_user = FALSE
                    RETURNING id;
                    """,
                    {"wanted": wanted, "event_id": event_id, "user_id": user_id, "exclude_pen_id": None},
                    commit=False,
                )
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def get_portion_detail(connection, user_id: int, portion_id: int) -> PortionDetailRead:
    query = f"""
        SELECT {_PORTION_COLUMNS}
        {_PORTION_FROM}
        WHERE pd.id = %(portion_id)s
        {_PORTION_OWNED_BY_USER};
    """
    row = _execute_query(
        connection, query, {"portion_id": portion_id, "user_id": user_id}, commit=False
    )
    if not row:
        raise NotFoundError("portion_not_found")
    return portion_detail_read_from_row(row)


def list_portions_by_event(connection, user_id: int, event_id: int) -> list[PortionDetailRead]:
    query = f"""
        SELECT {_PORTION_COLUMNS}
        {_PORTION_FROM}
        WHERE pd.intake_event_id = %(event_id)s
        {_PORTION_OWNED_BY_USER}
        ORDER BY pd.id;
    """
    rows = _execute_query_many(
        connection, query, {"event_id": event_id, "user_id": user_id}, commit=False
    )
    return _rows_to_reads(rows)


def list_portions_by_events(connection, user_id: int, event_ids: list[int]) -> list[PortionDetailRead]:
    if not event_ids:
        return []
    query = f"""
        SELECT {_PORTION_COLUMNS}
        {_PORTION_FROM}
        WHERE pd.intake_event_id = ANY(%(event_ids)s)
        {_PORTION_OWNED_BY_USER}
        ORDER BY pd.intake_event_id, pd.id;
    """
    rows = _execute_query_many(
        connection, query, {"event_ids": event_ids, "user_id": user_id}, commit=False
    )
    return _rows_to_reads(rows)


def list_portions_by_fridges(connection, user_id: int, fridge_ids: list[int]) -> list[PortionDetailRead]:
    """Content of several containers at once, in insertion order (measurement §4.8.1)."""
    if not fridge_ids:
        return []
    query = f"""
        SELECT {_PORTION_COLUMNS}
        {_PORTION_FROM}
        WHERE pd.fridge_id = ANY(%(fridge_ids)s)
        {_PORTION_OWNED_BY_USER}
        ORDER BY pd.fridge_id, pd.id;
    """
    rows = _execute_query_many(
        connection, query, {"fridge_ids": fridge_ids, "user_id": user_id}, commit=False
    )
    return _rows_to_reads(rows)


def list_viewable_recipe_portions(connection, user_id: int, recipe_id: int) -> list[PortionDetailRead]:
    """Portions of a recipe the user may view, owned or public (5.4).

    A recipe can be published (`is_published`) and therefore not owned by
    the user: showing it, computing its macros, logging it or copying it
    requires viewability, not ownership. Every write still goes through
    a function that checks ownership, so this read cannot mutate anything.
    """
    query = f"""
        SELECT {_PORTION_COLUMNS}
        {_PORTION_FROM}
        JOIN recipe_plate rp ON rp.id = pd.recipe_plate_id
        WHERE pd.recipe_id = %(recipe_id)s
        {_PORTION_VISIBLE_RECIPE}
        ORDER BY rp.position, pd.id;
    """
    rows = _execute_query_many(
        connection, query, {"recipe_id": recipe_id, "user_id": user_id}, commit=False
    )
    return _rows_to_reads(rows)


def update_portion_amount(
    connection,
    user_id: int,
    portion_id: int,
    amount: float,
    commit: bool = True,
    *,
    split_method: FractionMethod | None = None,
) -> None:
    """Write the amount of a portion. With `split_method`, the new amount is what
    stayed after a split (keep part in the fridge, measurement §4.8.5), and the
    portion's split method takes it in (study §6.3)."""
    grams = parse_amount_grams(amount)
    split_sql = _COMBINED_SPLIT_SQL.format(a="pd.split_method", b="%(split_method)s")
    query = f"""
        UPDATE portion_detail pd
        SET amount = %(amount)s, split_method = {split_sql}, updated_at = NOW()
        WHERE pd.id = %(portion_id)s
        {_PORTION_OWNED_BY_USER}
        RETURNING pd.id, pd.intake_event_id;
    """
    result = _execute_query(
        connection,
        query,
        {
            "amount": grams,
            "split_method": split_method.value if split_method is not None else None,
            "portion_id": portion_id,
            "user_id": user_id,
        },
        commit=commit,
    )
    if not result:
        raise NotFoundError("portion_not_found")
    if result["intake_event_id"] is not None:
        sync_auto_insulin_dose(connection, int(result["intake_event_id"]), commit=commit)


def update_portion_offset(
    connection, user_id: int, portion_id: int, offset_minutes, *, eaten_at=None, commit: bool = True
) -> None:
    """Write a portion's offset. `eaten_at` is the exact time it was written as,
    with `offset_minutes` already derived from it; None means minutes and clears
    the time (measurement_conventions.md §4.5.1)."""
    if offset_minutes is not None and not (
        PORTION_DETAIL_OFFSET_MIN_MINUTES <= offset_minutes <= PORTION_DETAIL_OFFSET_MAX_MINUTES
    ):
        raise ValidationError("offset_out_of_range")
    query = f"""
        UPDATE portion_detail pd
        SET offset_minutes = %(offset_minutes)s, eaten_at = %(eaten_at)s, updated_at = NOW()
        WHERE pd.id = %(portion_id)s
        {_PORTION_OWNED_BY_USER}
        RETURNING pd.id;
    """
    result = _execute_query(
        connection,
        query,
        {"offset_minutes": offset_minutes, "eaten_at": eaten_at, "portion_id": portion_id, "user_id": user_id},
        commit=commit,
    )
    if not result:
        raise NotFoundError("portion_not_found")


def update_portion_flag(connection, user_id: int, portion_id: int, field: str, value, commit: bool = True) -> None:
    """Write one data quality field of a portion: `amount_method` (its code or
    None) or `is_cooked_weight`.

    `is_cooked_weight` is part of the uniqueness key (4.6.4, decision
    2026-09-23): if the new value makes the row equal to another one of the
    same plate, the amounts are summed there instead of writing the flag.
    """
    if field not in _FLAG_FIELDS:
        raise ValidationError("invalid_portion_flag")
    if field == "is_cooked_weight":
        current = get_portion_detail(connection, user_id, portion_id)
        _update_cooked_weight(connection, user_id, portion_id, current, bool(value), commit)
        # Raw grams, and so the carbs, follow the flag (measurement §8.2).
        if current.destination is PortionDestination.INTAKE_EVENT:
            sync_auto_insulin_dose(connection, current.destination_id, commit=commit)
        return
    _write_portion_flag(connection, user_id, portion_id, field, value, commit)


def _update_cooked_weight(connection, user_id: int, portion_id: int, current, value: bool, commit: bool) -> None:
    """`is_cooked_weight` is part of the uniqueness key: merge into the equal row
    of the plate if there is one, else write the flag."""
    if _portion_plate_key(current) is not None:
        sibling_id = _find_preparation_sibling(
            connection,
            user_id,
            current,
            _portion_plate_key(current),
            current.cooking,
            current.conservation,
            current.final_state,
            bool(value),
            current.ripeness,
        )
        if sibling_id is not None:
            _merge_into_sibling(connection, user_id, portion_id, sibling_id, commit)
            return
    _write_portion_flag(connection, user_id, portion_id, "is_cooked_weight", value, commit)


def _write_portion_flag(connection, user_id: int, portion_id: int, field: str, value, commit: bool) -> None:
    query = sql.SQL(
        """
        UPDATE portion_detail pd
        SET {field} = %(value)s, updated_at = NOW()
        WHERE pd.id = %(portion_id)s
        {owned}
        RETURNING pd.id;
        """
    ).format(
        field=sql.Identifier(field),
        owned=sql.SQL(_PORTION_OWNED_BY_USER),
    )
    result = _execute_query(
        connection,
        query,
        {"value": value, "portion_id": portion_id, "user_id": user_id},
        commit=commit,
    )
    if not result:
        raise NotFoundError("portion_not_found")


def _find_preparation_sibling(
    connection,
    user_id: int,
    portion: PortionDetailRead,
    plate_id: int,
    cooking,
    conservation,
    final_state,
    is_cooked_weight: bool,
    ripeness=None,
):
    # A constant, not input: the two plate columns of the uniqueness key (4.6.4, 4.7).
    plate_column = "recipe_plate_id" if portion.destination is PortionDestination.RECIPE else "plate_id"
    query = f"""
        SELECT pd.id
        {_PORTION_FROM}
        WHERE pd.{plate_column} = %(plate_id)s
          AND pd.id <> %(portion_id)s
          AND pd.catalog_id IS NOT DISTINCT FROM %(catalog_id)s
          AND pd.manual_intake_id IS NOT DISTINCT FROM %(manual_intake_id)s
          AND pd.cooking IS NOT DISTINCT FROM %(cooking)s
          AND pd.conservation IS NOT DISTINCT FROM %(conservation)s
          AND pd.final_state IS NOT DISTINCT FROM %(final_state)s
          AND pd.is_cooked_weight IS NOT DISTINCT FROM %(is_cooked_weight)s
          AND pd.source_fridge_id IS NOT DISTINCT FROM %(source_fridge_id)s
          AND pd.ripeness IS NOT DISTINCT FROM %(ripeness)s
          AND pd.recipe_group IS NOT DISTINCT FROM %(recipe_group)s
        {_PORTION_OWNED_BY_USER}
        LIMIT 1;
    """
    params = {
        "plate_id": plate_id,
        "portion_id": portion.id,
        "catalog_id": portion.origin_id if portion.origin is PortionOrigin.CATALOG else None,
        "manual_intake_id": portion.origin_id if portion.origin is PortionOrigin.MANUAL_INTAKE else None,
        "cooking": (cooking.value if hasattr(cooking, "value") else cooking),
        "conservation": (conservation.value if hasattr(conservation, "value") else conservation),
        "final_state": (final_state.value if hasattr(final_state, "value") else final_state),
        "is_cooked_weight": bool(is_cooked_weight),
        "source_fridge_id": portion.source_fridge_id,
        "ripeness": (ripeness.value if hasattr(ripeness, "value") else ripeness),
        "recipe_group": portion.recipe_group,
        "user_id": user_id,
    }
    row = _execute_query(connection, query, params, commit=False)
    return int(row["id"]) if row else None


def _merge_into_sibling(connection, user_id: int, portion_id: int, sibling_id: int, commit: bool) -> None:
    """Sum `amount` into the sibling and delete the edited row (decision 2026-09-20).

    Both statements are one operation (2.3): in owner mode they are committed
    together or rolled back together. Ownership is in the SQL of both (5.3),
    although the caller already resolved the two rows through it.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                UPDATE portion_detail pd
                SET amount = pd.amount + a.amount,
                    split_method = {_COMBINED_SPLIT_SQL.format(a="pd.split_method", b="a.split_method")},
                    updated_at = NOW()
                FROM portion_detail a
                WHERE pd.id = %(sibling_id)s AND a.id = %(portion_id)s
                {_PORTION_OWNED_BY_USER};
                """,
                {"sibling_id": sibling_id, "portion_id": portion_id, "user_id": user_id},
            )
            if cursor.rowcount != 1:
                raise NotFoundError("portion_not_found")
            cursor.execute(
                f"""
                DELETE FROM portion_detail pd
                WHERE pd.id = %(portion_id)s
                {_PORTION_OWNED_BY_USER};
                """,
                {"portion_id": portion_id, "user_id": user_id},
            )
            if cursor.rowcount != 1:
                raise NotFoundError("portion_not_found")
        if commit:
            connection.commit()
    except (CheckViolation, NumericValueOutOfRange) as exc:
        if commit:
            connection.rollback()
        raise _amount_limit_error(exc) from exc
    except Exception:
        if commit:
            connection.rollback()
        raise


def update_portion_detail_fields(
    connection, user_id: int, portion_id: int, data: PortionDetailUpdate, commit: bool = True
) -> bool:
    """Partial update of the preparation fields (findings 15), ripeness included
    (study §6.3: only on a meal portion of a fruit, else ValidationError).

    `None` means "absent, do not touch"; `CLEAR` means "present but empty,
    write NULL" (7.4). Returns `False` only for the idempotent no-op "there was
    nothing to update", never for an error (3.4).
    """
    params = {"id": portion_id}
    resolved = {}
    for field in _PREPARATION_FIELDS:
        value = getattr(data, field)
        if value is None:
            continue
        if value is CLEAR:
            params[field] = None
            resolved[field] = None
        else:
            validated = validate_preparation_choice(field, value)
            params[field] = validated.value
            resolved[field] = validated.value
    if len(params) == 1:
        return False

    current = get_portion_detail(connection, user_id, portion_id)
    if resolved.get("ripeness") is not None and not ripeness_applies(current.destination, current.source.category):
        raise ValidationError(_NOT_A_FRUIT, fields={"ripeness": "not_a_fruit"})
    if (resolved.get("cooking") is not None or resolved.get("conservation") is not None) and not cooking_applies(
        current.origin, current.source.category, current.source.subtype
    ):
        field = "cooking" if resolved.get("cooking") is not None else "conservation"
        raise ValidationError(_NO_PREPARATION, fields={field: "no_preparation"})
    if resolved.get("conservation") is not None and not conservation_applies(current.origin, current.source.category):
        raise ValidationError(_NOT_STARCHY, fields={"conservation": "not_starchy"})
    if _portion_plate_key(current) is not None:
        sibling_id = _find_preparation_sibling(
            connection,
            user_id,
            current,
            _portion_plate_key(current),
            resolved.get("cooking", current.cooking),
            resolved.get("conservation", current.conservation),
            resolved.get("final_state", current.final_state),
            current.is_cooked_weight,
            resolved.get("ripeness", current.ripeness),
        )
        if sibling_id is not None:
            _merge_into_sibling(connection, user_id, portion_id, sibling_id, commit)
            return True

    # Written out instead of `_build_update_query`: the ownership clause
    # starts with its own AND and uses the `pd` alias, which the generic
    # builder neither expects nor declares (same shape as update_portion_flag).
    query = sql.SQL(
        """
        UPDATE portion_detail pd
        SET {assignments}, updated_at = NOW()
        WHERE pd.id = %(id)s
        {owned}
        RETURNING pd.id;
        """
    ).format(
        assignments=sql.SQL(", ").join(
            sql.SQL("{} = {}").format(sql.Identifier(field), sql.Placeholder(field))
            for field in resolved
        ),
        owned=sql.SQL(_PORTION_OWNED_BY_USER),
    )
    params["user_id"] = user_id
    result = _execute_query(connection, query, params, commit=commit)
    if not result:
        raise NotFoundError("portion_not_found")
    return True


def move_portion_to_plate(connection, user_id: int, portion_id: int, target_plate_id: int, commit: bool = True) -> None:
    """Move one portion to another plate of the same event (4.6.5).

    If the target plate already contains that food with the same preparation,
    the amounts are summed in the existing row (4.6.4). `offset_minutes` is not
    touched: the offset the portion inherited stays.
    """
    current = get_portion_detail(connection, user_id, portion_id)
    if current.plate_id is None:
        raise ValidationError("portion_without_plate")
    if int(target_plate_id) == int(current.plate_id):
        return
    target = _plate_row(connection, target_plate_id)
    if not target or int(target["intake_event_id"]) != int(current.destination_id):
        raise NotFoundError("portion_plate_not_found")

    sibling_id = _find_preparation_sibling(
        connection,
        user_id,
        current,
        target_plate_id,
        current.cooking,
        current.conservation,
        current.final_state,
        current.is_cooked_weight,
        current.ripeness,
    )
    if sibling_id is not None:
        _merge_into_sibling(connection, user_id, portion_id, sibling_id, commit)
        return

    query = f"""
        UPDATE portion_detail pd
        SET plate_id = %(target_plate_id)s, updated_at = NOW()
        WHERE pd.id = %(portion_id)s
        {_PORTION_OWNED_BY_USER}
        RETURNING pd.id;
    """
    result = _execute_query(
        connection,
        query,
        {"target_plate_id": target_plate_id, "portion_id": portion_id, "user_id": user_id},
        commit=commit,
    )
    if not result:
        raise NotFoundError("portion_not_found")


def move_portion_to_recipe_plate(
    connection, user_id: int, portion_id: int, target_plate_id: int, commit: bool = True
) -> None:
    """Move an ingredient to another plate of the same recipe, with the same merge
    rule as moving between the plates of an event (4.6.4, 4.7).

    Raises:
        NotFoundError: the ingredient or the target plate is not in the user's recipe.
    """
    current = get_portion_detail(connection, user_id, portion_id)
    if current.destination is not PortionDestination.RECIPE:
        raise NotFoundError("portion_not_found")
    if int(target_plate_id) == int(current.recipe_plate_id):
        return
    target = _execute_query(
        connection,
        "SELECT 1 AS found FROM recipe_plate rp WHERE rp.id = %(id)s AND rp.recipe_id = %(recipe_id)s;",
        {"id": target_plate_id, "recipe_id": current.destination_id},
        commit=False,
    )
    if target is None:
        raise NotFoundError("portion_plate_not_found")
    sibling_id = _find_preparation_sibling(
        connection,
        user_id,
        current,
        target_plate_id,
        current.cooking,
        current.conservation,
        current.final_state,
        current.is_cooked_weight,
        current.ripeness,
    )
    if sibling_id is not None:
        _merge_into_sibling(connection, user_id, portion_id, sibling_id, commit)
        return
    result = _execute_query(
        connection,
        f"""
        UPDATE portion_detail pd
        SET recipe_plate_id = %(target_plate_id)s, updated_at = NOW()
        WHERE pd.id = %(portion_id)s
        {_PORTION_OWNED_BY_USER}
        RETURNING pd.id;
        """,
        {"target_plate_id": target_plate_id, "portion_id": portion_id, "user_id": user_id},
        commit=commit,
    )
    if not result:
        raise NotFoundError("portion_not_found")


def delete_portion_detail(connection, user_id: int, portion_id: int, commit: bool = True) -> None:
    query = f"""
        DELETE FROM portion_detail pd
        WHERE pd.id = %(portion_id)s
        {_PORTION_OWNED_BY_USER}
        RETURNING pd.id, pd.intake_event_id;
    """
    result = _execute_query(
        connection, query, {"portion_id": portion_id, "user_id": user_id}, commit=commit
    )
    if not result:
        raise NotFoundError("portion_not_found")
    if result["intake_event_id"] is not None:
        sync_auto_insulin_dose(connection, int(result["intake_event_id"]), commit=commit)


def scale_fridge_portion_amounts(
    connection, user_id: int, fridge_id: int, factor: float, split_method: FractionMethod, commit: bool = True
) -> None:
    """Multiply the content of a container by `factor`, in (0, 1): what stays after
    taking a part of it (measurement §4.8.3), split as `split_method` says (study
    §6.3). One statement, ownership in the SQL."""
    if not (0.0 < factor < 1.0):
        raise ValidationError("invalid_factor")
    split_sql = _COMBINED_SPLIT_SQL.format(a="pd.split_method", b="%(split_method)s")
    query = f"""
        UPDATE portion_detail pd
        SET amount = pd.amount * %(factor)s, split_method = {split_sql}, updated_at = NOW()
        WHERE pd.fridge_id = %(fridge_id)s
        {_PORTION_OWNED_BY_USER}
        RETURNING pd.id;
    """
    try:
        _execute_query_many(
            connection,
            query,
            {"factor": factor, "split_method": split_method.value, "fridge_id": fridge_id, "user_id": user_id},
            commit=commit,
        )
    except (CheckViolation, NumericValueOutOfRange) as exc:
        raise _amount_limit_error(exc) from exc


def delete_fridge_portions(connection, user_id: int, fridge_id: int, commit: bool = True) -> None:
    """Remove the content of an emptied container before what was taken goes back
    into it (measurement §4.8.6)."""
    _execute_query_many(
        connection,
        f"""
        DELETE FROM portion_detail pd
        WHERE pd.fridge_id = %(fridge_id)s
        {_PORTION_OWNED_BY_USER}
        RETURNING pd.id;
        """,
        {"fridge_id": fridge_id, "user_id": user_id},
        commit=commit,
    )


def scale_plate_portion_amounts(connection, user_id: int, plate_id: int, fraction: float, commit: bool = True) -> bool:
    """Scale every portion of a plate by `fraction`, what was eaten of it (confirm
    flow, measurement 4.4/6.9.1; per plate since 2026-11-07).

    Single SQL statement over the plate, not a Python loop. `fraction` is in
    (0, MAX_EATEN_FRACTION] (decisions 2026-09-22 and 2026-12-13): a plate that was
    not eaten is rejected with 422 before reaching here. The ownership filter is
    inside the SQL.
    """
    if not (0.0 < fraction <= MAX_EATEN_FRACTION):
        raise ValidationError("invalid_fraction")
    query = """
        UPDATE portion_detail pd
        SET amount = pd.amount * %(fraction)s,
            updated_at = NOW()
        WHERE pd.plate_id = %(plate_id)s
          AND EXISTS (
              SELECT 1 FROM intake_event ie
              WHERE ie.id = pd.intake_event_id AND ie.users_id = %(user_id)s
          );
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute(query, {"fraction": fraction, "plate_id": plate_id, "user_id": user_id})
            updated = cursor.rowcount
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise
    return updated > 0
