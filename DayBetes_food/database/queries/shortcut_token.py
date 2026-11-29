"""`shortcut_token`, the tokens of the iPhone shortcuts (code_conventions.md
§5.2.1, §11.2.13), and the meals they log. Private: every statement filters by
its owner, except the lookup of a token by its hash, which is how the owner is
known."""

from DayBetes_food.database.queries.crud import _execute_query, _execute_query_many
from DayBetes_food.domain.shortcut import ShortcutTokenRead


def _token(row) -> ShortcutTokenRead:
    return ShortcutTokenRead(
        id=int(row["id"]),
        name=row["name"],
        created_at=row["created_at"],
        last_used_at=row["last_used_at"],
        revoked_at=row["revoked_at"],
    )


def create_shortcut_token(connection, user_id: int, name: str, token_hash: str, commit: bool = True) -> int:
    row = _execute_query(
        connection,
        "INSERT INTO shortcut_token (users_id, name, token_hash) VALUES (%(user_id)s, %(name)s, %(hash)s) RETURNING id;",
        {"user_id": user_id, "name": name, "hash": token_hash},
        commit=commit,
    )
    return int(row["id"])


def list_shortcut_tokens(connection, user_id: int) -> list[ShortcutTokenRead]:
    """The user's tokens, the active ones first, newest first."""
    rows = _execute_query_many(
        connection,
        """
        SELECT st.id, st.name, st.created_at, st.last_used_at, st.revoked_at
        FROM shortcut_token st
        WHERE st.users_id = %(user_id)s
        ORDER BY (st.revoked_at IS NULL) DESC, st.created_at DESC, st.id DESC;
        """,
        {"user_id": user_id},
        commit=False,
    )
    return [_token(row) for row in rows]


def revoke_shortcut_token(connection, user_id: int, token_id: int, commit: bool = True) -> bool:
    """Revoke one of the user's tokens; repeating it is a no-op. False if it is not theirs."""
    row = _execute_query(
        connection,
        """
        UPDATE shortcut_token st SET revoked_at = COALESCE(st.revoked_at, NOW())
        WHERE st.id = %(token_id)s AND st.users_id = %(user_id)s
        RETURNING st.id;
        """,
        {"token_id": token_id, "user_id": user_id},
        commit=commit,
    )
    return row is not None


def find_active_shortcut_token(connection, token_hash: str) -> tuple[int, int] | None:
    """`(token id, owner id)` of an active token of an active user, or None."""
    row = _execute_query(
        connection,
        """
        SELECT st.id, st.users_id
        FROM shortcut_token st
        JOIN users u ON u.id = st.users_id
        WHERE st.token_hash = %(hash)s AND st.revoked_at IS NULL AND u.is_active;
        """,
        {"hash": token_hash},
        commit=False,
    )
    return (int(row["id"]), int(row["users_id"])) if row else None


def touch_shortcut_token(connection, token_id: int, commit: bool = True) -> None:
    """Its last use, written at most once a minute."""
    _execute_query(
        connection,
        """
        UPDATE shortcut_token st SET last_used_at = NOW()
        WHERE st.id = %(token_id)s
          AND (st.last_used_at IS NULL OR st.last_used_at < NOW() - INTERVAL '1 minute')
        RETURNING st.id;
        """,
        {"token_id": token_id},
        commit=commit,
    )


def count_recent_shortcut_logs(connection, user_id: int) -> int:
    """Meals the shortcut logged for the user in the last hour (§5.2.1)."""
    row = _execute_query(
        connection,
        """
        SELECT count(*) AS logs FROM intake_event ie
        WHERE ie.users_id = %(user_id)s AND ie.shortcut_request_id IS NOT NULL
          AND ie.created_at > NOW() - INTERVAL '1 hour';
        """,
        {"user_id": user_id},
        commit=False,
    )
    return int(row["logs"]) if row else 0


def find_shortcut_event(connection, user_id: int, request_id) -> int | None:
    """The meal a tap already logged, by its id: a resent tap gets it back."""
    row = _execute_query(
        connection,
        "SELECT ie.id FROM intake_event ie WHERE ie.users_id = %(user_id)s AND ie.shortcut_request_id = %(rid)s;",
        {"user_id": user_id, "rid": str(request_id)},
        commit=False,
    )
    return int(row["id"]) if row else None


def mark_shortcut_event(connection, user_id: int, event_id: int, request_id, commit: bool = True) -> None:
    """Tie a meal to its tap and leave it to review (frontend §9.16)."""
    _execute_query(
        connection,
        """
        UPDATE intake_event ie SET shortcut_request_id = %(rid)s, needs_review = TRUE, updated_at = NOW()
        WHERE ie.id = %(event_id)s AND ie.users_id = %(user_id)s
        RETURNING ie.id;
        """,
        {"rid": str(request_id), "event_id": event_id, "user_id": user_id},
        commit=commit,
    )


def accept_shortcut_event(connection, user_id: int, event_id: int, commit: bool = True) -> bool:
    """Reviewed: it leaves the list. False if it is not the user's or not to review."""
    row = _execute_query(
        connection,
        """
        UPDATE intake_event ie SET needs_review = FALSE, updated_at = NOW()
        WHERE ie.id = %(event_id)s AND ie.users_id = %(user_id)s AND ie.needs_review
        RETURNING ie.id;
        """,
        {"event_id": event_id, "user_id": user_id},
        commit=commit,
    )
    return row is not None


def list_shortcut_review(connection, user_id: int) -> list[dict]:
    """The taps to review, newest first, one row each: a base recipe is its name
    and the total of its ingredients, without a serving (measurement §4.7)."""
    return _execute_query_many(
        connection,
        """
        SELECT ie.id AS event_id, ie.meal_time, ie.meal_type,
               MIN(pd.id) AS portion_id, SUM(pd.amount) AS amount,
               COALESCE(MAX(pd.recipe_group), MAX(COALESCE(c.name, m.name))) AS name,
               CASE WHEN count(*) = 1 AND MAX(pd.recipe_group) IS NULL
                    THEN MAX(COALESCE(c.default_portion, m.default_portion)) END AS serving_g,
               bool_or(pd.recipe_group IS NOT NULL) AS is_recipe
        FROM intake_event ie
        JOIN portion_detail pd ON pd.intake_event_id = ie.id
        LEFT JOIN catalog c ON c.id = pd.catalog_id
        LEFT JOIN manual_intake m ON m.id = pd.manual_intake_id
        WHERE ie.users_id = %(user_id)s AND ie.needs_review AND ie.deleted_at IS NULL
        GROUP BY ie.id, ie.meal_time, ie.meal_type
        ORDER BY ie.meal_time DESC, ie.id DESC;
        """,
        {"user_id": user_id},
        commit=False,
    )


def count_shortcut_review(connection, user_id: int) -> int:
    row = _execute_query(
        connection,
        "SELECT count(*) AS n FROM intake_event ie "
        "WHERE ie.users_id = %(user_id)s AND ie.needs_review AND ie.deleted_at IS NULL;",
        {"user_id": user_id},
        commit=False,
    )
    return int(row["n"]) if row else 0


def delete_shortcut_tap(connection, user_id: int, event_id: int, commit: bool = True) -> bool:
    """Delete a tap still to review, with its portion: it was not taken, or it
    went into another meal (frontend §9.16). False if it is not one."""
    row = _execute_query(
        connection,
        "DELETE FROM intake_event ie WHERE ie.id = %(event_id)s AND ie.users_id = %(user_id)s AND ie.needs_review "
        "RETURNING ie.id;",
        {"event_id": event_id, "user_id": user_id},
        commit=commit,
    )
    return row is not None


def list_meal_ids_near(connection, user_id: int, event_id: int, hours: int = 3) -> list[int]:
    """The user's meals within `hours` of a tap, nearest first; not the tap itself,
    other taps to review, archived meals nor meals without detail."""
    rows = _execute_query_many(
        connection,
        """
        SELECT other.id
        FROM intake_event tap
        JOIN intake_event other ON other.users_id = tap.users_id AND other.id <> tap.id
        WHERE tap.id = %(event_id)s AND tap.users_id = %(user_id)s
          AND other.deleted_at IS NULL AND NOT other.needs_review AND NOT other.is_rough
          AND other.meal_time BETWEEN tap.meal_time - make_interval(hours => %(hours)s)
                                  AND tap.meal_time + make_interval(hours => %(hours)s)
        ORDER BY abs(extract(epoch FROM other.meal_time - tap.meal_time)), other.id
        LIMIT 8;
        """,
        {"event_id": event_id, "user_id": user_id, "hours": hours},
        commit=False,
    )
    return [int(row["id"]) for row in rows]
