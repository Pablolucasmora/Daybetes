"""Database schema definitions.

Uses domain constants (InsulinType, InjectionZone) to generate CHECKs
dynamically where applicable, ensuring a single source of truth.
"""

from DayBetes_food.domain.assistant import ASSISTANT_PHOTOS_MAX
from DayBetes_food.domain.catalog import (
    CATALOG_BARCODE_MAX_LENGTH,
    CATALOG_BARCODE_MIN_LENGTH,
    CATALOG_COOKING_FACTOR_RANGE,
)
from DayBetes_food.domain.constants import (
    IllnessTrend,
    LoggedShare,
    NotLoggedReason,
    NOVA_MAX,
    NOVA_MIN,
    YUKA_MAX,
    YUKA_MIN,
    ConservationMethod,
    CookingMethod,
    EstimateBasis,
    FoodCategory,
    FoodPhysicalState,
    FridgeCloseReason,
    GlycemicIndex,
    IntakeEventState,
    InsulinType,
    InjectionZone,
    MealType,
    MenuSection,
    HistoryChart,
    MealGuessAnswer,
    LabelMode,
    LoggingMode,
    LoggingPreset,
    Nutriscore,
    PenCloseReason,
    PenFormat,
    PrefillSource,
    Ripeness,
    AmountMethod,
    FractionMethod,
    ServingMethod,
    AssistantRole,
    AssistantTurnStatus,
    MacrosSource,
    StorageLocation,
    SystemTag,
    FeverStatus,
    GlucometerReason,
    IllnessType,
    MedicationRoute,
    PeriodKind,
    SensorArm,
    CgmReadingKind,
    PenDoseStatus,
    SleepKind,
    StopAnswer,
    WorkoutKind,
    WorkoutOrigin,
    WorkoutSource,
    sql_in_list,
)
from DayBetes_food.domain.health import (
    ASLEEP_MINUTES_RANGE,
    BPM_RANGE,
    EFFORT_RANGE,
    HRV_MS_RANGE,
    INTERVAL_MINUTES,
    METS_RANGE,
    RULES_VERSION_MAX_LENGTH,
    STEPS_RANGE,
    VO2_MAX_RANGE,
    WORKOUT_DISTANCE_M_RANGE,
    WORKOUT_MINUTES_RANGE,
    WORKOUT_NAME_MAX_LENGTH,
)
from DayBetes_food.domain.search_text import search_text_sql
from DayBetes_food.domain.study_log import (
    CONTEXT_EVENT_MAX_HOURS,
    GLUCOSE_MG_DL_RANGE,
    NOTE_MAX_LENGTH,
    SENSOR_LIFE_DAYS_RANGE,
    STUDY_NOTE_MAX_LENGTH,
    WEIGHT_KG_RANGE,
)
from DayBetes_food.domain.tag import TAG_COLOR_PATTERN
from DayBetes_food.domain.food import (
    FOOD_CONFIDENCE_MAX,
    FOOD_CONFIDENCE_MIN,
    FOOD_DEFAULT_PORTION_RANGE,
)
from DayBetes_food.domain.fridge import FRIDGE_CONTENT_WEIGHT_RANGE
from DayBetes_food.domain.logging_fields import USERS_LOGGING_FIELDS_CHECK
from DayBetes_food.domain.intake_plate import MAX_EATEN_FRACTION
from DayBetes_food.domain.insulin import AUTO_INSULIN_MIN_CARBS_DEFAULT, AUTO_INSULIN_MIN_CARBS_RANGE
from DayBetes_food.domain.insulin_pen import (
    DEFAULT_IN_USE_DAYS,
    DEFAULT_PEN_UNITS,
    IN_USE_DAYS_RANGE,
    PEN_UNITS_RANGE,
)
from DayBetes_food.domain.meal_type_schedule import AUTO_ASSIGNABLE_MEAL_TYPES
from DayBetes_food.domain.menu import (
    MENU_ITEM_DESCRIPTION_MAX_LENGTH,
    MENU_MACROS_AMOUNT_MAX_LENGTH,
    MENU_MACROS_MAX_LENGTH,
    MENU_PRICE_MAX,
)
from DayBetes_food.domain.nutrition import NUTRIENT_LIMITS, NumericRange
from DayBetes_food.domain.recipe import RECIPE_MEAL_TYPES, RECIPE_SERVINGS_RANGE
from DayBetes_food.domain.splash_button import SPLASH_BUTTON_AMOUNT_RANGE, SPLASH_BUTTONS_MAX

# A dish repeated is more than 1 (measurement_conventions.md 4.4, decision of the
# user of 2026-12-13); the bootstrap replaces the old `<= 1` with this.
EATEN_FRACTION_CHECK = f"eaten_fraction IS NULL OR (eaten_fraction > 0 AND eaten_fraction <= {MAX_EATEN_FRACTION:g})"

_PORTION_PREPARATION_LISTS = {
    "cooking": sql_in_list(CookingMethod),
    "conservation": sql_in_list(ConservationMethod),
    "final_state": sql_in_list(FoodPhysicalState),
    "ripeness": sql_in_list(Ripeness),
}


def _sql_number(value) -> str:
    """100000 -> '100000', 0.5 -> '0.5' (never '1e+05')."""
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def _range_check(column: str, limits: NumericRange) -> str:
    low = (
        f"{column} > {_sql_number(limits.minimum)}"
        if limits.minimum_exclusive
        else f"{column} >= {_sql_number(limits.minimum)}"
    )
    return f"{column} IS NULL OR ({low} AND {column} <= {_sql_number(limits.maximum)})"


# The macros a menu prints go with the amount they are for (§11.2.12).
MENU_ITEM_MACROS_CHECK = "(macros_text IS NULL) = (macros_amount IS NULL)"


def catalog_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `catalog`, generated from the enums and the
    limits (§4.4, §12.1). The same list feeds the CREATE TABLE and
    the catalog bootstrap (database/bootstrap/foods.py), so it lives in one place only."""
    checks = {
        "ck_catalog_category": f"category IN ({sql_in_list(FoodCategory)})",
        "ck_catalog_initial_state": (
            f"initial_state IS NULL OR initial_state IN ({sql_in_list(FoodPhysicalState)})"
        ),
        "ck_catalog_nutriscore": (
            f"nutriscore IS NULL OR nutriscore IN ({sql_in_list(Nutriscore)})"
        ),
        "ck_catalog_nova_range": f"nova IS NULL OR (nova >= {NOVA_MIN} AND nova <= {NOVA_MAX})",
        "ck_catalog_yuka_range": f"yuka IS NULL OR (yuka >= {YUKA_MIN} AND yuka <= {YUKA_MAX})",
        "ck_catalog_default_portion_range": _range_check("default_portion", FOOD_DEFAULT_PORTION_RANGE),
        "ck_catalog_cooking_factor_range": _range_check("cooking_factor", CATALOG_COOKING_FACTOR_RANGE),
        "ck_catalog_sugars_le_carbs": "sugars_100g IS NULL OR carbs_100g IS NULL OR sugars_100g <= carbs_100g",
        "ck_catalog_saturated_le_fats": "saturated_100g IS NULL OR fats_100g IS NULL OR saturated_100g <= fats_100g",
        "ck_catalog_barcode_format": (
            f"barcode IS NULL OR barcode ~ '^[0-9]{{{CATALOG_BARCODE_MIN_LENGTH},{CATALOG_BARCODE_MAX_LENGTH}}}$'"
        ),
        "ck_catalog_name_normalized": r"name <> '' AND name = regexp_replace(btrim(name), '\s+', ' ', 'g')",
        "ck_catalog_library_published": "created_by IS NOT NULL OR is_published",
        "ck_catalog_prefill_source": f"prefill_source IS NULL OR prefill_source IN ({sql_in_list(PrefillSource)})",
        "ck_catalog_prefill_reference": "(prefill_source IS NULL) = (prefill_source_id IS NULL)",
        "ck_catalog_macros_source": f"macros_source IS NULL OR macros_source IN ({sql_in_list(MacrosSource)})",
        "ck_catalog_default_amount_method": (
            f"default_amount_method IS NULL OR default_amount_method IN ({sql_in_list(AmountMethod)})"
        ),
        "ck_catalog_serving_method": (
            f"serving_method IS NULL OR serving_method IN ({sql_in_list(ServingMethod)})"
        ),
        "ck_catalog_macros_confidence_range": (
            f"macros_confidence IS NULL OR macros_confidence BETWEEN {FOOD_CONFIDENCE_MIN} AND {FOOD_CONFIDENCE_MAX}"
        ),
        # A provisional food is not published until it is reviewed (§11.2.2).
        "ck_catalog_needs_review_not_published": "NOT (needs_review AND is_published)",
    }
    for field, limits in NUTRIENT_LIMITS.items():
        checks[f"ck_catalog_{field}_range"] = _range_check(field, limits)
    return checks


def manual_intake_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `manual_intake`, generated from the enums and
    the limits (§4.4, §12.1). The same list feeds the CREATE TABLE and
    _ensure_manual_intake_schema (database/bootstrap/). NaN/Infinity are rejected by the
    ranges (in `real`, NaN is greater than any number), as in catalog."""
    confidence = f"BETWEEN {FOOD_CONFIDENCE_MIN} AND {FOOD_CONFIDENCE_MAX}"
    checks = {
        "ck_manual_intake_glycemic_index": (
            f"glycemic_index IS NULL OR glycemic_index IN ({sql_in_list(GlycemicIndex)})"
        ),
        "ck_manual_intake_ig_confidence_range": f"ig_confidence IS NULL OR ig_confidence {confidence}",
        "ck_manual_intake_macros_confidence_range": (
            f"macros_confidence IS NULL OR macros_confidence {confidence}"
        ),
        "ck_manual_intake_ig_confidence_requires_glycemic_index": (
            "ig_confidence IS NULL OR glycemic_index IS NOT NULL"
        ),
        "ck_manual_intake_default_portion_range": _range_check("default_portion", FOOD_DEFAULT_PORTION_RANGE),
        "ck_manual_intake_sugars_le_carbs": "sugars_100g IS NULL OR carbs_100g IS NULL OR sugars_100g <= carbs_100g",
        "ck_manual_intake_saturated_le_fats": "saturated_100g IS NULL OR fats_100g IS NULL OR saturated_100g <= fats_100g",
        "ck_manual_intake_name_normalized": r"name <> '' AND name = regexp_replace(btrim(name), '\s+', ' ', 'g')",
        "ck_manual_intake_origin_normalized": (
            r"origin IS NULL OR (origin <> '' AND origin = regexp_replace(btrim(origin), '\s+', ' ', 'g'))"
        ),
        "ck_manual_intake_quick_add_not_published": "NOT (is_quick_add AND is_published)",
        # Provisional dishes (§11.2.2, §11.2.3): never published, never a quick add.
        "ck_manual_intake_needs_review_not_published": "NOT (needs_review AND is_published)",
        "ck_manual_intake_needs_review_not_quick_add": "NOT (needs_review AND is_quick_add)",
        "ck_manual_intake_macros_source": f"macros_source IS NULL OR macros_source IN ({sql_in_list(MacrosSource)})",
        "ck_manual_intake_default_amount_method": (
            f"default_amount_method IS NULL OR default_amount_method IN ({sql_in_list(AmountMethod)})"
        ),
        "ck_manual_intake_serving_method": (
            f"serving_method IS NULL OR serving_method IN ({sql_in_list(ServingMethod)})"
        ),
        # Estimate references (code §8.12, study §6.3 U1b): only AI quick adds.
        "ck_manual_intake_estimate_basis": (
            f"estimate_basis IS NULL OR estimate_basis IN ({sql_in_list(EstimateBasis)})"
        ),
        "ck_manual_intake_estimate_basis_quick_add": (
            f"estimate_basis IS NULL OR (is_quick_add AND macros_source = '{MacrosSource.AI_ESTIMATE.value}')"
        ),
        "ck_manual_intake_estimate_reference_needs_basis": (
            "estimate_reference_id IS NULL OR estimate_basis IS NOT NULL"
        ),
    }
    for field, limits in NUTRIENT_LIMITS.items():
        checks[f"ck_manual_intake_{field}_range"] = _range_check(field, limits)
    return checks


def recipe_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `recipe`, generated from the enums and the limits
    (§4.4, §12.1). The same list feeds the CREATE TABLE and _ensure_recipe_schema (database/bootstrap/)."""
    return {
        "ck_recipe_meal_type": f"meal_type IS NULL OR meal_type IN ({sql_in_list(RECIPE_MEAL_TYPES)})",
        "ck_recipe_extra_meal_types": (
            f"extra_meal_types <@ ARRAY[{sql_in_list(RECIPE_MEAL_TYPES)}]::varchar[]"
        ),
        "ck_recipe_extra_meal_types_need_main": (
            "cardinality(extra_meal_types) = 0 "
            "OR (meal_type IS NOT NULL AND NOT meal_type = ANY(extra_meal_types))"
        ),
        "ck_recipe_name_normalized": r"name <> '' AND name = regexp_replace(btrim(name), '\s+', ' ', 'g')",
        "ck_recipe_servings": _range_check("servings", RECIPE_SERVINGS_RANGE),
    }


def fridge_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `fridge` (§4.4, §12.1). The same list feeds the
    CREATE TABLE and _ensure_fridge_schema (database/bootstrap/)."""
    return {
        "ck_fridge_location": f"location IN ({sql_in_list(StorageLocation)})",
        "ck_fridge_name_normalized": (
            r"name IS NULL OR (name <> '' AND name = regexp_replace(btrim(name), '\s+', ' ', 'g'))"
        ),
        "ck_fridge_content_weight": _range_check("content_weight", FRIDGE_CONTENT_WEIGHT_RANGE),
        "ck_fridge_expires_after_stored": "expires_at > stored_at",
        "ck_fridge_closed_after_stored": "closed_at IS NULL OR closed_at >= stored_at",
        "ck_fridge_closed_reason": f"closed_reason IS NULL OR closed_reason IN ({sql_in_list(FridgeCloseReason)})",
        "ck_fridge_closed_reason_iff_closed": "(closed_at IS NULL) = (closed_reason IS NULL)",
    }


def tags_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `tags` (code_conventions.md §11.2.8).
    The same list feeds the CREATE TABLE and _ensure_tags_schema (database/bootstrap/)."""
    return {
        "ck_tags_system_key": f"system_key IS NULL OR system_key IN ({sql_in_list(SystemTag)})",
        # A system tag has no owner; a personal tag has one and no key.
        "ck_tags_owner": "(users_id IS NULL) = (system_key IS NOT NULL)",
        "ck_tags_name_normalized": r"name <> '' AND name = regexp_replace(btrim(name), '\s+', ' ', 'g')",
        "ck_tags_color": f"color ~ '{TAG_COLOR_PATTERN}'",
    }


def assistant_message_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `assistant_message` (code_conventions.md §11.2.9)."""
    usage_columns = (
        "input_tokens",
        "cache_creation_input_tokens",
        "cache_read_input_tokens",
        "output_tokens",
        "duration_ms",
    )
    usage_present = " AND ".join(f"{column} IS NOT NULL" for column in usage_columns)
    usage_absent = " AND ".join(f"{column} IS NULL" for column in usage_columns)
    return {
        "ck_assistant_message_role": f"role IN ({sql_in_list(AssistantRole)})",
        "ck_assistant_message_position": "position >= 1",
        # The API rejects an empty content: a row that could not be replayed is never stored.
        "ck_assistant_message_content": "jsonb_typeof(content) = 'array' AND jsonb_array_length(content) > 0",
        # Usage is of one answer of the model: on `assistant` rows, always; on the others, never.
        "ck_assistant_message_usage_role": (
            f"(role = '{AssistantRole.ASSISTANT.value}' AND {usage_present}) "
            f"OR (role IN ('{AssistantRole.USER.value}', '{AssistantRole.SYSTEM.value}') "
            f"AND {usage_absent} AND stop_reason IS NULL)"
        ),
        "ck_assistant_message_usage_non_negative": " AND ".join(
            f"({column} IS NULL OR {column} >= 0)" for column in usage_columns
        ),
    }


def assistant_photo_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `assistant_photo` (code_conventions.md §11.2.10)."""
    return {
        "ck_assistant_photo_order": f"photo_order BETWEEN 1 AND {ASSISTANT_PHOTOS_MAX}",
        # The stored size is the size of the stored bytes, never a guess.
        "ck_assistant_photo_size": "size_bytes > 0 AND size_bytes = octet_length(image)",
    }


def insulin_brand_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `insulin_brand` (code §11.2.7, measurement §8.4).
    The same list feeds the CREATE TABLE and _ensure_insulin_pen_schema (database/bootstrap/)."""
    return {
        "ck_insulin_brand_name_normalized": r"name <> '' AND name = regexp_replace(btrim(name), '\s+', ' ', 'g')",
        "ck_insulin_brand_insulin_type": f"insulin_type IN ({sql_in_list(InsulinType)})",
        "ck_insulin_brand_in_use_days": (
            f"in_use_days >= {int(IN_USE_DAYS_RANGE.minimum)} AND in_use_days <= {int(IN_USE_DAYS_RANGE.maximum)}"
        ),
        "ck_insulin_brand_pen_units": _range_check("pen_units", PEN_UNITS_RANGE),
    }


def insulin_pen_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `insulin_pen` (code §11.2.7, measurement §8.4)."""
    return {
        "ck_insulin_pen_format": f"format IN ({sql_in_list(PenFormat)})",
        "ck_insulin_pen_capacity_units": _range_check("capacity_units", PEN_UNITS_RANGE),
        "ck_insulin_pen_expires_after_opened": "expires_at > opened_at",
        "ck_insulin_pen_closed_after_opened": "closed_at IS NULL OR closed_at >= opened_at",
        "ck_insulin_pen_closed_reason": f"closed_reason IS NULL OR closed_reason IN ({sql_in_list(PenCloseReason)})",
        "ck_insulin_pen_closed_reason_iff_closed": "(closed_at IS NULL) = (closed_reason IS NULL)",
    }


class DBSchema:
    extensions = """
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
    """
    
    users = f"""
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        email VARCHAR(255) NOT NULL,
        username VARCHAR(50) NOT NULL,
        password_hash TEXT NOT NULL,
        -- Reserved on purpose: no endpoint, service or query uses it yet.
        -- It is kept ready for a future roles/permissions system (e.g.
        -- telling admin accounts apart from regular ones) without having
        -- to migrate the schema when it is needed.
        -- Do not implement authorization logic based on this column
        -- without documenting the decision first (see CLAUDE.md, missing
        -- conventions).
        category VARCHAR(255) CHECK (category IN ('admin', 'common')),
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        last_login_at TIMESTAMPTZ,
        -- Chart of the history's day the user chose; kept until changed (frontend 9.14).
        history_chart VARCHAR(20) NOT NULL DEFAULT '{HistoryChart.BARS.value}'
            CONSTRAINT ck_users_history_chart CHECK (history_chart IN ({sql_in_list(HistoryChart)})),
        -- How the user fills the food forms' nutrition label; the last used (frontend 9.1).
        label_mode VARCHAR(10) NOT NULL DEFAULT '{LabelMode.FIELDS.value}'
            CONSTRAINT ck_users_label_mode CHECK (label_mode IN ({sql_in_list(LabelMode)})),
        -- How much the user logs: mode, preset and, only with custom, the ticked fields (frontend 9.27, code 11.2.21).
        logging_mode VARCHAR(10) NOT NULL DEFAULT '{LoggingMode.MEALS.value}'
            CONSTRAINT ck_users_logging_mode CHECK (logging_mode IN ({sql_in_list(LoggingMode)})),
        logging_preset VARCHAR(10) NOT NULL DEFAULT '{LoggingPreset.ALL.value}'
            CONSTRAINT ck_users_logging_preset CHECK (logging_preset IN ({sql_in_list(LoggingPreset)})),
        logging_fields VARCHAR(30)[]
            CONSTRAINT ck_users_logging_fields CHECK ({USERS_LOGGING_FIELDS_CHECK}),
        -- Carbs (g) from which a planned meal gets insulin by default (measurement 8.2).
        auto_insulin_min_carbs INTEGER NOT NULL DEFAULT {AUTO_INSULIN_MIN_CARBS_DEFAULT}
            CONSTRAINT ck_users_auto_insulin_min_carbs
            CHECK (auto_insulin_min_carbs BETWEEN {int(AUTO_INSULIN_MIN_CARBS_RANGE.minimum)} AND {int(AUTO_INSULIN_MIN_CARBS_RANGE.maximum)}),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """
    # The unique indexes on normalized email/username do NOT go here: on a
    # legacy install (`mail` column, no `username` yet) this statement would
    # run before _ensure_users_schema migrates those columns, and the
    # CREATE INDEX would fail on a missing column. _ensure_users_schema creates
    # them (idempotent, checked first) once the schema is migrated — see db_init.py.

    # Its indexes are in _ensure_auth_sessions_schema, which checks first: CREATE
    # INDEX IF NOT EXISTS locks the table on every start (§12.2).
    auth_sessions = """
    CREATE TABLE IF NOT EXISTS auth_sessions (
        id BIGSERIAL PRIMARY KEY,
        user_id INTEGER NOT NULL,
        session_token_hash CHAR(64) NOT NULL,
        csrf_token_hash CHAR(64) NOT NULL,
        ip_hash CHAR(64),
        user_agent_hash CHAR(64),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        last_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        expires_at TIMESTAMPTZ NOT NULL,
        revoked_at TIMESTAMPTZ,
        CONSTRAINT fk_auth_sessions_user_id_users
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        CONSTRAINT uq_auth_sessions_session_token_hash
            UNIQUE (session_token_hash),
        CONSTRAINT ck_auth_sessions_expiry_after_creation CHECK (expires_at > created_at),
        CONSTRAINT ck_auth_sessions_last_seen_after_creation CHECK (last_seen_at >= created_at),
        CONSTRAINT ck_auth_sessions_revoked_after_creation CHECK (revoked_at IS NULL OR revoked_at >= created_at)
    );
    """

    auth_rate_limits = """
    CREATE TABLE IF NOT EXISTS auth_rate_limits (
        key_hash CHAR(64) PRIMARY KEY,
        attempts INTEGER NOT NULL DEFAULT 0,
        first_attempt_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        blocked_until TIMESTAMPTZ,
        CONSTRAINT ck_auth_rate_limits_attempts_non_negative CHECK (attempts >= 0),
        CONSTRAINT ck_auth_rate_limits_blocked_after_first CHECK (blocked_until IS NULL OR blocked_until >= first_attempt_at)
    );
    """

    food_brands = """
    CREATE TABLE IF NOT EXISTS food_brands (
        id SERIAL PRIMARY KEY,
        code VARCHAR(255) NOT NULL,          -- normalized stable key
        label VARCHAR(255) NOT NULL,         -- visible label, exactly as the user writes it
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_by INTEGER,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_food_brands_created_by_users
            FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
        CONSTRAINT ck_food_brands_code_normalized
            CHECK (code = regexp_replace(btrim(lower(code)), '\\s+', ' ', 'g')),
        CONSTRAINT ck_food_brands_label_not_blank
            CHECK (btrim(label) <> '')
    );
    """
    # uq_food_brands_code does NOT go here for the same reason as in `users`: on
    # a legacy install (`name` column, no `code` yet) the CREATE INDEX would
    # fail before _ensure_food_brands_schema migrates the column.
    # _ensure_food_brands_schema creates it (idempotent) after the migration.

    @classmethod
    def insulin_injections(cls):
        """Generate insulin_injections table SQL with enums as source of truth."""
        insulin_type_list = sql_in_list(InsulinType)
        injection_zone_list = sql_in_list(InjectionZone)
        return f"""
    CREATE TABLE IF NOT EXISTS insulin_injections (
        id SERIAL PRIMARY KEY,
        users_id INTEGER NOT NULL,
        intake_event_id INTEGER,
        shot_time TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        insulin_type VARCHAR(20) NOT NULL,
        units REAL,
        injection_zone VARCHAR(50),
        notes TEXT,
        needle_leak BOOLEAN,
        skin_pinch BOOLEAN,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        timezone_at_event TEXT NOT NULL DEFAULT 'Europe/Madrid',
        -- The pen it came from; NULL only before pens existed (measurement 8.4).
        -- Deferred NO ACTION (code 11.2.7): a used pen is closed, never deleted.
        insulin_pen_id INTEGER
            CONSTRAINT fk_insulin_injections_insulin_pen_id_insulin_pen
            REFERENCES insulin_pen(id) ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED,
        CONSTRAINT fk_insulin_injections_users_id_users
            FOREIGN KEY (users_id) REFERENCES users(id) ON DELETE CASCADE,
        CONSTRAINT fk_insulin_injections_intake_event_id_intake_event
            FOREIGN KEY (intake_event_id) REFERENCES intake_event(id) ON DELETE SET NULL,
        CONSTRAINT ck_insulin_injections_insulin_type
            CHECK (insulin_type IN ({insulin_type_list})),
        CONSTRAINT ck_insulin_injections_units_by_type
            CHECK (
                (insulin_type = 'basal' AND units IS NOT NULL AND units > 0)
                OR (insulin_type = 'rapid' AND (units IS NULL OR units > 0))
            ),
        CONSTRAINT ck_insulin_injections_units_step
            CHECK (units IS NULL OR (units * 2) = floor(units * 2)),
        CONSTRAINT ck_insulin_injections_injection_zone
            CHECK (injection_zone IS NULL OR injection_zone IN ({injection_zone_list}))
    );
    """

    # Previous version of an injection on every change or deletion (code_conventions.md
    # §11.10, decision 2026-11-17). Written only by the trigger of db_init.py, so it
    # also covers changes made outside the app; the runtime can only read it.
    insulin_injection_history = """
    CREATE TABLE IF NOT EXISTS insulin_injection_history (
        id SERIAL CONSTRAINT pk_insulin_injection_history PRIMARY KEY,
        insulin_injection_id INTEGER NOT NULL, -- No FK: the injection may have been deleted, and its history stays
        users_id INTEGER NOT NULL
            CONSTRAINT fk_insulin_injection_history_users_id_users
            REFERENCES users(id) ON DELETE RESTRICT,
        operation VARCHAR(10) NOT NULL
            CONSTRAINT ck_insulin_injection_history_operation
            CHECK (operation IN ('update', 'delete')),
        old_row JSONB NOT NULL, -- The whole row before the change; the new values are in the row or in the next entry
        changed_by_role TEXT NOT NULL DEFAULT session_user, -- Database role: the app's, or another one for a change made by hand
        changed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """

    @classmethod
    def meal_type_schedule(cls):
        """
        Generate meal_type_schedule table SQL. Per-user time slots for the
        meal_type assigned automatically to an intake_event created without
        going through the cart (decision 2026-09-11). There is only one row per
        (users_id, meal_type) when the user has customized that slot from
        /settings/meal_type_schedule; if there is no row, the default lives in
        code (domain/meal_type_schedule.py:DEFAULT_MEAL_TYPE_WINDOWS), not in
        the database, so no rows need to be seeded when a new user signs up.

        meal_type is restricted to AUTO_ASSIGNABLE_MEAL_TYPES, not to the full
        MealType enum: snack and rescue are always manual and must never be
        able to have a time slot here.
        """
        auto_meal_type_list = sql_in_list(AUTO_ASSIGNABLE_MEAL_TYPES)
        return f"""
    CREATE TABLE IF NOT EXISTS meal_type_schedule (
        id SERIAL PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_meal_type_schedule_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        meal_type VARCHAR(50) NOT NULL
            CONSTRAINT ck_meal_type_schedule_meal_type
            CHECK (meal_type IN ({auto_meal_type_list})),
        start_time TIME NOT NULL,
        end_time TIME NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_meal_type_schedule_users_id_meal_type
            UNIQUE (users_id, meal_type),
        CONSTRAINT ck_meal_type_schedule_start_end_distinct
            CHECK (start_time <> end_time) -- a degenerate slot (start = end) would cover no hour; it is rejected on save and never allowed to persist
    );
    """


    @classmethod
    def catalog(cls):
        """Generate the catalog table SQL with enums and limits as source of truth."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})"
            for name, expression in catalog_check_constraints().items()
        )
        return f"""
    -- Owner: created_by. In catalog, creator = owner and there are no transfers
    -- (code_conventions.md §11.2.2). created_by IS NULL = general library: always
    -- published (ck_catalog_library_published), nobody edits, archives or versions it.
    -- Visibility: personal / published (§11.4.1), enforced in SQL.
    -- Lifecycle: archivable, irreversible (no restore_, decision 2026-09-23).
    -- Deleting a user: SET NULL -> their foods join the general library (blocked today, portion_detail H4).
    -- Concurrency: last write wins on edit (§6.7, monousuario; decision in feedback 24).
    -- Uniqueness: partial unique indexes uq_catalog_* live in the catalog bootstrap (database/bootstrap/foods.py).
    CREATE TABLE IF NOT EXISTS catalog (
        id SERIAL CONSTRAINT pk_catalog PRIMARY KEY,
        created_by INTEGER
            CONSTRAINT fk_catalog_created_by_users
            REFERENCES users(id) ON DELETE SET NULL,
        origin_root_id INTEGER
            CONSTRAINT fk_catalog_origin_root_id_catalog
            REFERENCES catalog(id) ON DELETE SET NULL,
        name VARCHAR(255) NOT NULL,
        brand_id INTEGER,
        category VARCHAR(100) NOT NULL,
        subtype VARCHAR(100) NOT NULL,
        initial_state VARCHAR(50),
        nutriscore VARCHAR(1),
        nova INTEGER,
        yuka INTEGER,
        default_portion REAL,
        calories_100g REAL,
        carbs_100g REAL,
        sugars_100g REAL,
        fats_100g REAL,
        saturated_100g REAL,
        proteins_100g REAL,
        fiber_100g REAL,
        caffeine REAL,
        alcohol REAL,
        barcode VARCHAR(48),
        cooking_factor REAL,
        macros_source VARCHAR(50), -- U1: where the macros come from; the food's data, read live by portions (measurement §6.11)
        default_amount_method VARCHAR(50), -- U2: copied to each new portion (measurement §6.11)
        serving_method VARCHAR(50), -- what its serving is, as a U2 code; the + of a row copies it to the portion (measurement §6.11)
        macros_confidence INTEGER, -- declared 0-2 (measurement §6.10)
        prefill_source VARCHAR(20), -- where the form's first values came from; the saved values are the user's (measurement §12.1)
        prefill_source_id VARCHAR(64),
        needs_review BOOLEAN NOT NULL DEFAULT FALSE, -- provisional, made by the assistant until the owner reviews it (§11.2.2)
        search_name TEXT GENERATED ALWAYS AS ({search_text_sql("name")}) STORED, -- what the search compares with (§11.7)
        is_published BOOLEAN NOT NULL DEFAULT FALSE,
        deleted_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_catalog_brand_id_food_brands
            FOREIGN KEY (brand_id) REFERENCES food_brands(id) ON DELETE SET NULL,
{check_lines}
    );
    """

    @classmethod
    def manual_intake(cls):
        """Generate the manual_intake table SQL with enums and limits as source of truth."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})"
            for name, expression in manual_intake_check_constraints().items()
        )
        return f"""
    -- Dishes prepared by someone (a place or a person), even when their macros
    -- are known (code_conventions.md §11.2.3).
    -- Owner: created_by, NOT NULL. Creator = owner, no transfers, no general
    -- library of dishes (§11.2.3).
    -- Two kinds of row: reusable dish (is_quick_add = FALSE) and quick add
    -- (is_quick_add = TRUE: never listed, never published, outside the unique indexes).
    -- Visibility: personal / published (§11.4.1), enforced in SQL.
    -- Lifecycle: archivable, irreversible (no restore_), same contract as catalog.
    -- Deleting a user: CASCADE (blocked today by portion_detail RESTRICT, decision 2026-09-22).
    -- Concurrency: last write wins on edit (§6.7, §6.10, §11.2.3).
    -- Uniqueness: partial unique indexes uq_manual_intake_* live in _ensure_manual_intake_schema (database/bootstrap/).
    CREATE TABLE IF NOT EXISTS manual_intake (
        id SERIAL CONSTRAINT pk_manual_intake PRIMARY KEY,
        created_by INTEGER NOT NULL
            CONSTRAINT fk_manual_intake_created_by_users
            REFERENCES users(id) ON DELETE CASCADE,
        origin_root_id INTEGER
            CONSTRAINT fk_manual_intake_origin_root_id_manual_intake
            REFERENCES manual_intake(id) ON DELETE SET NULL,
        name VARCHAR(255) NOT NULL, -- stored normalized (domain/food.normalize_food_text)
        description TEXT, -- domain limit 500 (MANUAL_INTAKE_DESCRIPTION_MAX_LENGTH, §7.3); also the quick-add notes
        subtype VARCHAR(100), -- optional (decision 2026-10-09)
        origin VARCHAR(255), -- who or where made it; free text, stored normalized; part of the duplicate concept
        default_portion REAL, -- serving in g; NULL = no serving (measurement §5.3)
        calories_100g REAL,
        carbs_100g REAL NOT NULL, -- 0 is valid; "unknown" is not (§11.2.3)
        sugars_100g REAL,
        fats_100g REAL,
        saturated_100g REAL,
        proteins_100g REAL,
        fiber_100g REAL,
        caffeine REAL, -- mg/100 g
        alcohol REAL, -- g/100 g
        glycemic_index VARCHAR(20), -- declared absorption speed (measurement §5.5)
        ig_confidence INTEGER, -- declared 0-2 (measurement §6.10)
        macros_confidence INTEGER, -- declared 0-2 (measurement §6.10)
        macros_source VARCHAR(50), -- U1: the dish's data, read live by portions (measurement §6.11)
        default_amount_method VARCHAR(50), -- U2: copied to each new portion (measurement §6.11)
        serving_method VARCHAR(50), -- what its serving is, as a U2 code; the + of a row copies it to the portion (measurement §6.11)
        estimate_basis VARCHAR(50), -- U1b: what an AI quick add was estimated from (study §6.3)
        estimate_reference_id INTEGER -- its group: the first quick add of that dish at that place (code §8.12)
            CONSTRAINT fk_manual_intake_estimate_reference_id_manual_intake
            REFERENCES manual_intake(id) ON DELETE SET NULL,
        is_quick_add BOOLEAN NOT NULL DEFAULT FALSE,
        needs_review BOOLEAN NOT NULL DEFAULT FALSE, -- provisional, made by the assistant until the owner reviews it (§11.2.2)
        is_published BOOLEAN NOT NULL DEFAULT FALSE,
        deleted_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
{check_lines}
    );
    """

    @classmethod
    def ciqual_food(cls):
        """Local copy of Ciqual (measurement_conventions.md §12.3)."""
        return f"""
    -- Reference data with no owner, read-only for the app (db_init revokes its
    -- writes). Each load replaces the whole table (scripts/ciqual/load_ciqual.sh).
    CREATE TABLE IF NOT EXISTS ciqual_food (
        code INTEGER CONSTRAINT pk_ciqual_food PRIMARY KEY,
        name_es VARCHAR(255) NOT NULL,
        name_en VARCHAR(255) NOT NULL,
        name_fr VARCHAR(255) NOT NULL,
        category_hint VARCHAR(255),
        subtype VARCHAR(100),
        calories_100g REAL,
        carbs_100g REAL NOT NULL,
        sugars_100g REAL,
        fats_100g REAL NOT NULL,
        saturated_100g REAL,
        proteins_100g REAL NOT NULL,
        fiber_100g REAL,
        alcohol REAL,
        carbs_confidence VARCHAR(1),
        fats_confidence VARCHAR(1),
        proteins_confidence VARCHAR(1),
        value_notes VARCHAR(255), -- original "traces" (stored as 0) or "< x" (stored as x/2)
        export_date DATE NOT NULL,
        search_text TEXT GENERATED ALWAYS AS ({search_text_sql("name_es || ' ' || name_en")}) STORED
    );
    """

    @classmethod
    def off_product(cls):
        """Local copy of Open Food Facts (measurement_conventions.md §12.2)."""
        return f"""
    -- Reference data with no owner: visible to every user and read-only for the
    -- app (db_init revokes its writes). Each load replaces the whole table, in
    -- one transaction (scripts/off/load_off.sh). Filters: measurement §12.2.
    CREATE TABLE IF NOT EXISTS off_product (
        code VARCHAR({CATALOG_BARCODE_MAX_LENGTH}) CONSTRAINT pk_off_product PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        brand VARCHAR(255),
        categories TEXT,
        calories_100g REAL,
        carbs_100g REAL NOT NULL,
        sugars_100g REAL,
        fats_100g REAL NOT NULL,
        saturated_100g REAL,
        proteins_100g REAL NOT NULL,
        fiber_100g REAL,
        caffeine REAL, -- mg/100 g
        alcohol_vol REAL, -- % vol, as OFF declares it; converted on prefill
        default_portion REAL,
        nutriscore VARCHAR(1),
        nova INTEGER,
        ciqual_food_code INTEGER,
        unique_scans_n INTEGER,
        source_modified_at TIMESTAMPTZ,
        export_date DATE NOT NULL,
        name_is_store_brand BOOLEAN NOT NULL DEFAULT FALSE, -- out of the text search, still found by barcode (measurement §12.2)
        search_text TEXT GENERATED ALWAYS AS ({search_text_sql("name || ' ' || coalesce(brand, '')")}) STORED,
        CONSTRAINT ck_off_product_code_format
            CHECK (code ~ '^[0-9]{{{CATALOG_BARCODE_MIN_LENGTH},{CATALOG_BARCODE_MAX_LENGTH}}}$')
    );
    """

    @classmethod
    def insulin_brand(cls):
        """An insulin as the user uses it: name, type, days in use and units per pen.
        Hybrid by use (code_conventions.md §11.2.7): archived if a pen uses it."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})"
            for name, expression in insulin_brand_check_constraints().items()
        )
        return f"""
    CREATE TABLE IF NOT EXISTS insulin_brand (
        id SERIAL CONSTRAINT pk_insulin_brand PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_insulin_brand_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        name VARCHAR(100) NOT NULL, -- stored normalized; unique per user among active brands (uq_insulin_brand_users_id_name)
        insulin_type VARCHAR(20) NOT NULL, -- InsulinType; fixed once a pen uses the brand (measurement 8.4)
        in_use_days INTEGER NOT NULL DEFAULT {DEFAULT_IN_USE_DAYS}, -- days a pen keeps once opened
        pen_units REAL NOT NULL DEFAULT {DEFAULT_PEN_UNITS:g}, -- units in a full pen
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        deleted_at TIMESTAMPTZ, -- archived: it had pens when it was deleted (§11.2.7)
{check_lines}
    );
    """

    @classmethod
    def insulin_pen(cls):
        """One insulin pen or cartridge taken out of the fridge. Hybrid by use, like
        `fridge` (code_conventions.md §11.2.7); what is left is computed live
        from its injections (measurement_conventions.md §8.4)."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})"
            for name, expression in insulin_pen_check_constraints().items()
        )
        return f"""
    CREATE TABLE IF NOT EXISTS insulin_pen (
        id SERIAL CONSTRAINT pk_insulin_pen PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_insulin_pen_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        -- Deferred NO ACTION (§11.2.7): a brand used by a pen is archived, never deleted.
        insulin_brand_id INTEGER NOT NULL
            CONSTRAINT fk_insulin_pen_insulin_brand_id_insulin_brand
            REFERENCES insulin_brand(id) ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED,
        format VARCHAR(20) NOT NULL, -- PenFormat
        opened_at TIMESTAMPTZ NOT NULL, -- taken out of the fridge
        expires_at TIMESTAMPTZ NOT NULL, -- opened_at + the brand's days in use; editable
        capacity_units REAL NOT NULL, -- copied from the brand; editable
        closed_at TIMESTAMPTZ, -- NULL = in use
        closed_reason VARCHAR(20), -- PenCloseReason; NULL iff open
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
{check_lines}
    );
    """

    @classmethod
    def fridge(cls):
        """A container in the fridge or the freezer. Lifecycle and contract:
        code_conventions.md §11.2.6; model: measurement_conventions.md §4.8."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})" for name, expression in fridge_check_constraints().items()
        )
        return f"""
    CREATE TABLE IF NOT EXISTS fridge (
        id SERIAL CONSTRAINT pk_fridge PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_fridge_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        name VARCHAR(255), -- NULL = name derived from its ingredients (measurement 4.6.3); stored normalized
        location VARCHAR(20) NOT NULL, -- StorageLocation: where it is now; past places are in fridge_move
        stored_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, -- when it entered the fridge or the freezer
        expires_at TIMESTAMPTZ NOT NULL, -- set by the app from domain.fridge.default_expires_at; editable (4.8.2)
        content_weight REAL, -- real weight of the content in grams, weighed by the user; never derived from the portions (4.8.3)
        closed_at TIMESTAMPTZ, -- NULL = still in the fridge or the freezer (§11.2.6)
        closed_reason VARCHAR(20), -- FridgeCloseReason: emptied (can reopen) or discarded; NULL iff open
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
{check_lines}
    );
    """

    # Dependent of `fridge` (code_conventions.md §11.2.1): each row is one change of
    # place, the history the study reads to know how long a container was frozen
    # (measurement_conventions.md 4.8.4). Rows are never updated.
    fridge_move = f"""
    CREATE TABLE IF NOT EXISTS fridge_move (
        id SERIAL CONSTRAINT pk_fridge_move PRIMARY KEY,
        fridge_id INTEGER NOT NULL
            CONSTRAINT fk_fridge_move_fridge_id_fridge
            REFERENCES fridge(id) ON DELETE CASCADE,
        from_location VARCHAR(20) NOT NULL
            CONSTRAINT ck_fridge_move_from_location
            CHECK (from_location IN ({sql_in_list(StorageLocation)})),
        to_location VARCHAR(20) NOT NULL
            CONSTRAINT ck_fridge_move_to_location
            CHECK (to_location IN ({sql_in_list(StorageLocation)})),
        moved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT ck_fridge_move_locations_differ CHECK (from_location <> to_location)
    );
    """

    # Conversations of the assistant (code_conventions.md §8.12, §11.2.9): private,
    # one per meal, kept to measure and audit what the assistant proposed.
    assistant_conversation = """
    CREATE TABLE IF NOT EXISTS assistant_conversation (
        id SERIAL CONSTRAINT pk_assistant_conversation PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_assistant_conversation_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        intake_event_id INTEGER -- the meal it writes to; NULL until its first add, or after the meal is deleted. Same owner, checked by the query that links it (§5.3)
            CONSTRAINT fk_assistant_conversation_intake_event_id_intake_event
            REFERENCES intake_event(id) ON DELETE SET NULL,
        model VARCHAR(100) NOT NULL, -- ASSISTANT_MODEL when it started; it is audit data, not a setting
        without_meal BOOLEAN NOT NULL DEFAULT FALSE, -- `No meal` in Add to: only drafts of new foods and recipes, never a meal (§8.12)
        hidden_at TIMESTAMPTZ, -- hidden from the list of chats by its owner; NULL = shown. Past chats still show it (frontend §9.11)
        title VARCHAR(60), -- a few words the model gives it after its first answer (§8.12, "Títulos"); NULL = its first message stands in
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, -- last message or link to its meal
        CONSTRAINT ck_assistant_conversation_without_meal CHECK (NOT (without_meal AND intake_event_id IS NOT NULL))
    );
    """

    @classmethod
    def assistant_message(cls):
        """One message of the Claude API, as sent or received, in order (§11.2.9).
        Insert-only: the conversation is replayed from these rows."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})"
            for name, expression in assistant_message_check_constraints().items()
        )
        return f"""
    CREATE TABLE IF NOT EXISTS assistant_message (
        id SERIAL CONSTRAINT pk_assistant_message PRIMARY KEY,
        conversation_id INTEGER NOT NULL
            CONSTRAINT fk_assistant_message_conversation_id_assistant_conversation
            REFERENCES assistant_conversation(id) ON DELETE CASCADE,
        position INTEGER NOT NULL, -- order inside its conversation, from 1
        role VARCHAR(20) NOT NULL, -- AssistantRole
        content JSONB NOT NULL, -- content blocks of the API; a photo is replaced by a text marker (the image is in assistant_photo)
        input_tokens INTEGER, -- usage of an `assistant` row (one answer of the model); NULL on `user` rows
        cache_creation_input_tokens INTEGER,
        cache_read_input_tokens INTEGER,
        output_tokens INTEGER,
        duration_ms INTEGER, -- time the API call took
        stop_reason VARCHAR(50), -- as the API returned it; open set, not a CHECK
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_assistant_message_conversation_id_position UNIQUE (conversation_id, position),
{check_lines}
    );
    """

    # Dishes read from restaurant menus (code_conventions.md §8.12, §11.2.12):
    # private, never published, deleted by their owner. Unique index in
    # _ensure_menu_schema (database/bootstrap/).
    # Tokens of the iPhone shortcuts (code_conventions.md §5.2.1, §11.2.13): only
    # their hash is kept; revoking sets revoked_at and never comes back.
    shortcut_token = """
    CREATE TABLE IF NOT EXISTS shortcut_token (
        id SERIAL CONSTRAINT pk_shortcut_token PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_shortcut_token_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        name VARCHAR(60) NOT NULL -- "iPhone", "Watch"; normalized
            CONSTRAINT ck_shortcut_token_name_normalized
            CHECK (name <> '' AND name = regexp_replace(btrim(name), '\\s+', ' ', 'g')),
        token_hash CHAR(64) NOT NULL CONSTRAINT uq_shortcut_token_token_hash UNIQUE, -- hash_token of the token, never the token
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        last_used_at TIMESTAMPTZ,
        revoked_at TIMESTAMPTZ
    );
    """

    # What is needed to undo a user's last change (code_conventions.md §11.2.14,
    # frontend §9.17): one row per user, written by services/undo.py.
    undo_action = """
    CREATE TABLE IF NOT EXISTS undo_action (
        id SERIAL CONSTRAINT pk_undo_action PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_undo_action_users_id_users
            REFERENCES users(id) ON DELETE CASCADE
            CONSTRAINT uq_undo_action_users_id UNIQUE, -- only the last change can be undone
        label VARCHAR(100) NOT NULL, -- what the bar says: "Deleted Rice"
        payload JSONB NOT NULL, -- the rows as they were, by table and scope; never leaves the server
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """

    menu_item = f"""
    CREATE TABLE IF NOT EXISTS menu_item (
        id SERIAL CONSTRAINT pk_menu_item PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_menu_item_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        place VARCHAR(255) NOT NULL -- where the menu is from; the `origin` of a dish estimated from it (§11.2.3)
            CONSTRAINT ck_menu_item_place_normalized
            CHECK (place <> '' AND place = regexp_replace(btrim(place), '\\s+', ' ', 'g')),
        name VARCHAR(255) NOT NULL -- as the menu writes it, normalized
            CONSTRAINT ck_menu_item_name_normalized
            CHECK (name <> '' AND name = regexp_replace(btrim(name), '\\s+', ' ', 'g')),
        description VARCHAR({MENU_ITEM_DESCRIPTION_MAX_LENGTH}), -- main ingredients in DiaBot's words, never copied; NULL = none
        section VARCHAR(20) NOT NULL
            CONSTRAINT ck_menu_item_section
            CHECK (section IN ({sql_in_list(MenuSection)})),
        price NUMERIC(8,2) -- as printed, no currency; NULL = not shown
            CONSTRAINT ck_menu_item_price
            CHECK (price IS NULL OR (price >= 0 AND price <= {MENU_PRICE_MAX})),
        macros_text VARCHAR({MENU_MACROS_MAX_LENGTH}), -- only what the menu prints, as smart macros; NULL = none
        macros_amount VARCHAR({MENU_MACROS_AMOUNT_MAX_LENGTH}), -- the amount macros_text is for ("whole dish", "100 g")
        CONSTRAINT ck_menu_item_macros CHECK ({MENU_ITEM_MACROS_CHECK}),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """

    @classmethod
    def assistant_photo(cls):
        """A photo the user sent to the assistant, as the model saw it (§11.2.10).
        Insert-only; it goes with its message."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})"
            for name, expression in assistant_photo_check_constraints().items()
        )
        return f"""
    CREATE TABLE IF NOT EXISTS assistant_photo (
        id SERIAL CONSTRAINT pk_assistant_photo PRIMARY KEY,
        assistant_message_id INTEGER NOT NULL -- the `user` message that carried it; owner through its conversation
            CONSTRAINT fk_assistant_photo_assistant_message_id_assistant_message
            REFERENCES assistant_message(id) ON DELETE CASCADE,
        photo_order INTEGER NOT NULL, -- order inside its message, from 1
        image BYTEA NOT NULL, -- JPEG re-encoded by the server, without metadata: the bytes the model received
        size_bytes INTEGER NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_assistant_photo_assistant_message_id_photo_order UNIQUE (assistant_message_id, photo_order),
{check_lines}
    );
    """

    # Messages answered in the background (code_conventions.md §8.12, §11.2.11):
    # the page polls the row while the model answers, also after leaving and coming back.
    assistant_turn = f"""
    CREATE TABLE IF NOT EXISTS assistant_turn (
        id SERIAL CONSTRAINT pk_assistant_turn PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_assistant_turn_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        conversation_id INTEGER -- NULL until the answer creates the conversation of a new chat
            CONSTRAINT fk_assistant_turn_conversation_id_assistant_conversation
            REFERENCES assistant_conversation(id) ON DELETE CASCADE,
        intake_event_id INTEGER -- the meal the answer wrote to, for `Add to`; NULL if none or deleted
            CONSTRAINT fk_assistant_turn_intake_event_id_intake_event
            REFERENCES intake_event(id) ON DELETE SET NULL,
        meal_created BOOLEAN NOT NULL DEFAULT FALSE, -- its first add created that meal
        status VARCHAR(20) NOT NULL
            CONSTRAINT ck_assistant_turn_status
            CHECK (status IN ({sql_in_list(AssistantTurnStatus)})),
        user_text TEXT NOT NULL DEFAULT '', -- what the user wrote, shown while it waits; the stored message is in assistant_message
        photo_count INTEGER NOT NULL DEFAULT 0
            CONSTRAINT ck_assistant_turn_photo_count CHECK (photo_count >= 0),
        notices JSONB NOT NULL DEFAULT '[]'::jsonb, -- notices shown under the answer (frontend §9.11)
        error_message VARCHAR(200), -- user-facing reason of a failed turn; the internal one is in the log
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        started_at TIMESTAMPTZ,
        finished_at TIMESTAMPTZ,
        seen_at TIMESTAMPTZ, -- when the page showed its outcome; an unseen one is reopened on coming back
        step VARCHAR(40), -- the last tool it ran, shown while it waits (§8.12, "En vivo"); NULL = no tool yet
        stop_requested_at TIMESTAMPTZ -- the user pressed Stop (§8.12, "Parar"); the turn ends at its next check
    );
    """

    @classmethod
    def tags(cls):
        """System tags (no owner, SystemTag key) and personal tags of one user
        (code_conventions.md §11.2.8). Unique indexes in _ensure_tags_schema (database/bootstrap/)."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})" for name, expression in tags_check_constraints().items()
        )
        return f"""
    CREATE TABLE IF NOT EXISTS tags (
        id SERIAL CONSTRAINT pk_tags PRIMARY KEY,
        users_id INTEGER -- owner of a personal tag; NULL on a system tag
            CONSTRAINT fk_tags_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        system_key VARCHAR(32), -- SystemTag; identifies a system tag, whose name is never shown (§11.2.8)
        name VARCHAR(100) NOT NULL, -- stored normalized; unique per owner ignoring case (uq_tags_users_id_name)
        color VARCHAR(64) NOT NULL DEFAULT 'hsl(0 80% 90%)', -- #RRGGBB or hsl(); ends in a style attribute
        description TEXT, -- unused for now (phase 2)
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
{check_lines}
    );
    """

    @classmethod
    def recipe(cls):
        """Lifecycle and contract: code_conventions.md §11.2.4."""
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})" for name, expression in recipe_check_constraints().items()
        )
        return f"""
    -- Uniqueness: partial unique indexes uq_recipe_* live in _ensure_recipe_schema (database/bootstrap/).
    CREATE TABLE IF NOT EXISTS recipe (
        id SERIAL CONSTRAINT pk_recipe PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_recipe_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        origin_root_id INTEGER
            CONSTRAINT fk_recipe_origin_root_id_recipe
            REFERENCES recipe(id) ON DELETE SET NULL,
        meal_type VARCHAR(50), -- the main one: what an event created from the recipe takes; never rescue
        extra_meal_types VARCHAR(50)[] NOT NULL DEFAULT '{{}}', -- others it is also eaten as; only for search (§11.2.4)
        name VARCHAR(255) NOT NULL, -- stored normalized (domain/food.normalize_food_text)
        notes TEXT, -- free text; domain limit RECIPE_NOTES_MAX_LENGTH (§7.3)
        servings INTEGER, -- NULL = the recipe is added whole (measurement §4.7)
        is_base BOOLEAN NOT NULL DEFAULT FALSE, -- a sauce, dough or batter: the cart shows it as one row (measurement §4.7, code §11.2.4)
        is_published BOOLEAN NOT NULL DEFAULT FALSE, -- no interface writes it until phase 2 (§11.4.1)
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        search_name TEXT GENERATED ALWAYS AS ({search_text_sql("name")}) STORED,
{check_lines}
    );
    """

    # Dependent of its user and its food (code_conventions.md §11.2.5): a favorite
    # means nothing without either, so all the foreign keys cascade, and nothing
    # clinical reads this table. Rows are never updated: only created_at. The
    # unique indexes are in _ensure_user_favorites_schema, which checks first:
    # CREATE INDEX IF NOT EXISTS locks the table on every start (§12.2).
    user_favorites = """
    CREATE TABLE IF NOT EXISTS user_favorites (
        id BIGSERIAL CONSTRAINT pk_user_favorites PRIMARY KEY,
        user_id INTEGER NOT NULL
            CONSTRAINT fk_user_favorites_user_id_users REFERENCES users(id) ON DELETE CASCADE,
        catalog_id INTEGER
            CONSTRAINT fk_user_favorites_catalog_id_catalog REFERENCES catalog(id) ON DELETE CASCADE,
        manual_intake_id INTEGER
            CONSTRAINT fk_user_favorites_manual_intake_id_manual_intake REFERENCES manual_intake(id) ON DELETE CASCADE,
        recipe_id INTEGER
            CONSTRAINT fk_user_favorites_recipe_id_recipe REFERENCES recipe(id) ON DELETE CASCADE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT ck_user_favorites_one_entry CHECK (num_nonnulls(catalog_id, manual_intake_id, recipe_id) = 1)
    );
    """

    # Dependent of its user, its tag and its food (code_conventions.md §11.2.8): one
    # user put one tag on one food, dish or recipe. Private: nobody else reads it.
    # Unique indexes in _ensure_tags_schema (database/bootstrap/).
    linked_tags = """
    CREATE TABLE IF NOT EXISTS linked_tags (
        id SERIAL CONSTRAINT pk_linked_tags PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_linked_tags_users_id_users REFERENCES users(id) ON DELETE CASCADE,
        tag_id INTEGER NOT NULL
            CONSTRAINT fk_linked_tags_tag_id_tags REFERENCES tags(id) ON DELETE CASCADE,
        catalog_id INTEGER
            CONSTRAINT fk_linked_tags_catalog_id_catalog REFERENCES catalog(id) ON DELETE CASCADE,
        recipe_id INTEGER
            CONSTRAINT fk_linked_tags_recipe_id_recipe REFERENCES recipe(id) ON DELETE CASCADE,
        manual_intake_id INTEGER
            CONSTRAINT fk_linked_tags_manual_intake_id_manual_intake REFERENCES manual_intake(id) ON DELETE CASCADE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT ck_linked_tags_one_entry CHECK (num_nonnulls(catalog_id, recipe_id, manual_intake_id) = 1)
    );
    """

    # Non-archivable preference of its user (code_conventions.md §11.2.24): the
    # oils and dressings the cart adds to a plate with one tap. Private. A meal
    # never references it: the portion it adds is an ordinary one.
    splash_button = f"""
    CREATE TABLE IF NOT EXISTS splash_button (
        id SERIAL CONSTRAINT pk_splash_button PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_splash_button_users_id_users REFERENCES users(id) ON DELETE CASCADE,
        catalog_id INTEGER
            CONSTRAINT fk_splash_button_catalog_id_catalog REFERENCES catalog(id) ON DELETE CASCADE,
        manual_intake_id INTEGER
            CONSTRAINT fk_splash_button_manual_intake_id_manual_intake REFERENCES manual_intake(id) ON DELETE CASCADE,
        amount_g REAL NOT NULL -- grams one tap adds
            CONSTRAINT ck_splash_button_amount_g
            CHECK ({_range_check("amount_g", SPLASH_BUTTON_AMOUNT_RANGE)}),
        position SMALLINT NOT NULL -- order of the buttons, from 1; kept without gaps
            CONSTRAINT ck_splash_button_position CHECK (position BETWEEN 1 AND {SPLASH_BUTTONS_MAX}),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT ck_splash_button_one_entry CHECK (num_nonnulls(catalog_id, manual_intake_id) = 1),
        -- One button per food: adding it again changes its grams.
        CONSTRAINT uq_splash_button_users_id_catalog_id_manual_intake_id
            UNIQUE NULLS NOT DISTINCT (users_id, catalog_id, manual_intake_id),
        -- Checked at the end of each statement: removing one moves the next ones up at once.
        CONSTRAINT uq_splash_button_users_id_position UNIQUE (users_id, position) DEFERRABLE INITIALLY IMMEDIATE
    );
    """

    @classmethod
    def intake_event(cls):
        """Generate intake_event table SQL with enums as source of truth."""
        state_list = sql_in_list(IntakeEventState)
        meal_type_list = sql_in_list(MealType)
        injection_zone_list = sql_in_list(InjectionZone)
        return f"""
    CREATE TABLE IF NOT EXISTS intake_event (
        id SERIAL PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_intake_event_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,

        state VARCHAR(20) NOT NULL
            CONSTRAINT ck_intake_event_state
            CHECK (state IN ({state_list})), -- Determines whether this meal is in the cart (planned) or has been definitively consumed
        meal_type VARCHAR(50)
            CONSTRAINT ck_intake_event_meal_type
            CHECK (meal_type IS NULL OR meal_type IN ({meal_type_list})), -- Should be modifiable while still in the cart, in case it was added late or needs correction
        name VARCHAR(255), -- Name for this meal event, useful when there are multiple carts and the user wants to label each one. Editable at any time.

        meal_time TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP, -- Defaults to the moment it is added, but should be easy to change within the cart
        timezone_at_event TEXT NOT NULL DEFAULT 'Europe/Madrid', -- IANA key of the zone in which the user entered meal_time
        eating_out BOOLEAN, -- Whether the user is eating out; NULL = not said (hidden field, frontend 9.27). Adjustable in the cart.
        insulin_dose BOOLEAN DEFAULT TRUE, -- Whether this meal requires an insulin dose. Adjustable in the cart.
        insulin_dose_by_user BOOLEAN NOT NULL DEFAULT FALSE, -- TRUE once the user touched the insulin; until then insulin_dose follows the carbs (measurement 8.2)
        injection_zone VARCHAR(50)
            CONSTRAINT ck_intake_event_injection_zone
            CHECK (injection_zone IS NULL OR injection_zone IN ({injection_zone_list})), -- Temporary selection while the meal is still in the cart; definitive log goes to insulin_injections table when meal is confirmed
        insulin_pen_id INTEGER
            CONSTRAINT fk_intake_event_insulin_pen_id_insulin_pen
            REFERENCES insulin_pen(id) ON DELETE SET NULL, -- Draft like injection_zone: the pen of the bolus, copied to the injection on confirm (measurement 8.4)
        insulin_units REAL
            CONSTRAINT ck_intake_event_insulin_units
            CHECK (insulin_units IS NULL OR (insulin_units > 0 AND (insulin_units * 2) = floor(insulin_units * 2))), -- Draft dose of the bolus in U, same rule as insulin_injections.units (measurement 8.1)

        ingested_amount REAL
            CONSTRAINT ck_intake_event_ingested_amount
            CHECK (ingested_amount IS NULL OR (ingested_amount >= 0 AND ingested_amount <= 100000)), -- Snapshot set once at confirm: sum of amount from portion_detail (already scaled to what was actually eaten) at that instant. total_amount is never stored; it is computed live as SUM(amount) whenever needed (decision 2026-09-10). 100000 g (100 kg) is a sanity ceiling, not a clinical one (measurement_conventions.md §6.9.2, decision 2026-09-10).

        amount_confidence REAL
            CONSTRAINT ck_intake_event_amount_confidence
            CHECK (amount_confidence >= 0 AND amount_confidence <= 1), -- Snapshot at confirm: share of the served weight whose amount_method is a scale or the package weight (measurement_conventions.md 6.4)

        -- quality_confidence and the six *_coverage are not stored: they depend on
        -- the food's macros and macros_source, so they are computed live from the
        -- portions (measurement_conventions.md §6.9.4).

        ended_at TIMESTAMPTZ, -- When the meal was finished, typed or set with `Now`; NULL = not recorded. After meal_time and not in the future, checked when written (study_conventions.md 6.3)
        is_rough BOOLEAN NOT NULL DEFAULT FALSE, -- Meal without detail: no plates or portions, only the rough fields below. Born consumed, never through confirm (study_conventions.md 6.3, measurement_conventions.md 6.8)
        rough_carbs REAL
            CONSTRAINT ck_intake_event_rough_carbs
            CHECK (rough_carbs IS NULL OR (rough_carbs >= 0 AND rough_carbs <= 1000)), -- Rough guess of the meal's carbs in g; NULL = no idea. 1000 g is a sanity ceiling, not a clinical one
        rough_high_fat BOOLEAN, -- The rough meal was fatty; NULL = not given (study_conventions.md 6.3)
        rough_high_protein BOOLEAN, -- The rough meal was rich in protein; NULL = not given (study_conventions.md 6.3)
        CONSTRAINT ck_intake_event_rough_consumed CHECK (NOT is_rough OR state = 'consumed'),
        rough_detailed_at TIMESTAMPTZ, -- When a meal without detail got its foods and became normal; its rough fields stay (study_conventions.md 6.3)
        CONSTRAINT ck_intake_event_rough_fields CHECK (
            is_rough OR rough_detailed_at IS NOT NULL
            OR (rough_carbs IS NULL AND rough_high_fat IS NULL AND rough_high_protein IS NULL)
        ),
        CONSTRAINT ck_intake_event_rough_detailed CHECK (rough_detailed_at IS NULL OR NOT is_rough),
        shortcut_request_id VARCHAR(64), -- The iPhone shortcut's id of the tap that logged it, unique per user: a resent tap never duplicates (code_conventions.md 5.2.1). NULL = not from the shortcut
        needs_review BOOLEAN NOT NULL DEFAULT FALSE, -- Logged by the shortcut and not accepted yet (frontend_conventions.md 9.16)
        CONSTRAINT ck_intake_event_review_from_shortcut CHECK (NOT needs_review OR shortcut_request_id IS NOT NULL),
        notes TEXT, -- Free-text note about the meal, edited from the cart card (input above "Confirm meal"). No physical limit: the 500-character cap is a domain rule (INTAKE_EVENT_NOTES_MAX_LENGTH in domain/intake_event.py), enforced at the boundary with 422 and never truncated (decision 2026-09-10, §7.3)
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        deleted_at TIMESTAMPTZ  -- soft delete; only used in state='consumed' (decision 2026-09-08)
    );
    """

    intake_plate = f"""
    CREATE TABLE IF NOT EXISTS intake_plate (
        id SERIAL CONSTRAINT pk_intake_plate PRIMARY KEY,
        intake_event_id INTEGER NOT NULL
            CONSTRAINT fk_intake_plate_intake_event_id_intake_event
            REFERENCES intake_event(id) ON DELETE CASCADE, -- A plate only exists inside its event

        name VARCHAR(255), -- NULL means the name is derived from the plate's first two ingredients (measurement_conventions.md 4.6.3); writing a name freezes it
        offset_minutes INTEGER
            CONSTRAINT ck_intake_plate_offset_minutes
            CHECK (offset_minutes IS NULL OR (offset_minutes >= -300 AND offset_minutes <= 300)), -- Template inherited by the portions added to this plate, not a clinical value; same sanity range as portion_detail.offset_minutes (measurement_conventions.md 4.5, 4.6.2)
        eaten_at TIMESTAMPTZ, -- Exact-time template the offset was written as; NULL = written in minutes. Inherited with the offset (measurement_conventions.md 4.5.1)
        eaten_fraction REAL
            CONSTRAINT ck_intake_plate_eaten_fraction
            CHECK ({EATEN_FRACTION_CHECK}), -- Share of the plate eaten, stored at confirm, above 1 for a dish repeated; NULL = not recorded (planned, or confirmed before 2026-11-17). What was served is amount / eaten_fraction (study_conventions.md 6.3)
        eaten_fraction_method VARCHAR(50)
            CONSTRAINT ck_intake_plate_eaten_fraction_method
            CHECK (eaten_fraction_method IS NULL OR eaten_fraction_method IN ({sql_in_list(FractionMethod)})), -- How eaten_fraction was obtained, marked by the user; NULL = eaten whole or not recorded (study_conventions.md 6.3)
        ended_at TIMESTAMPTZ, -- When this plate was finished; NULL = not recorded. Not shown on the last plate, which ends with its meal (study_conventions.md 6.3)

        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """

    recipe_plate = """
    -- Plates of a recipe (measurement_conventions.md 4.7). No offset: it is born when
    -- the recipe enters an event. The position order is deferrable so two plates can
    -- exchange it in one statement.
    CREATE TABLE IF NOT EXISTS recipe_plate (
        id SERIAL CONSTRAINT pk_recipe_plate PRIMARY KEY,
        recipe_id INTEGER NOT NULL
            CONSTRAINT fk_recipe_plate_recipe_id_recipe
            REFERENCES recipe(id) ON DELETE CASCADE,
        position INTEGER NOT NULL CONSTRAINT ck_recipe_plate_position CHECK (position >= 1),
        name VARCHAR(255), -- NULL = name derived from its ingredients (4.6.3)
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_recipe_plate_recipe_id_position UNIQUE (recipe_id, position) DEFERRABLE INITIALLY IMMEDIATE,
        CONSTRAINT uq_recipe_plate_recipe_id_id UNIQUE (recipe_id, id) -- target of the composite FK of portion_detail
    );
    """

    portion_detail = f"""
    CREATE TABLE IF NOT EXISTS portion_detail (
        id SERIAL CONSTRAINT pk_portion_detail PRIMARY KEY,

        -- ARC 1: Origin
        catalog_id INTEGER
            CONSTRAINT fk_portion_detail_catalog_id_catalog
            REFERENCES catalog(id) ON DELETE RESTRICT,
        manual_intake_id INTEGER
            CONSTRAINT fk_portion_detail_manual_intake_id_manual_intake
            REFERENCES manual_intake(id) ON DELETE RESTRICT,
        CONSTRAINT ck_portion_detail_single_origin
            CHECK (num_nonnulls(catalog_id, manual_intake_id) = 1),
        
        -- ARC 2: Destination
        intake_event_id INTEGER
            CONSTRAINT fk_portion_detail_intake_event_id_intake_event
            REFERENCES intake_event(id) ON DELETE CASCADE,
        fridge_id INTEGER
            CONSTRAINT fk_portion_detail_fridge_id_fridge
            REFERENCES fridge(id) ON DELETE CASCADE,
        recipe_id INTEGER
            CONSTRAINT fk_portion_detail_recipe_id_recipe
            REFERENCES recipe(id) ON DELETE CASCADE,
        CONSTRAINT ck_portion_detail_single_destination
            CHECK (num_nonnulls(intake_event_id, fridge_id, recipe_id) = 1),
        source_fridge_id INTEGER
            CONSTRAINT fk_portion_detail_source_fridge_id_fridge
            REFERENCES fridge(id) ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED, -- The container an event portion was taken from (measurement 4.8.4). An eaten portion is clinical history, so a referenced container cannot be deleted (code §11.2.6). Deferred on purpose (code §11.8): RESTRICT, or a non-deferred NO ACTION, is checked inside each cascade, so deleting a user failed when it reached the container before the event portion that references it
        CONSTRAINT ck_portion_detail_source_fridge_only_for_event
            CHECK (source_fridge_id IS NULL OR intake_event_id IS NOT NULL),
        recipe_group VARCHAR(255), -- The name of the base recipe this meal portion came with, copied when it was added: a copy, not a reference, since a recipe is not history (measurement 4.7, code §11.2.4). Part of the uniqueness key. NULL = not from a base recipe
        CONSTRAINT ck_portion_detail_recipe_group_only_for_event
            CHECK (recipe_group IS NULL OR intake_event_id IS NOT NULL),
        recipe_group_serving_g REAL, -- Grams of one serving of that base recipe, copied with its name when it was added, so the cart can take servings (measurement 4.7). NULL = the recipe had no servings, it was added before 2026-12-13, or it is not from a base recipe
        CONSTRAINT ck_portion_detail_recipe_group_serving_g_range
            CHECK (recipe_group_serving_g IS NULL OR (recipe_group_serving_g > 0 AND recipe_group_serving_g <= 100000)),
        CONSTRAINT ck_portion_detail_recipe_group_serving_g_needs_group
            CHECK (recipe_group_serving_g IS NULL OR recipe_group IS NOT NULL),

        plate_id INTEGER
            CONSTRAINT fk_portion_detail_plate_id_intake_plate
            REFERENCES intake_plate(id) ON DELETE RESTRICT, -- Which plate (serving) of the event this portion belongs to; deleting a plate with portions is blocked on purpose (measurement_conventions.md 4.6.5)
        CONSTRAINT ck_portion_detail_plate_only_for_event
            CHECK ((intake_event_id IS NULL) = (plate_id IS NULL)), -- An event portion must have a plate; a fridge/recipe portion must not
        recipe_plate_id INTEGER, -- Which plate of the recipe; the composite FK guarantees it is of that same recipe (4.7)
        CONSTRAINT ck_portion_detail_recipe_plate_only_for_recipe
            CHECK ((recipe_id IS NULL) = (recipe_plate_id IS NULL)),
        CONSTRAINT fk_portion_detail_recipe_plate_id_recipe_plate
            FOREIGN KEY (recipe_id, recipe_plate_id) REFERENCES recipe_plate (recipe_id, id) ON DELETE RESTRICT,
        -- Uniqueness of a food inside a plate (measurement_conventions.md 4.6.4) is a PARTIAL unique
        -- index and therefore lives in _ensure_portion_detail_schema (database/bootstrap/), not here: a partial
        -- index cannot be declared inline in CREATE TABLE.


        amount REAL NOT NULL
            CONSTRAINT ck_portion_detail_amount_range
            CHECK (amount > 0 AND amount <= 100000), -- The only amount column of the table (decision 2026-09-18): the quantity of this food in its destination, in grams. While the event is 'planned' it is the served amount; at confirm it is overwritten once with what was actually eaten (measurement_conventions.md 4.4). The cooked amount is NOT stored: it only exists as a form field when plating. 100000 g is the same sanity ceiling as intake_event.ingested_amount (6.9.2); the lower bound is > 0 (decision 2026-09-22): an unconsumed ingredient is deleted, not set to zero. NaN/Infinity are rejected by this same CHECK.
        cooking VARCHAR(50)
            CONSTRAINT ck_portion_detail_cooking
            CHECK (cooking IS NULL OR cooking IN ({_PORTION_PREPARATION_LISTS['cooking']})), -- Cooking method, used to evaluate its effect on blood sugar levels. No default: NULL means not given
        conservation VARCHAR(50)
            CONSTRAINT ck_portion_detail_conservation
            CHECK (conservation IS NULL OR conservation IN ({_PORTION_PREPARATION_LISTS['conservation']})), -- Storage method
        final_state VARCHAR(50)
            CONSTRAINT ck_portion_detail_final_state
            CHECK (final_state IS NULL OR final_state IN ({_PORTION_PREPARATION_LISTS['final_state']})), -- Final state, in case the state changed from the initial one
        ripeness VARCHAR(50)
            CONSTRAINT ck_portion_detail_ripeness
            CHECK (ripeness IS NULL OR ripeness IN ({_PORTION_PREPARATION_LISTS['ripeness']})), -- Ripeness of a fruit, seen by eye; meal portions of a `fruits` food only (study_conventions.md 6.3). NULL = not given
        amount_method VARCHAR(50)
            CONSTRAINT ck_portion_detail_amount_method
            CHECK (amount_method IS NULL OR amount_method IN ({sql_in_list(AmountMethod)})), -- U2: how the amount was obtained (study_conventions.md 6.3). NULL = not given
        split_method VARCHAR(50)
            CONSTRAINT ck_portion_detail_split_method
            CHECK (split_method IS NULL OR split_method IN ({sql_in_list(FractionMethod)})), -- How the fraction that split this amount between a plate and the fridge was obtained; the least precise of its splits. NULL = never split (study_conventions.md 6.3)
        macros_quality BOOLEAN, -- UNUSED since 2026-10-09: the origin of the macros is the food's (catalog/manual_intake.macros_source, read live, measurement §6.11). Kept with its values until versioning (portion_detail H1)
        
        is_cooked_weight BOOLEAN DEFAULT FALSE, -- If the food was weighed already cooked, catalog.cooking_factor back-calculates the raw weight ONLY inside the macro calculation; `amount` always keeps what the user weighed and is never overwritten (measurement_conventions.md 5.2, decision 2026-09-18). Only for catalog origins.
        offset_minutes INTEGER
            CONSTRAINT ck_portion_detail_offset_minutes
            CHECK (offset_minutes IS NULL OR (offset_minutes >= -300 AND offset_minutes <= 300)), -- Minutes between the event's meal_time and the moment this food is eaten. Literal value, never recalculated (measurement_conventions.md 4.5); inherited from its plate on insert (4.6.2). Derived from eaten_at when the portion has one (4.5.1).
        eaten_at TIMESTAMPTZ, -- Exact time this food was eaten, when the offset was written as a time; NULL = written in minutes. offset_minutes = eaten_at - meal_time, NULL out of range (measurement_conventions.md 4.5.1)

        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

        CONSTRAINT ck_portion_detail_offset_only_for_event
            CHECK (offset_minutes IS NULL OR intake_event_id IS NOT NULL),
        CONSTRAINT ck_portion_detail_eaten_at_only_for_event
            CHECK (eaten_at IS NULL OR intake_event_id IS NOT NULL),
        CONSTRAINT ck_portion_detail_ripeness_event
            CHECK (ripeness IS NULL OR intake_event_id IS NOT NULL)
    );
    """


# --- Study logs (code_conventions.md §11.2.15, study_conventions.md §6.3) ---------
# Eight private tables of one user, non-archivable: edited or deleted for good,
# and nothing points at them. Every instant is TIMESTAMPTZ with the zone it was
# typed in (`timezone_at_event`, measurement §9).

def _note_check(table: str, column: str = "note", max_length: int = NOTE_MAX_LENGTH) -> tuple[str, str]:
    return (
        f"ck_{table}_{column}",
        f"{column} IS NULL OR ({column} <> '' AND {column} = btrim({column}) AND char_length({column}) <= {max_length})",
    )


def study_log_check_constraints() -> dict[str, dict[str, str]]:
    """table -> {CHECK name -> expression} of the study logs. The same lists feed
    the CREATE TABLE and _ensure_study_log_schema (database/bootstrap/)."""
    return {
        "study_period": dict(
            [
                # Built-in or the user's own words (2026-12-03): not blank.
                ("ck_study_period_kind_text", "btrim(kind) <> ''"),
                ("ck_study_period_ended_after_started", "ended_on IS NULL OR ended_on >= started_on"),
                ("ck_study_period_illness_type", f"illness_type IS NULL OR illness_type IN ({sql_in_list(IllnessType)})"),
                ("ck_study_period_fever", f"fever IS NULL OR fever IN ({sql_in_list(FeverStatus)})"),
                (
                    "ck_study_period_illness_fields",
                    f"kind = '{PeriodKind.ILLNESS.value}' OR (illness_type IS NULL AND fever IS NULL)",
                ),
                _note_check("study_period"),
            ]
        ),
        "context_event": dict(
            [
                ("ck_context_event_kind_text", "btrim(kind) <> ''"),
                ("ck_context_event_ended_after_started", "ended_at > started_at"),
                (
                    "ck_context_event_duration",
                    f"ended_at - started_at <= INTERVAL '{CONTEXT_EVENT_MAX_HOURS} hours'",
                ),
                ("ck_context_event_stress", "stress IS NULL OR (stress >= 0 AND stress <= 4)"),
                _note_check("context_event"),
            ]
        ),
        "daily_log": dict(
            [
                ("ck_daily_log_sleep_quality", "sleep_quality IS NULL OR (sleep_quality >= 0 AND sleep_quality <= 4)"),
                ("ck_daily_log_stress", "stress IS NULL OR (stress >= 0 AND stress <= 4)"),
                ("ck_daily_log_illness_trend", f"illness_trend IS NULL OR illness_trend IN ({sql_in_list(IllnessTrend)})"),
                ("ck_daily_log_logged", f"logged IS NULL OR logged IN ({sql_in_list(LoggedShare)})"),
                (
                    "ck_daily_log_not_logged_reason",
                    f"not_logged_reason IS NULL OR (not_logged_reason IN ({sql_in_list(NotLoggedReason)}) "
                    f"AND logged IS NOT NULL AND logged <> '{LoggedShare.ALL.value}')",
                ),
                (
                    "ck_daily_log_moments",
                    "moments IS NULL OR (cardinality(moments) > 0 AND array_position(moments, NULL) IS NULL)",
                ),
                _note_check("daily_log"),
            ]
        ),
        "body_weight": dict(
            [
                ("ck_body_weight_weight_kg", _range_check("weight_kg", WEIGHT_KG_RANGE) + " AND weight_kg IS NOT NULL"),
                _note_check("body_weight"),
            ]
        ),
        "medication_intake": dict(
            [
                (
                    "ck_medication_intake_name_normalized",
                    r"name <> '' AND name = regexp_replace(btrim(name), '\s+', ' ', 'g')",
                ),
                ("ck_medication_intake_route", f"route IN ({sql_in_list(MedicationRoute)})"),
                (
                    "ck_medication_intake_dose",
                    r"dose IS NULL OR (dose <> '' AND dose = regexp_replace(btrim(dose), '\s+', ' ', 'g'))",
                ),
                _note_check("medication_intake"),
            ]
        ),
        "sensor_change": dict(
            [
                ("ck_sensor_change_arm", f"arm IN ({sql_in_list(SensorArm)})"),
                _note_check("sensor_change"),
            ]
        ),
        "glucometer_reading": dict(
            [
                (
                    "ck_glucometer_reading_glucose_mg_dl",
                    f"glucose_mg_dl >= {int(GLUCOSE_MG_DL_RANGE.minimum)} AND glucose_mg_dl <= {int(GLUCOSE_MG_DL_RANGE.maximum)}",
                ),
                ("ck_glucometer_reading_reason", f"reason IS NULL OR reason IN ({sql_in_list(GlucometerReason)})"),
                _note_check("glucometer_reading"),
            ]
        ),
        "study_note": dict(
            [
                _note_check("study_note", "body", STUDY_NOTE_MAX_LENGTH),
                ("ck_study_note_body_required", "body IS NOT NULL"),
            ]
        ),
    }


# Columns of each study log after id and users_id (comments say what each means).
_STUDY_LOG_COLUMNS = {
    "study_period": """
        kind VARCHAR(30) NOT NULL, -- PeriodKind value or the user's own words
        started_on DATE NOT NULL, -- first day, local
        ended_on DATE, -- last day, local; NULL while it lasts
        illness_type VARCHAR(30), -- IllnessType; only in an illness, NULL = not given
        fever VARCHAR(20), -- FeverStatus; only in an illness, NULL = not given (not_measured is not no)
        note TEXT,""",
    "context_event": """
        kind VARCHAR(30) NOT NULL, -- ContextEventKind value or the user's own words
        started_at TIMESTAMPTZ NOT NULL,
        ended_at TIMESTAMPTZ NOT NULL,
        stress SMALLINT, -- perceived stress 0-4; NULL = not given
        note TEXT,""",
    "daily_log": """
        log_date DATE NOT NULL, -- the morning it was filled for (study 2.2 O, 2026-12-02)
        sleep_quality SMALLINT, -- 0-4, the night that ends on log_date; NULL = not answered
        stress SMALLINT, -- 0-4, the day before log_date; NULL = not answered
        woke_by_diabetes BOOLEAN NOT NULL DEFAULT FALSE, -- woke up in the night for the diabetes (2026-12-13)
        usual_day BOOLEAN, -- the day before was a usual one; NULL = not answered
        moments VARCHAR(30)[], -- hour contexts of the day before, without hours (ContextEventKind or own words)
        illness_trend VARCHAR(20), -- IllnessTrend, only with an open illness
        logged VARCHAR(20), -- LoggedShare of the day before
        not_logged_reason VARCHAR(20), -- NotLoggedReason, only when not everything got logged
        note TEXT,""",
    "body_weight": """
        measured_at TIMESTAMPTZ NOT NULL,
        weight_kg NUMERIC(5,2) NOT NULL, -- kg
        note TEXT,""",
    "medication_intake": """
        name VARCHAR(100) NOT NULL, -- normalized; suggestions come from the user's past names
        route VARCHAR(20) NOT NULL, -- MedicationRoute
        taken_at TIMESTAMPTZ NOT NULL,
        dose VARCHAR(100), -- free text, optional
        note TEXT,""",
    "sensor_change": """
        changed_at TIMESTAMPTZ NOT NULL, -- when the new sensor went on
        arm VARCHAR(10) NOT NULL, -- SensorArm
        note TEXT,
        sensor_brand_id INTEGER, -- its brand (fk_sensor_change_sensor_brand); NULL = none, 15 days""",
    "glucometer_reading": """
        measured_at TIMESTAMPTZ NOT NULL,
        glucose_mg_dl SMALLINT NOT NULL, -- capillary glucose, mg/dL (measurement 14)
        reason VARCHAR(20), -- GlucometerReason; NULL = not given
        note TEXT,""",
    "study_note": """
        noted_at TIMESTAMPTZ NOT NULL,
        body TEXT NOT NULL,""",
}


def sensor_brand_check_constraints() -> dict[str, str]:
    """CHECK name -> expression of `sensor_brand` (code §11.2.16). The same list
    feeds the CREATE TABLE and _ensure_sensor_brand_schema (database/bootstrap/)."""
    return {
        "ck_sensor_brand_name_normalized": r"name <> '' AND name = regexp_replace(btrim(name), '\s+', ' ', 'g')",
        "ck_sensor_brand_life_days": (
            f"life_days >= {int(SENSOR_LIFE_DAYS_RANGE.minimum)} AND life_days <= {int(SENSOR_LIFE_DAYS_RANGE.maximum)}"
        ),
    }


def sensor_brand_table() -> str:
    """A CGM sensor as the user uses it: its name and the days it lasts.
    Hybrid by use, like insulin_brand (code §11.2.16): archived if a sensor
    change uses it. Before the study logs: sensor_change references it."""
    check_lines = ",\n".join(
        f"        CONSTRAINT {name} CHECK ({expression})" for name, expression in sensor_brand_check_constraints().items()
    )
    return f"""
    CREATE TABLE IF NOT EXISTS sensor_brand (
        id SERIAL CONSTRAINT pk_sensor_brand PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_sensor_brand_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        name VARCHAR(100) NOT NULL, -- stored normalized; unique per user among active brands (uq_sensor_brand_users_id_name)
        life_days INTEGER NOT NULL, -- days a sensor lasts once on
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        deleted_at TIMESTAMPTZ, -- archived: a sensor change used it when it was deleted
        CONSTRAINT uq_sensor_brand_id_users_id UNIQUE (id, users_id), -- target of sensor_change's owner-checked FK
{check_lines}
    );
    """


def study_log_tables() -> list[str]:
    """CREATE TABLE of each study log, in a fixed order (after `users`)."""
    statements = []
    for table, columns in _STUDY_LOG_COLUMNS.items():
        check_lines = ",\n".join(
            f"        CONSTRAINT {name} CHECK ({expression})"
            for name, expression in study_log_check_constraints()[table].items()
        )
        statements.append(
            f"""
    CREATE TABLE IF NOT EXISTS {table} (
        id SERIAL CONSTRAINT pk_{table} PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_{table}_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,{columns}
        timezone_at_event TEXT NOT NULL, -- zone the times were typed in (measurement 9)
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
{check_lines}
    );
    """
        )
    return statements


def glucose_tables() -> list[str]:
    """Sensor readings and pen records imported from LibreView, and the
    injections resolved from the pen (code §11.2.17). After users and
    insulin_injections, which pen_injection references."""
    kinds = sql_in_list(CgmReadingKind)
    statuses = sql_in_list(PenDoseStatus)
    low, high = int(GLUCOSE_MG_DL_RANGE.minimum), int(GLUCOSE_MG_DL_RANGE.maximum)
    return [
        f"""
    CREATE TABLE IF NOT EXISTS cgm_reading (
        id BIGSERIAL CONSTRAINT pk_cgm_reading PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_cgm_reading_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        measured_at TIMESTAMPTZ NOT NULL, -- Device Timestamp read in timezone_at_event
        kind VARCHAR(10) NOT NULL, -- CgmReadingKind
        glucose_mg_dl SMALLINT NOT NULL, -- mg/dL (measurement 14.3)
        timezone_at_event TEXT NOT NULL, -- zone the user was in (measurement 14.6)
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_cgm_reading_users_id_kind_measured_at UNIQUE (users_id, kind, measured_at),
        CONSTRAINT ck_cgm_reading_kind CHECK (kind IN ({kinds})),
        CONSTRAINT ck_cgm_reading_glucose_mg_dl CHECK (glucose_mg_dl >= {low} AND glucose_mg_dl <= {high})
    );
    """,
        """
    CREATE TABLE IF NOT EXISTS pen_record (
        id BIGSERIAL CONSTRAINT pk_pen_record PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_pen_record_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        recorded_at TIMESTAMPTZ NOT NULL, -- to the minute, as the pen gives it
        seq SMALLINT NOT NULL, -- order within that minute in the file, from 0 (measurement 14.2)
        units NUMERIC(4,1) NOT NULL, -- U, purges included
        timezone_at_event TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_pen_record_users_id_recorded_at_seq UNIQUE (users_id, recorded_at, seq),
        CONSTRAINT ck_pen_record_units CHECK (units > 0),
        CONSTRAINT ck_pen_record_seq CHECK (seq >= 0)
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS pen_injection (
        id BIGSERIAL CONSTRAINT pk_pen_injection PRIMARY KEY,
        users_id INTEGER NOT NULL
            CONSTRAINT fk_pen_injection_users_id_users
            REFERENCES users(id) ON DELETE CASCADE,
        injected_at TIMESTAMPTZ NOT NULL, -- time of the dose record
        units NUMERIC(4,1) NOT NULL, -- U injected
        purge_units NUMERIC(4,1) NOT NULL DEFAULT 0, -- U purged before it, same injection
        status VARCHAR(20) NOT NULL, -- PenDoseStatus
        confirmed BOOLEAN, -- answer to "Real dose?"; only possible_check, NULL = not answered
        insulin_injection_id INTEGER
            CONSTRAINT fk_pen_injection_insulin_injection_id_insulin_injections
            REFERENCES insulin_injections(id) ON DELETE SET NULL, -- app injection it matched
        timezone_at_event TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT ck_pen_injection_units CHECK (units > 0),
        CONSTRAINT ck_pen_injection_purge_units CHECK (purge_units >= 0),
        CONSTRAINT ck_pen_injection_status CHECK (status IN ({statuses})),
        CONSTRAINT ck_pen_injection_confirmed CHECK (confirmed IS NULL OR status = '{PenDoseStatus.POSSIBLE_CHECK.value}')
    );
    """,
    ]


def meal_guess_tables() -> list[str]:
    """Answers about the probable meals of a day, what the user said of the day
    and the rules learned from them (code §11.2.19). After users and intake_event."""

    def owner(table: str) -> str:
        return f"""users_id INTEGER NOT NULL
            CONSTRAINT fk_{table}_users_id_users
            REFERENCES users(id) ON DELETE CASCADE"""

    missed = MealGuessAnswer.MISSED.value
    not_meal = MealGuessAnswer.NOT_MEAL.value
    rule = """gap_minutes SMALLINT NOT NULL,
        min_units NUMERIC(4,1) NOT NULL, -- U
        max_glucose_mg_dl SMALLINT NOT NULL,
        separation_minutes SMALLINT NOT NULL"""
    return [
        f"""
    CREATE TABLE IF NOT EXISTS meal_guess_answer (
        id BIGSERIAL CONSTRAINT pk_meal_guess_answer PRIMARY KEY,
        {owner("meal_guess_answer")},
        dose_at TIMESTAMPTZ, -- the dose asked about; not its id, pen_injection is rebuilt. Empty: a missed meal without one
        answer VARCHAR(10) NOT NULL, -- MealGuessAnswer
        intake_event_id INTEGER -- the meal it created
            CONSTRAINT fk_meal_guess_answer_intake_event_id_intake_event
            REFERENCES intake_event(id) ON DELETE SET NULL,
        units NUMERIC(4,1), -- U of the dose, as seen when asked
        glucose_mg_dl SMALLINT, -- the sensor at that moment
        -- The rule that asked (study 4.6).
        {rule},
        timezone_at_event TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        -- Checked at the end of each statement: a trip moves several at once (measurement 14.6).
        CONSTRAINT uq_meal_guess_answer_users_id_dose_at UNIQUE (users_id, dose_at) DEFERRABLE INITIALLY IMMEDIATE,
        CONSTRAINT ck_meal_guess_answer_answer CHECK (answer IN ({sql_in_list(MealGuessAnswer)})),
        CONSTRAINT ck_meal_guess_answer_dose_at CHECK (dose_at IS NOT NULL OR answer = '{missed}'),
        CONSTRAINT ck_meal_guess_answer_intake_event_id CHECK (intake_event_id IS NULL OR answer <> '{not_meal}')
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS meal_guess_day (
        {owner("meal_guess_day")},
        day DATE NOT NULL, -- local
        is_odd BOOLEAN NOT NULL DEFAULT FALSE, -- away, ill, a party: it teaches less
        is_skipped BOOLEAN NOT NULL DEFAULT FALSE, -- not asked about again, and it teaches nothing
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT pk_meal_guess_day PRIMARY KEY (users_id, day)
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS meal_rule_version (
        id BIGSERIAL CONSTRAINT pk_meal_rule_version PRIMARY KEY,
        {owner("meal_rule_version")},
        {rule},
        score_before NUMERIC(4,3) NOT NULL, -- F1 of the previous rule on the same days
        score_after NUMERIC(4,3) NOT NULL, -- F1 on days it did not learn from
        days_used SMALLINT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        reverted_at TIMESTAMPTZ, -- the user went back; it is not learned again
        CONSTRAINT ck_meal_rule_version_gap_minutes CHECK (gap_minutes > 0),
        CONSTRAINT ck_meal_rule_version_min_units CHECK (min_units > 0),
        CONSTRAINT ck_meal_rule_version_separation_minutes CHECK (separation_minutes > 0),
        CONSTRAINT ck_meal_rule_version_score_before CHECK (score_before >= 0 AND score_before <= 1),
        CONSTRAINT ck_meal_rule_version_score_after CHECK (score_after >= 0 AND score_after <= 1)
    );
    """,
    ]


def _between(column: str, limits) -> str:
    """`column` inside a NumericRange; NULL passes, as in any CHECK."""
    return f"{column} >= {limits.minimum:g} AND {column} <= {limits.maximum:g}"


def health_tables() -> list[str]:
    """Watch data imported from the cleaned Apple Health export (code §11.2.18).
    After users; workout_minute after workout."""

    def owner(table: str) -> str:
        return f"""users_id INTEGER NOT NULL
            CONSTRAINT fk_{table}_users_id_users
            REFERENCES users(id) ON DELETE CASCADE"""

    return [
        f"""
    CREATE TABLE IF NOT EXISTS health_import (
        id BIGSERIAL CONSTRAINT pk_health_import PRIMARY KEY,
        {owner("health_import")},
        exported_at TIMESTAMPTZ NOT NULL,
        covered_from TIMESTAMPTZ NOT NULL,
        covered_until TIMESTAMPTZ NOT NULL,
        rules_version VARCHAR({RULES_VERSION_MAX_LENGTH}) NOT NULL, -- of the cleaning script (measurement 14.5)
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT ck_health_import_covered_until CHECK (covered_until > covered_from)
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS timezone_change (
        id BIGSERIAL CONSTRAINT pk_timezone_change PRIMARY KEY,
        {owner("timezone_change")},
        changed_at TIMESTAMPTZ NOT NULL, -- from here the user was in timezone (measurement 14.6)
        timezone TEXT NOT NULL, -- IANA name
        earliest_at TIMESTAMPTZ, -- the true moment lies between these two; NULL in the first one
        latest_at TIMESTAMPTZ,
        is_confirmed BOOLEAN NOT NULL DEFAULT FALSE, -- the user gave the hour
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_timezone_change_users_id_changed_at UNIQUE (users_id, changed_at),
        CONSTRAINT ck_timezone_change_window CHECK (
            (earliest_at IS NULL) = (latest_at IS NULL)
            AND (earliest_at IS NULL OR (earliest_at <= changed_at AND changed_at <= latest_at))
        )
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS workout (
        id BIGSERIAL CONSTRAINT pk_workout PRIMARY KEY,
        {owner("workout")},
        origin VARCHAR(10) NOT NULL, -- WorkoutOrigin
        kind VARCHAR(20) NOT NULL, -- WorkoutKind
        name VARCHAR({WORKOUT_NAME_MAX_LENGTH}),
        started_at TIMESTAMPTZ NOT NULL,
        ended_at TIMESTAMPTZ NOT NULL,
        active_minutes NUMERIC(5,1) NOT NULL, -- without the pauses
        distance_m INTEGER,
        effort_user SMALLINT, -- 1-10, as the user felt it
        effort_watch SMALLINT, -- 1-10, estimated by the watch
        source VARCHAR(10), -- WorkoutSource, only when imported
        corrected_end_at TIMESTAMPTZ, -- the real end, by the user; ended_at stays as it came
        note TEXT,
        is_hidden BOOLEAN NOT NULL DEFAULT FALSE,
        timezone_at_event TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_workout_id_users_id UNIQUE (id, users_id),
        CONSTRAINT ck_workout_origin CHECK (origin IN ({sql_in_list(WorkoutOrigin)})),
        CONSTRAINT ck_workout_kind CHECK (kind IN ({sql_in_list(WorkoutKind)})),
        CONSTRAINT ck_workout_source CHECK (
            source IN ({sql_in_list(WorkoutSource)}) AND (source IS NOT NULL) = (origin = '{WorkoutOrigin.IMPORTED.value}')
        ),
        CONSTRAINT ck_workout_ended_at CHECK (ended_at > started_at),
        CONSTRAINT ck_workout_corrected_end_at CHECK (corrected_end_at > started_at),
        CONSTRAINT ck_workout_active_minutes CHECK (
            active_minutes > 0 AND active_minutes <= {WORKOUT_MINUTES_RANGE.maximum:g}
        ),
        CONSTRAINT ck_workout_distance_m CHECK ({_between("distance_m", WORKOUT_DISTANCE_M_RANGE)}),
        CONSTRAINT ck_workout_effort_user CHECK ({_between("effort_user", EFFORT_RANGE)}),
        CONSTRAINT ck_workout_effort_watch CHECK ({_between("effort_watch", EFFORT_RANGE)}),
        CONSTRAINT ck_workout_note CHECK (char_length(note) <= {NOTE_MAX_LENGTH})
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS workout_minute (
        workout_id BIGINT NOT NULL,
        users_id INTEGER NOT NULL,
        minute SMALLINT NOT NULL, -- from the minute it started
        bpm SMALLINT NOT NULL,
        CONSTRAINT pk_workout_minute PRIMARY KEY (workout_id, minute),
        CONSTRAINT fk_workout_minute_workout_id_users_id_workout
            FOREIGN KEY (workout_id, users_id) REFERENCES workout(id, users_id) ON DELETE CASCADE,
        CONSTRAINT ck_workout_minute_minute CHECK (minute >= 0),
        CONSTRAINT ck_workout_minute_bpm CHECK ({_between("bpm", BPM_RANGE)})
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS workout_stop (
        id BIGSERIAL CONSTRAINT pk_workout_stop PRIMARY KEY,
        workout_id BIGINT NOT NULL,
        users_id INTEGER NOT NULL,
        started_at TIMESTAMPTZ NOT NULL,
        ended_at TIMESTAMPTZ NOT NULL, -- the end of the workout when it was left running
        answer VARCHAR(10), -- StopAnswer; empty: not asked yet
        CONSTRAINT fk_workout_stop_workout_id_users_id_workout
            FOREIGN KEY (workout_id, users_id) REFERENCES workout(id, users_id) ON DELETE CASCADE,
        CONSTRAINT uq_workout_stop_workout_id_started_at UNIQUE (workout_id, started_at),
        CONSTRAINT ck_workout_stop_ended_at CHECK (ended_at > started_at),
        CONSTRAINT ck_workout_stop_answer CHECK (answer IN ({sql_in_list(StopAnswer)}))
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS sleep_session (
        id BIGSERIAL CONSTRAINT pk_sleep_session PRIMARY KEY,
        {owner("sleep_session")},
        kind VARCHAR(10) NOT NULL, -- SleepKind
        started_at TIMESTAMPTZ NOT NULL,
        ended_at TIMESTAMPTZ NOT NULL,
        asleep_minutes SMALLINT NOT NULL,
        wake_date DATE NOT NULL, -- local day the user got up
        timezone_at_event TEXT NOT NULL,
        CONSTRAINT uq_sleep_session_users_id_started_at UNIQUE (users_id, started_at),
        CONSTRAINT ck_sleep_session_kind CHECK (kind IN ({sql_in_list(SleepKind)})),
        CONSTRAINT ck_sleep_session_ended_at CHECK (ended_at > started_at),
        CONSTRAINT ck_sleep_session_asleep_minutes CHECK ({_between("asleep_minutes", ASLEEP_MINUTES_RANGE)})
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS body_interval (
        {owner("body_interval")},
        started_at TIMESTAMPTZ NOT NULL, -- each quarter of an hour
        bpm SMALLINT,
        mets NUMERIC(4,2), -- kcal/(kg h)
        steps SMALLINT,
        minutes_with_data SMALLINT NOT NULL, -- 0: the watch was off
        timezone_at_event TEXT NOT NULL,
        CONSTRAINT pk_body_interval PRIMARY KEY (users_id, started_at),
        CONSTRAINT ck_body_interval_bpm CHECK ({_between("bpm", BPM_RANGE)}),
        CONSTRAINT ck_body_interval_mets CHECK ({_between("mets", METS_RANGE)}),
        CONSTRAINT ck_body_interval_steps CHECK ({_between("steps", STEPS_RANGE)}),
        CONSTRAINT ck_body_interval_minutes_with_data CHECK (
            minutes_with_data >= 0 AND minutes_with_data <= {INTERVAL_MINUTES}
        )
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS body_day (
        {owner("body_day")},
        day DATE NOT NULL,
        resting_bpm SMALLINT, -- of Apple: awake and still
        sleep_bpm SMALLINT, -- median of the minutes asleep
        night_sdnn_ms SMALLINT, -- variability, median of the readings asleep
        night_rmssd_ms SMALLINT, -- the same with RMSSD, the one shown
        vo2_max NUMERIC(4,1), -- mL/(kg min)
        CONSTRAINT pk_body_day PRIMARY KEY (users_id, day),
        CONSTRAINT ck_body_day_resting_bpm CHECK ({_between("resting_bpm", BPM_RANGE)}),
        CONSTRAINT ck_body_day_sleep_bpm CHECK ({_between("sleep_bpm", BPM_RANGE)}),
        CONSTRAINT ck_body_day_night_sdnn_ms CHECK ({_between("night_sdnn_ms", HRV_MS_RANGE)}),
        CONSTRAINT ck_body_day_night_rmssd_ms CHECK ({_between("night_rmssd_ms", HRV_MS_RANGE)}),
        CONSTRAINT ck_body_day_vo2_max CHECK ({_between("vo2_max", VO2_MAX_RANGE)})
    );
    """,
        f"""
    CREATE TABLE IF NOT EXISTS imported_weight (
        {owner("imported_weight")},
        measured_at TIMESTAMPTZ NOT NULL, -- in Apple Health
        weight_kg NUMERIC(5,2) NOT NULL, -- as Apple Health has it
        weight_id INTEGER -- its log; empty when not brought in, or deleted
            CONSTRAINT fk_imported_weight_weight_id_body_weight
            REFERENCES body_weight(id) ON DELETE SET NULL,
        CONSTRAINT pk_imported_weight PRIMARY KEY (users_id, measured_at),
        CONSTRAINT ck_imported_weight_weight_kg CHECK ({_between("weight_kg", WEIGHT_KG_RANGE)})
    );
    """,
    ]
