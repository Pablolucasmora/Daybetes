"""Catalog queries and idempotent DDL helpers shared by the schema bootstrap (code_conventions.md §12.2)."""

from contextlib import contextmanager

from psycopg import sql


def _has_column(cursor, table: str, column: str) -> bool:
    cursor.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_name = %(table)s AND column_name = %(column)s;
        """,
        {"table": table, "column": column},
    )
    return cursor.fetchone() is not None


def _replace_boolean_with_list(cursor, table: str, old_column: str, new_column: str, true_value: str) -> None:
    """U1/U2 (study_conventions.md §6.3, 2026-11-12): a yes/no column becomes a
    closed list. Adds `new_column`, copies TRUE as `true_value` and drops the old
    column; FALSE and NULL stay empty, nothing else is inferred. Idempotent: once
    the old column is gone it only checks that the new one exists. Approved
    destructive step (§12.4): the local values were exported before applying it
    (audit/backups/u1_u2_before_2026-11-12.csv); production has its nightly copies.
    The CHECK of the new column is added with the rest of the table's CHECKs."""
    if not _has_column(cursor, table, new_column):
        cursor.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN {} VARCHAR(50);").format(
                sql.Identifier(table), sql.Identifier(new_column)
            )
        )
    if _has_column(cursor, table, old_column):
        cursor.execute(
            sql.SQL("UPDATE {table} SET {new} = %(value)s WHERE {old} IS TRUE AND {new} IS NULL;").format(
                table=sql.Identifier(table), new=sql.Identifier(new_column), old=sql.Identifier(old_column)
            ),
            {"value": true_value},
        )
        cursor.execute(
            sql.SQL("ALTER TABLE {} DROP COLUMN {};").format(sql.Identifier(table), sql.Identifier(old_column))
        )


def _column_data_type(cursor, table: str, column: str):
    cursor.execute(
        """
        SELECT data_type
        FROM information_schema.columns
        WHERE table_name = %(table)s AND column_name = %(column)s
        LIMIT 1;
        """,
        {"table": table, "column": column},
    )
    row = cursor.fetchone()
    return row["data_type"] if row else None


def _column_default(cursor, table: str, column: str):
    cursor.execute(
        """
        SELECT column_default
        FROM information_schema.columns
        WHERE table_name = %(table)s AND column_name = %(column)s
        LIMIT 1;
        """,
        {"table": table, "column": column},
    )
    row = cursor.fetchone()
    return row["column_default"] if row else None


def _add_column_once(cursor, table: str, column: str, definition: str) -> None:
    """Checked first: ALTER TABLE takes an ACCESS EXCLUSIVE lock until the bootstrap commits,
    even when IF [NOT] EXISTS leaves nothing to do (§12.2). The same goes for the helpers
    below. The arguments are constants."""
    if not _has_column(cursor, table, column):
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def _drop_column_once(cursor, table: str, column: str) -> None:
    if _has_column(cursor, table, column):
        cursor.execute(sql.SQL("ALTER TABLE {} DROP COLUMN {};").format(sql.Identifier(table), sql.Identifier(column)))


def _drop_constraint_once(cursor, table: str, name: str) -> None:
    if _constraint_exists(cursor, table, name):
        cursor.execute(
            sql.SQL("ALTER TABLE {} DROP CONSTRAINT {};").format(sql.Identifier(table), sql.Identifier(name))
        )


def _set_default_once(cursor, table: str, column: str, expression: str) -> None:
    """`expression` is a constant written as PostgreSQL stores it (`'x'::text`, not `'x'`);
    otherwise it never matches and the ALTER runs every time."""
    if _column_default(cursor, table, column) != expression:
        cursor.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {expression};")


def _drop_default_once(cursor, table: str, column: str) -> None:
    if _column_default(cursor, table, column) is not None:
        cursor.execute(f"ALTER TABLE {table} ALTER COLUMN {column} DROP DEFAULT;")


def _set_not_null_once(cursor, table: str, column: str) -> None:
    if _column_is_nullable(cursor, table, column):
        cursor.execute(
            sql.SQL("ALTER TABLE {} ALTER COLUMN {} SET NOT NULL;").format(sql.Identifier(table), sql.Identifier(column))
        )


@contextmanager
def _definition_probe(cursor, table: str):
    """An empty temporary table with the columns of `table`. What is created on it
    gets the text PostgreSQL stores for it, to compare with the real table without
    locking that one against reads or writes."""
    cursor.execute(sql.SQL("CREATE TEMP TABLE bootstrap_probe (LIKE {});").format(sql.Identifier("public", table)))
    yield "pg_temp.bootstrap_probe"
    cursor.execute("DROP TABLE pg_temp.bootstrap_probe;")


def _check_definitions(cursor, relation: str) -> dict[str, str]:
    cursor.execute(
        "SELECT conname, pg_get_constraintdef(oid) AS definition FROM pg_constraint "
        "WHERE conrelid = %(relation)s::regclass AND contype = 'c';",
        {"relation": relation},
    )
    return {row["conname"]: row["definition"] for row in cursor.fetchall()}


def _ensure_checks(cursor, table: str, checks: dict[str, str]) -> None:
    """Leave each CHECK of `checks` (name -> expression) with that definition. One
    generated from an enum or a limit is replaced when they change (§4.4), and not
    touched otherwise. Adding it validates the rows: one that breaks it aborts the
    bootstrap (§12.5). The arguments are constants."""
    with _definition_probe(cursor, table) as probe:
        for name, expression in checks.items():
            cursor.execute(
                sql.SQL("ALTER TABLE pg_temp.bootstrap_probe ADD CONSTRAINT {} CHECK ({});").format(
                    sql.Identifier(name), sql.SQL(expression)
                )
            )
        wanted = _check_definitions(cursor, probe)
    current = _check_definitions(cursor, f"public.{table}")
    for name, expression in checks.items():
        if current.get(name) == wanted[name]:
            continue
        _drop_constraint_once(cursor, table, name)
        cursor.execute(
            sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} CHECK ({});").format(
                sql.Identifier(table), sql.Identifier(name), sql.SQL(expression)
            )
        )


def _index_definitions(cursor, relation: str) -> dict[str, tuple[str, str]]:
    """Index name -> its definition without the table it is on."""
    cursor.execute(
        "SELECT c.relname AS name, pg_get_indexdef(i.indexrelid) AS definition "
        "FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE i.indrelid = %(relation)s::regclass;",
        {"relation": relation},
    )
    return {
        row["name"]: (row["definition"].split(" ON ", 1)[0], row["definition"].split(" USING ", 1)[1])
        for row in cursor.fetchall()
    }


def _ensure_indexes(cursor, table: str, indexes: dict[str, str], unique: bool = False) -> None:
    """Leave each index of `indexes` (name -> columns and WHERE) with that definition,
    and rebuild only one that differs. The arguments are constants."""
    create = "CREATE UNIQUE INDEX" if unique else "CREATE INDEX"
    with _definition_probe(cursor, table) as probe:
        for name, definition in indexes.items():
            cursor.execute(f"{create} {name} ON {probe} {definition};")
        wanted = _index_definitions(cursor, probe)
    current = _index_definitions(cursor, f"public.{table}")
    for name, definition in indexes.items():
        if current.get(name) == wanted[name]:
            continue
        cursor.execute(sql.SQL("DROP INDEX IF EXISTS {};").format(sql.Identifier(name)))
        cursor.execute(f"{create} {name} ON {table} {definition};")


def _create_index_once(cursor, name: str, definition: str) -> None:
    """Checked first: CREATE INDEX IF NOT EXISTS takes a lock that blocks writes until the
    bootstrap commits, even with nothing to do (§12.2). The arguments are constants."""
    if not _index_exists(cursor, name):
        cursor.execute(f"CREATE INDEX {name} {definition};")


def _create_unique_index_once(cursor, name: str, definition: str) -> None:
    """Same as `_create_index_once`, for a unique index. The arguments are constants."""
    if not _index_exists(cursor, name):
        cursor.execute(f"CREATE UNIQUE INDEX {name} {definition};")


def _index_exists(cursor, name: str) -> bool:
    cursor.execute(
        "SELECT 1 AS ok FROM pg_indexes WHERE schemaname = 'public' AND indexname = %(name)s;",
        {"name": name},
    )
    return cursor.fetchone() is not None


def _check_lacks_values(cursor, table: str, name: str, values) -> bool:
    """Whether the CHECK `name` exists and leaves out a value of its enum: a value
    added to the enum must reach the constraint (§4.4). The values are constants."""
    cursor.execute(
        "SELECT pg_get_constraintdef(oid) AS definition FROM pg_constraint "
        "WHERE conrelid = %(table)s::regclass AND conname = %(name)s;",
        {"table": f"public.{table}", "name": name},
    )
    row = cursor.fetchone()
    if row is None:
        return False
    return any(f"'{value}'" not in row["definition"] for value in values)


def _column_is_nullable(cursor, table: str, column: str) -> bool:
    cursor.execute(
        "SELECT is_nullable FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %(table)s AND column_name = %(column)s;",
        {"table": table, "column": column},
    )
    row = cursor.fetchone()
    return row is not None and row["is_nullable"] == "YES"


def _constraint_exists(cursor, table: str, name: str) -> bool:
    cursor.execute(
        "SELECT 1 AS ok FROM pg_constraint "
        "WHERE conrelid = %(table)s::regclass AND conname = %(name)s;",
        {"table": f"public.{table}", "name": name},
    )
    return cursor.fetchone() is not None
