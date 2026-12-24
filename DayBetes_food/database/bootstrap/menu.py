"""Bootstrap of the dishes read from restaurant menus (code_conventions.md §11.2.12)."""


from DayBetes_food.database.bootstrap.helpers import _create_unique_index_once, _has_column
from DayBetes_food.database.schema import MENU_ITEM_MACROS_CHECK
from DayBetes_food.domain.menu import MENU_MACROS_AMOUNT_MAX_LENGTH, MENU_MACROS_MAX_LENGTH


def _ensure_menu_schema(cursor):
    """One row per owner, place and dish, ignoring case: saving a menu again
    updates its dishes instead of duplicating them. It also serves the list of
    places and the dishes of one place, which read by (users_id, lower(place))."""
    _create_unique_index_once(
        cursor,
        "uq_menu_item_users_id_place_name",
        "ON menu_item (users_id, lower(place), lower(name))",
    )
    # The macros a menu prints (2026-12-24). Dishes saved before stay without them.
    if not _has_column(cursor, "menu_item", "macros_text"):
        cursor.execute(
            f"ALTER TABLE menu_item ADD COLUMN macros_text VARCHAR({MENU_MACROS_MAX_LENGTH}), "
            f"ADD COLUMN macros_amount VARCHAR({MENU_MACROS_AMOUNT_MAX_LENGTH}), "
            f"ADD CONSTRAINT ck_menu_item_macros CHECK ({MENU_ITEM_MACROS_CHECK});"
        )
