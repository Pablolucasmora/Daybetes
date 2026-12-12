"""Detail page of a food, a dish or a recipe, with the recipe's plates and ingredients and the ingredient picker (frontend_conventions.md §9.4, §9.7)."""

import json
from fasthtml.common import *
from fasthtml.svg import Circle, Svg
from fasthtml.svg import Path as SvgPath
from DayBetes_food.components.cart.cart_shared import CHECKBOX_CLS, MOVE_PLATE_SELECT_CLS, MovePlateIcon, check_icon
from DayBetes_food.components.cart.cart_components import ContainersField, PillRadio
from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.components.navigation import back_js
from DayBetes_food.components.logging_fields import MoreDetail
from DayBetes_food.components.preparation import PreparationToConfirm
from DayBetes_food.components.guide import GuideHelpButton
from DayBetes_food.components.food.food_actions import COPY_LABEL, COPY_QUESTION, EDIT_LABELS
from DayBetes_food.components.food.food_shared import (
    AMOUNT_METHOD_LABELS,
    INLINE_FIELD_CLS,
    NOT_GIVEN_LABEL,
    STORAGE_LABELS,
)
from DayBetes_food.components.modal import (
    close_modal_js,
    ConfirmActionModal,
    modal_confirm_button,
    open_modal_js,
)
from DayBetes_food.domain.food import INITIAL_AMOUNT_WITHOUT_SERVING_G
from DayBetes_food.domain.intake_plate import derive_plate_name
from DayBetes_food.domain.recipe_plate import RECIPE_PLATE_NAME_MAX_LENGTH
from DayBetes_food.domain.constants import (
    AmountInputUnit,
    ConservationMethod,
    CookingMethod,
    FoodEntryType,
    FoodPhysicalState,
    LoggingField,
    PortionOrigin,
    Ripeness,
    StorageLocation,
)
from DayBetes_food.domain.logging_fields import SHOW_ALL, LoggingPrefs
from DayBetes_food.domain.portion_detail import (
    CONSERVATION_CATEGORIES,
    RIPENESS_CATEGORY,
    conservation_applies,
    cooking_applies,
    has_no_macros,
    source_has_no_macros,
)
from DayBetes_food.components.food.food_widgets import (
    FILTER_ITEM_CLS,
    _food_back_button,
    _searchable_autocomplete_bootstrap_script,
    _searchable_compact_input,
)
from DayBetes_food.components.food.food_list import (
    AddButton,
    MealSelector,
    _entry_meta,
)


def _recipe_picker_plate_input(recipe_plate_id: int | None):
    return Input(type="hidden", id="recipe_ingredient_plate", name="recipe_plate_id", value=str(recipe_plate_id or ""))


def RecipeIngredientSearchInput(recipe_id: int):
    return Input(
        inputmode="text",
        placeholder="Search food to add",
        name="search",
        id="recipe_ingredient_search_input",
        data_skip_page_loading="true",
        cls="""
            web_input
            border border-line inset-shadow-none
            rounded-2xl
            md:w-xl lg:w-xl
            w-xs
            transition-all
            px-4 py-3 text-sm
        """,
        hx_get=f"/food/recipe/{recipe_id}/ingredients/list",
        hx_target="#recipe-ingredient-list",
        hx_trigger="keyup changed delay:300ms",
        hx_include="#recipe_ingredient_filter, #recipe_ingredient_plate",
        hx_swap="innerHTML",
    )


def RecipeMacrosGrid(recipe_id: int, summary: dict, **attrs):
    """Totals of the recipe as its label. A macro no ingredient knows is an em
    dash; one only some know is the sum of those, and a line says so
    (measurement §2, §6.9.4)."""
    unknown = summary.get("partial_macros") or []
    return DetailNutritionLabel(
        summary.get("per100") or {},
        summary.get("default_amount_g") or 100.0,
        label_id=f"food_detail_recipe_{recipe_id}_macros",
        note=P(f"Some ingredients have no data for: {', '.join(unknown)}.", cls="text-xs text-muted pt-2") if unknown else None,
        **attrs,
    )


def RecipeDetailsGrid(recipe_id: int, summary: dict, **attrs):
    return Div(
        _detail_info_rows(summary.get("info_rows") or []),
        id=f"food_detail_recipe_{recipe_id}_details",
        cls="w-full",
        **attrs,
    )


def RecipeSummaryOob(recipe_id: int, summary: dict) -> tuple:
    """The summary repainted by whatever changes the ingredients (frontend §6)."""
    return (
        RecipeMacrosGrid(recipe_id, summary, hx_swap_oob="true"),
        RecipeDetailsGrid(recipe_id, summary, hx_swap_oob="true"),
    )


def _float_or_zero(value) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _display_base_unit(entry_type: str, item: dict) -> str:
    """Display unit of a food: grams for now.

    Liquids/mashed/gel will show ml in the future (audit/deuda_pendiente.md);
    until then every food is shown in grams.
    """
    return "g"


def _detail_unit_options(base_amount: float | None, base_unit: str):
    """Unit selector options of the ingredient page.

    Factors come from the central enum (measurement §11); `data_factor` is
    presentation only: the form sends `amount_value` + `amount_unit` and the
    server converts them (decision 2026-09-22). `portion` uses the food's
    serving, which the server resolves again from the database. With no serving
    (`base_amount is None`) the `serving` option is not offered (H15)."""
    options = []
    if base_amount is not None:
        options.append(
            Option(
                f"serving ({base_amount:.0f}{base_unit})",
                value=AmountInputUnit.PORTION.value,
                selected=True,
                data_factor=f"{base_amount:.6f}",
                data_unit_label="serving",
                data_short_text="serving",
            )
        )
    options.extend(
        [
            Option(
                f"{base_unit} (1{base_unit})",
                value=AmountInputUnit.GRAMS.value,
                selected=base_amount is None,
                data_factor=f"{AmountInputUnit.GRAMS.grams_factor:.6f}",
                data_unit_label=base_unit,
                data_short_text=base_unit,
            ),
            Option(
                f"lb ({AmountInputUnit.LB.grams_factor:.2f}{base_unit})",
                value=AmountInputUnit.LB.value,
                data_factor=f"{AmountInputUnit.LB.grams_factor:.6f}",
                data_unit_label="lb",
                data_short_text="lb",
            ),
            Option(
                f"oz ({AmountInputUnit.OZ.grams_factor:.2f}{base_unit})",
                value=AmountInputUnit.OZ.value,
                data_factor=f"{AmountInputUnit.OZ.grams_factor:.6f}",
                data_unit_label="oz",
                data_short_text="oz",
            ),
        ]
    )
    return options


# The rows of the label of a food's page, in the order of a package (frontend
# §9.4): (key of per100, shown name, unit, kind). `lead` is the carbs, `sub`
# hangs from the row above. Caffeine and alcohol show only where per100 has them.
_DETAIL_LABEL_ROWS = (
    ("calories_100g", "Energy", "kcal", "plain"),
    ("carbs_100g", "Carbohydrate", "g", "lead"),
    ("sugars_100g", "of which sugars", "g", "sub"),
    ("fiber_100g", "Fibre", "g", "main"),
    ("proteins_100g", "Protein", "g", "main"),
    ("fats_100g", "Fat", "g", "main"),
    ("saturated_100g", "of which saturates", "g", "sub"),
    ("caffeine", "Caffeine", "mg", "extra"),
    ("alcohol", "Alcohol", "g", "extra"),
)


def _macro_text(value: float, unit: str) -> str:
    """As static/js/food_detail.js writes it: kcal without decimals, the rest with one."""
    decimals = 0 if unit == "kcal" else 1
    return f"{value:.{decimals}f}".replace(".", ",") + f" {unit}"


def _detail_label_row(key: str, name: str, unit: str, kind: str, per100_value, amount_g: float):
    if per100_value is None:
        # Unknown is not 0 (measurement §2): an em dash in both columns.
        per100_text, amount_text, data_per100 = "—", "—", ""
    else:
        per100_text = _macro_text(float(per100_value), unit)
        amount_text = _macro_text(amount_g * float(per100_value) / 100.0, unit)
        data_per100 = f"{float(per100_value):.6f}"
    name_cls = {
        "lead": "text-lg font-bold",
        "main": "font-bold",
        "plain": "",
        "extra": "",
        "sub": "pl-4 text-sm text-gray-700",
    }[kind]
    return Div(
        Span(name, cls=f"flex-1 min-w-0 {name_cls}"),
        Span(per100_text, cls="w-16 shrink-0 text-right text-sm text-muted tabular-nums"),
        Span(
            amount_text,
            data_detail_macro_key=key,
            data_per100=data_per100,
            data_unit=unit,
            cls=f"w-20 shrink-0 text-right font-bold tabular-nums {'text-lg' if kind == 'lead' else ''}",
        ),
        cls=f"flex items-center gap-2 border-b border-line last:border-b-0 {'min-h-9' if kind == 'sub' else 'min-h-11'}",
    )


def DetailNutritionLabel(per100: dict, amount_g: float, *, label_id: str, note=None, **attrs):
    """The Macros summary of a food, dish or recipe page as a package label
    (frontend §9.4): per 100 g and for the amount above, which
    static/js/food_detail.js keeps in step (`data-detail-macro-key`)."""
    rows = [spec for spec in _DETAIL_LABEL_ROWS if spec[0] in per100]
    body = []
    for index, (key, name, unit, kind) in enumerate(rows):
        if index == 1 or (kind == "extra" and rows[index - 1][3] != "extra"):
            body.append(Div(cls="h-0.5 rounded-full bg-ink"))
        body.append(_detail_label_row(key, name, unit, kind, per100.get(key), amount_g))
    amount_text = f"{amount_g:g}".replace(".", ",")
    return Div(
        Div(
            P("Nutrition", cls="text-lg font-bold flex-1"),
            Span("per 100 g", cls="w-16 shrink-0 text-right text-xs text-muted"),
            Span(f"in {amount_text} g", data_detail_amount_head="true", cls="w-20 shrink-0 text-right text-xs font-semibold text-gray-700"),
            cls="flex items-end gap-2",
        ),
        Div(cls="h-[5px] rounded-full bg-ink mt-2"),
        *body,
        Div(cls="h-0.5 rounded-full bg-ink"),
        note,
        id=label_id,
        cls="web_container relative w-full px-6 pt-5 pb-4 flex flex-col",
        **attrs,
    )


def _detail_info_rows(rows: list[tuple[str, str]]):
    """The Details of a food's page: one card, a line per fact, its name on
    the left and the value on the right, as the rows of the forms (frontend
    §9.4). A long value (a description) goes under its name."""
    lines = []
    for label, value in rows:
        clean = (value or "").strip()
        if not clean:
            continue
        long = len(clean) > 32
        lines.append(
            Div(
                Span(label, cls="text-sm text-gray-700 shrink-0"),
                Span(clean, cls="text-sm font-semibold text-ink " + ("whitespace-pre-line" if long else "text-right")),
                cls=(
                    "flex flex-col gap-0.5 py-2.5 border-b border-line-soft last:border-b-0"
                    if long
                    else "flex items-center justify-between gap-3 min-h-11 border-b border-line-soft last:border-b-0"
                ),
            )
        )
    return Div(
        P("Details", cls="text-lg font-bold"),
        Div(*lines, cls="flex flex-col") if lines else P("No extra info yet.", cls="text-sm text-muted py-2"),
        cls="web_container relative w-full px-4 pt-4 pb-2 flex flex-col gap-1",
    )


def _recipe_portion_name(portion) -> str:
    return portion.source.name or f"Ingredient #{portion.id}"


def _recipe_portion_meta(portion) -> str:
    carbs = portion.source.carbs_100g
    entry_label = "Food" if portion.origin is PortionOrigin.CATALOG else "Manual"
    return f"{entry_label} · {carbs if carbs is not None else '-'} CH"


def _recipe_portion_base_amount(portion) -> float | None:
    """The food's serving in grams, or None when it has no serving (H15)."""
    unit_g = portion.source.unit_g
    return float(unit_g) if unit_g is not None else None


def _recipe_portion_base_unit(portion) -> str:
    item = {"category": portion.source.category, "subtype": portion.source.subtype}
    return _display_base_unit(portion.origin.value, item)


def _recipe_block_id(recipe_id: int) -> str:
    return f"recipe_ingredients_{recipe_id}"


def _recipe_portion_preparation(portion) -> str:
    parts = [item.value for item in (portion.cooking, portion.final_state, portion.conservation) if item]
    return " · ".join(parts)


def RecipeIngredientReadOnlyRow(portion):
    """What someone who cannot edit the recipe sees: they copy it or add it
    (§11.2.4). The same card as an editable row, without its controls."""
    preparation = _recipe_portion_preparation(portion)
    return Div(
        Div(
            Div(_recipe_portion_name(portion), cls="text-[15px] font-bold leading-snug"),
            Span(preparation, cls="text-[12.5px] text-muted") if preparation else "",
            cls="flex flex-col min-w-0",
        ),
        Span(f"{_float_or_zero(portion.amount):.0f} g", cls="text-[15px] font-bold tabular-nums shrink-0 ml-3"),
        cls="bg-surface border border-line-soft rounded-2xl px-3 py-3 flex items-start justify-between",
    )


def _recipe_cooked_weight_field(recipe_id: int, portion):
    """Same criterion as the cart: only with a factor, or on a portion that inherited
    the mark, so it can be removed (measurement §5.2)."""
    if portion.origin is not PortionOrigin.CATALOG:
        return ""
    if portion.source.cooking_factor is None and not portion.is_cooked_weight:
        return ""
    return Label(
        Span(
            Input(
                type="checkbox",
                name="is_cooked_weight",
                value="true",
                checked=bool(portion.is_cooked_weight),
                cls=CHECKBOX_CLS,
                hx_post=f"/food/recipe/{recipe_id}/ingredient/{int(portion.id)}/cooked",
                hx_trigger="change",
                hx_target=f"#{_recipe_block_id(recipe_id)}",
                hx_swap="outerHTML",
                hx_push_url="false",
                data_skip_page_loading="true",
            ),
            check_icon(),
            cls="relative flex items-center h-5 w-5",
        ),
        Span("Weighed cooked", cls="text-[12.5px] text-muted"),
        cls="flex items-center gap-2 cursor-pointer",
    )


_OVERLAY_SELECT_CLS = "absolute inset-0 h-full w-full cursor-pointer appearance-none opacity-0"


def _row_pick(select, text: str, text_cls: str):
    """A choice of an ingredient row written as text with a chevron, as in the
    cart (frontend §9.5); static/js/inline_fields.js keeps the text in step."""
    return Span(
        Span(text, data_inline_select_text="true", data_keep_style="true", cls=text_cls),
        Svg(
            SvgPath(d="M3 4.5 6 7.5 9 4.5"),
            viewBox="0 0 12 12",
            fill="none",
            stroke="currentColor",
            stroke_width="1.8",
            stroke_linecap="round",
            stroke_linejoin="round",
            aria_hidden="true",
        ),
        select,
        cls="quiet_pick",
    )


def _recipe_move_field(recipe_id: int, portion, plates: list, plate_labels: dict):
    """Its plate, as the cart's icon beside delete (§7.5); only with two plates or more."""
    if len(plates) < 2:
        return None
    return MovePlateIcon(
        Select(
            *[
                Option(plate_labels[plate.id], value=str(plate.id), selected=plate.id == portion.recipe_plate_id)
                for plate in plates
            ],
            name="recipe_plate_id",
            aria_label=f"Move {_recipe_portion_name(portion)} to another plate",
            cls=MOVE_PLATE_SELECT_CLS,
            hx_post=f"/food/recipe/{recipe_id}/ingredient/{int(portion.id)}/plate",
            hx_trigger="change",
            hx_target=f"#{_recipe_block_id(recipe_id)}",
            hx_swap="outerHTML",
            hx_push_url="false",
            data_skip_page_loading="true",
        )
    )


def _recipe_delete_button(recipe_id: int, portion_id: int, name: str):
    return Button(
        Img(src="/images/content/delete.svg", alt="", cls="w-4 h-4"),
        type="button",
        aria_label=f"Delete {name}",
        title="Delete",
        cls="w-8 h-8 shrink-0 rounded-xl flex items-center justify-center bg-transparent hover:bg-red-50 cursor-pointer transition-colors",
        hx_post=f"/food/recipe/{recipe_id}/ingredient/{portion_id}/delete",
        hx_target=f"#{_recipe_block_id(recipe_id)}",
        hx_swap="outerHTML",
        hx_push_url="false",
        hx_disabled_elt="this",
        data_skip_page_loading="true",
        data_no_open="true",
    )


def RecipeIngredientRow(
    recipe_id: int, portion, plates: list = (), plate_labels: dict | None = None, to_confirm: dict | None = None
):
    """An ingredient of a recipe as a white card, like a row of the cart (frontend
    §9.5, §9.7): its name with its plate (with two or more) and delete, its
    preparation, the amount with its unit and grams, and `Preparation`, which
    unfolds cooking, final state and conservation right under it. `Weighed
    cooked` goes last when it applies.
    `to_confirm` holds the values offered for each missing preparation field:
    the row shows the preparation to confirm, whose tick saves them, as in the
    cart; unmarked and ticked, or dismissed, it does not come back."""
    portion_id = int(portion.id or 0)
    name = _recipe_portion_name(portion)
    base_amount = _recipe_portion_base_amount(portion)
    base_unit = _recipe_portion_base_unit(portion)
    grams_value = max(0.0, _float_or_zero(portion.amount))
    display_value = (grams_value / base_amount) if base_amount else grams_value
    display_id = f"recipe_portion_display_{portion_id}"
    select_id = f"recipe_portion_select_{portion_id}"
    grams_id = f"recipe_portion_grams_{portion_id}"
    msg_id = f"recipe_portion_msg_{portion_id}"
    advanced_id = f"recipe_portion_advanced_{portion_id}"
    advanced_msg_id = f"recipe_portion_advanced_msg_{portion_id}"
    advanced_inner_id = f"recipe_portion_advanced_inner_{portion_id}"
    advanced_content_id = f"recipe_portion_advanced_content_{portion_id}"
    persist_key = f"recipe_portion_unit_{portion_id}"
    preparation = _recipe_portion_preparation(portion)
    extras = [field for field in (_recipe_cooked_weight_field(recipe_id, portion),) if field]
    # A food without macros (water) keeps only its amount (frontend §9.15).
    plain = source_has_no_macros(portion.source)

    return Div(
        Div(
            Div(
                Div(name, cls="text-[15px] font-bold leading-snug"),
                None
                if plain
                else Span(
                    preparation or "Preparation not set",
                    cls=f"text-[12.5px] {'text-muted' if preparation else 'text-gray-400'}",
                ),
                cls="flex flex-col min-w-0 flex-1",
            ),
            _recipe_move_field(recipe_id, portion, plates, plate_labels or {}),
            _recipe_delete_button(recipe_id, portion_id, name),
            cls="flex items-start gap-0.5",
        ),
        Form(
            Div(
                Input(
                    type="text",
                    id=display_id,
                    name="amount_value",
                    inputmode="decimal",
                    value=f"{display_value:.2f}".replace(".", ","),
                    aria_label=f"Amount of {name}",
                    cls="quiet_number w-12 shrink-0 text-xl text-right",
                    onclick="this.select()",
                    onchange=f"dbRecalcGrams('{display_id}','{select_id}','{grams_id}', true)",
                    onblur=f"dbRecalcGrams('{display_id}','{select_id}','{grams_id}', true)",
                ),
                _row_pick(
                    Select(
                        *_detail_unit_options(base_amount, base_unit),
                        id=select_id,
                        name="amount_unit",
                        aria_label=f"Unit of {name}",
                        data_display_id=display_id,
                        data_grams_id=grams_id,
                        data_persist_key=persist_key,
                        data_inline_select="true",
                        cls=_OVERLAY_SELECT_CLS,
                        onchange=f"dbRecalcGrams('{display_id}','{select_id}','{grams_id}', true)",
                    ),
                    "serving" if base_amount is not None else base_unit,
                    "text-[15px] font-semibold shrink-0",
                ),
                Span(f"{grams_value:.0f} g", cls="text-[12.5px] text-muted whitespace-nowrap")
                if base_amount is not None
                else None,
                None
                if plain
                else Button(
                    "Preparation",
                    type="button",
                    aria_expanded="false",
                    aria_controls=advanced_id,
                    cls="ml-auto self-center shrink-0 text-[13px] font-semibold text-ink underline decoration-line underline-offset-4 bg-transparent border-0 py-1 pl-1 cursor-pointer",
                    onclick=(
                        f"const el=document.getElementById('{advanced_id}');"
                        f"const content=document.getElementById('{advanced_content_id}');"
                        "if(!el) return;"
                        "const isOpen = el.getAttribute('data-open') === '1';"
                        "this.setAttribute('aria-expanded', isOpen ? 'false' : 'true');"
                        "if(!isOpen){"
                        "el.setAttribute('data-open','1');"
                        "el.style.overflow='hidden';"
                        "var h = content ? content.scrollHeight : 240;"
                        "el.style.maxHeight = (h + 2) + 'px';"
                        "el.style.opacity = '1';"
                        "setTimeout(function(){ if(el.getAttribute('data-open')==='1'){ el.style.overflow='visible'; } }, 320);"
                        "} else {"
                        "el.setAttribute('data-open','0');"
                        "el.style.overflow='hidden';"
                        "el.style.maxHeight = '0px';"
                        "el.style.opacity = '0';"
                        "}"
                    ),
                ),
                # Presentation-only: no `name`, it only fires the form's
                # `change` trigger; the server converts `amount_value` +
                # `amount_unit` itself (code_conventions.md 7.13).
                Input(type="hidden", id=grams_id, value=f"{grams_value:.6f}"),
                # On a plate's rail the row is narrower: `Preparation` goes down a line.
                cls="flex flex-wrap items-baseline gap-x-1.5 gap-y-1 pr-1",
            ),
            Div(id=msg_id, cls="empty:hidden text-[10px] text-right text-gray-600 pr-1"),
            hx_post=f"/food/recipe/{recipe_id}/ingredient/{portion_id}/amount",
            hx_trigger=f"change from:#{grams_id}",
            hx_target=f"#{msg_id}",
            hx_swap="innerHTML",
            hx_push_url="false",
            data_skip_page_loading="true",
            cls="flex flex-col gap-0.5",
        ),
        # The preparation opens right under the amount, above the rest (§9.7).
        None
        if plain
        else Div(
            Form(
                Div(
                    # Not for a food with no preparation (study §2.1); an older value stays visible to clear it.
                    Div(
                        _searchable_compact_input(
                            name="cooking",
                            options=[s.value for s in CookingMethod],
                            value=(portion.cooking.value if portion.cooking else ""),
                            placeholder="Cooking",
                            allow_add=False,
                            autosave=True,
                        ),
                        cls="flex flex-col gap-1 min-w-0",
                    )
                    if portion.cooking is not None
                    or cooking_applies(portion.origin, portion.source.category, portion.source.subtype)
                    else None,
                    Div(
                        _searchable_compact_input(
                            name="final_state",
                            options=[s.value for s in FoodPhysicalState],
                            value=(portion.final_state.value if portion.final_state else ""),
                            placeholder="Final state",
                            allow_add=False,
                            autosave=True,
                        ),
                        cls="flex flex-col gap-1 min-w-0",
                    ),
                    # Starchy foods, fruit and dishes only (study §2.1); an older value stays visible to clear it.
                    Div(
                        _searchable_compact_input(
                            name="conservation",
                            options=[s.value for s in ConservationMethod],
                            value=(portion.conservation.value if portion.conservation else ""),
                            placeholder="Conservation",
                            allow_add=False,
                            autosave=True,
                        ),
                        cls="flex flex-col gap-1 min-w-0 col-span-2 xl:col-span-1",
                    )
                    if portion.conservation is not None or conservation_applies(portion.origin, portion.source.category)
                    else None,
                    id=advanced_inner_id,
                    cls="grid grid-cols-2 xl:grid-cols-3 gap-2 pt-1 pr-1.5",
                ),
                Div(id=advanced_msg_id, cls="text-[10px] text-right text-gray-600"),
                hx_post=f"/food/recipe/{recipe_id}/ingredient/{portion_id}/advanced",
                hx_trigger="submit",
                hx_target=f"#{advanced_msg_id}",
                hx_swap="innerHTML",
                hx_push_url="false",
                data_skip_page_loading="true",
                id=advanced_content_id,
                cls="flex flex-col gap-0 w-full max-w-full min-w-0",
            ),
            id=advanced_id,
            data_open="0",
            cls="w-full max-w-full relative transition-all duration-300 ease-out overflow-hidden -mt-2.5",
            style="max-height:0px;opacity:0;",
        ),
        None
        if plain
        else PreparationToConfirm(
            to_confirm,
            name,
            hx_post=f"/food/recipe/{recipe_id}/ingredient/{portion_id}/preparation/confirm",
            hx_target=f"#{_recipe_block_id(recipe_id)}",
            # Unmarked and ticked, or dismissed: not offered again in this recipe.
            dismiss_key=f"prep_dismissed_recipe_{portion_id}",
        )
        if to_confirm
        else None,
        Div(*extras, cls="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 pt-2 border-t border-line-soft pr-1")
        if extras
        else None,
        cls="bg-surface border border-line-soft rounded-2xl pl-3 pr-1.5 pt-3 pb-2 flex flex-col gap-2.5",
    )


_RECIPE_ICON_BUTTON_CLS = (
    "w-8 h-8 shrink-0 rounded-xl flex items-center justify-center bg-transparent "
    "text-muted hover:bg-control cursor-pointer transition-colors disabled:opacity-30 disabled:cursor-default"
)


def _recipe_block_attrs(recipe_id: int) -> dict:
    """What every action of the ingredients block shares: it repaints the block (§9.7)."""
    return dict(
        hx_target=f"#{_recipe_block_id(recipe_id)}",
        hx_swap="outerHTML",
        hx_push_url="false",
        hx_disabled_elt="this",
        data_skip_page_loading="true",
    )


def _recipe_add_ingredient_button(recipe_id: int, recipe_plate_id: int | None = None):
    """`+ Add ingredient`, as text in ink: the dashed button is the plate's (§9.7)."""
    query = f"?recipe_plate_id={recipe_plate_id}" if recipe_plate_id else ""
    return Button(
        "+ Add ingredient",
        type="button",
        cls="self-start bg-transparent border-0 px-0 py-1 text-sm font-semibold text-ink cursor-pointer",
        hx_get=f"/food/recipe/{recipe_id}/ingredients/form{query}",
        hx_target="#main_content",
        hx_swap="innerHTML",
        hx_push_url="true",
        **{"hx-on:click": "window.scrollTo({ top: 0, behavior: 'auto' });"},
    )


def _arrow_icon(up: bool):
    return Svg(
        SvgPath(d="M4 10 8 6 12 10" if up else "M4 6 8 10 12 6"),
        viewBox="0 0 16 16",
        fill="none",
        stroke="currentColor",
        stroke_width="1.8",
        stroke_linecap="round",
        stroke_linejoin="round",
        aria_hidden="true",
        cls="w-4 h-4",
    )


def _recipe_plate_action(icon, aria: str, path: str, recipe_id: int, *, danger: bool = False, disabled: bool = False):
    return Button(
        icon,
        type="button",
        aria_label=aria,
        title=aria,
        disabled=disabled,
        cls=_RECIPE_ICON_BUTTON_CLS + (" hover:bg-red-50" if danger else ""),
        hx_post=path,
        **_recipe_block_attrs(recipe_id),
    )


def _recipe_plate_header(recipe_id: int, plate, label: str, *, first: bool, last: bool):
    """Like a plate of the cart (§7.3): the name, edited where it is, and beside
    it up, down and delete. Up is off on the first plate and down on the last."""
    return Div(
        Input(
            type="text",
            name="name",
            value=plate.name or "",
            placeholder=label,
            maxlength=str(RECIPE_PLATE_NAME_MAX_LENGTH),
            aria_label="Plate name",
            cls="min-w-0 flex-1 font-bold text-base text-ink truncate bg-transparent border-0 rounded-none "
            "px-0 py-0 shadow-none focus:outline-none placeholder:text-ink",
            style="background:transparent;border-color:transparent;box-shadow:none;",
            hx_post=f"/food/recipe/plate/{plate.id}/name",
            hx_trigger="change",
            onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
            onclick="this.select();",
            **{k: v for k, v in _recipe_block_attrs(recipe_id).items() if k != "hx_disabled_elt"},
        ),
        _recipe_plate_action(_arrow_icon(True), "Move plate up", f"/food/recipe/plate/{plate.id}/up", recipe_id, disabled=first),
        _recipe_plate_action(_arrow_icon(False), "Move plate down", f"/food/recipe/plate/{plate.id}/down", recipe_id, disabled=last),
        _recipe_plate_action(
            Img(src="/images/content/delete.svg", alt="", cls="w-4 h-4"),
            "Delete plate",
            f"/food/recipe/plate/{plate.id}/delete",
            recipe_id,
            danger=True,
        ),
        cls="flex items-center gap-0.5 min-h-[30px]",
    )


def _recipe_plate_block(number: int, header, rows, add_button):
    """A plate of the recipe as one of the cart (§9.5): its number in an ink
    circle and a rail that runs down its rows."""
    return Div(
        Div(
            Span(
                str(number),
                cls="w-[30px] h-[30px] rounded-full bg-ink text-white flex items-center justify-center font-extrabold text-sm",
            ),
            Div(cls="w-0.5 flex-1 bg-line rounded-full mt-1.5"),
            cls="flex flex-col items-center",
            aria_hidden="true",
        ),
        Div(header, *rows, add_button, cls="min-w-0 flex flex-col gap-2 pb-3"),
        cls="grid grid-cols-[30px_minmax(0,1fr)] gap-x-2.5",
    )


def RecipeIngredientsBlock(
    recipe_id: int, portions: list, plates: list = (), can_edit: bool = False, preparation: dict | None = None
):
    """The ingredients in a card like the cart's (§9.7). With one plate the
    concept does not show; with two or more each is numbered on its rail.
    `+ Add plate` is dashed, just under the last plate. Repainted whole by
    every action that changes the plates or their ingredients. `preparation`
    is the preparation to confirm of each ingredient, by its id."""
    by_plate = {plate.id: [p for p in portions if p.recipe_plate_id == plate.id] for plate in plates}
    labels = {
        plate.id: plate.name or derive_plate_name([_recipe_portion_name(p) for p in by_plate[plate.id]])
        for plate in plates
    }

    def row(portion):
        if not can_edit:
            return RecipeIngredientReadOnlyRow(portion)
        return RecipeIngredientRow(recipe_id, portion, plates, labels, (preparation or {}).get(int(portion.id)))

    several = len(plates) > 1
    shown = [plate for plate in plates if can_edit or by_plate[plate.id]] if several else []
    if several:
        body = [
            _recipe_plate_block(
                number,
                _recipe_plate_header(recipe_id, plate, labels[plate.id], first=number == 1, last=number == len(shown))
                if can_edit
                else P(labels[plate.id], cls="font-bold text-base text-ink min-h-[30px] flex items-center"),
                [row(portion) for portion in by_plate[plate.id]]
                or [P("No ingredients in this plate.", cls="text-sm text-muted")],
                _recipe_add_ingredient_button(recipe_id, plate.id) if can_edit else None,
            )
            for number, plate in enumerate(shown, start=1)
        ]
    else:
        body = [row(portion) for portion in portions] or [P("No ingredients yet.", cls="text-sm text-muted")]
        if can_edit:
            body.append(_recipe_add_ingredient_button(recipe_id))
    add_plate = (
        Button(
            "+ Add plate",
            type="button",
            aria_label="Add plate to this recipe",
            cls="px-2 py-2.5 rounded-2xl border-[1.5px] border-dashed border-line bg-transparent text-sm "
            "font-semibold text-gray-700 cursor-pointer hover:bg-control "
            + ("w-[calc(100%-2.5rem)] ml-10" if several else "w-full"),
            hx_post=f"/food/recipe/{recipe_id}/plate",
            **_recipe_block_attrs(recipe_id),
        )
        if can_edit and plates
        else None
    )
    return Div(
        Div(
            H2("Ingredients", cls="text-lg font-bold text-ink"),
            GuideHelpButton("recipe_preparation", "preparation"),
            cls="flex items-center gap-1.5",
        ),
        Div(*body, add_plate, cls="flex flex-col gap-2"),
        id=_recipe_block_id(recipe_id),
        cls="web_container w-full rounded-3xl px-[18px] pt-5 pb-[18px] flex flex-col gap-4",
    )


def RecipeNotesSection(notes: str | None):
    if not notes:
        return ""
    return Div(
        H2("Notes", cls="font-semibold text-gray-900"),
        P(notes, cls="web_container p-3 rounded-xl text-sm text-gray-900 whitespace-pre-line break-words"),
        cls="flex flex-col gap-2 w-full",
    )


def _amount_method_field(root_id: str, value: str | None, *, boxed: bool = True):
    """`Amount from` of the food page, set before adding the food (U2, study
    §6.3). It starts on the food's `default_amount_method` and is what the new
    portion is born with (measurement_conventions.md §6.11). The empty option
    is "not given" (§6). The `Log food` button includes it by its id."""
    field_id = f"{root_id}_amount_method"
    return Div(
        Div(
            Div(
                Label("Amount from", cls="text-sm font-medium text-gray-800", **{"for": field_id}),
                GuideHelpButton("amount_method", "Amount from"),
                cls="flex items-center gap-1.5",
            ),
            P("How you get the amount this time.", cls="text-xs text-gray-500"),
            cls="flex flex-col min-w-0 flex-1",
        ),
        Select(
            Option(NOT_GIVEN_LABEL, value="", selected=not value),
            *[
                Option(label, value=method.value, selected=method.value == value)
                for method, label in AMOUNT_METHOD_LABELS.items()
            ],
            id=field_id,
            name="amount_method",
            cls=f"{INLINE_FIELD_CLS} max-w-[55%]",
        ),
        cls=("web_container w-full px-4 py-3 " if boxed else "w-full ") + "flex items-center gap-3",
    )


_MENU_ITEM_CLS = "w-full text-left rounded-xl px-3 py-2.5 text-sm font-medium text-ink hover:bg-control"


def _detail_menu(*items, label: str):
    """The few-times actions of a food's page in a ⋯ menu (frontend §9.4): a
    solid panel under the button, closed by a tap outside or on an option."""
    items = [item for item in items if item]
    if not items:
        return ""
    return Details(
        Summary(
            Svg(
                *[Circle(cx=str(cx), cy="10", r="1.8") for cx in (4, 10, 16)],
                viewBox="0 0 20 20",
                fill="currentColor",
                cls="w-5 h-5",
                aria_hidden="true",
            ),
            aria_label=label,
            title=label,
            cls="list-none [&::-webkit-details-marker]:hidden w-9 h-9 rounded-xl border border-line bg-surface text-gray-700 flex items-center justify-center cursor-pointer",
        ),
        Div(
            *items,
            cls="absolute right-0 top-11 z-30 w-52 rounded-2xl border border-line bg-surface p-1 flex flex-col shadow-[0_12px_28px_color-mix(in_srgb,var(--color-ink)_14%,transparent)]",
        ),
        data_detail_menu="true",
        cls="relative",
    )


def _no_macros_line(per100: dict):
    """The label of a food without macros: no table of zeros, only its caffeine
    and alcohol when it has them (frontend §9.15)."""
    parts = []
    caffeine = per100.get("caffeine")
    alcohol = per100.get("alcohol")
    if caffeine:
        parts.append(f"{float(caffeine):g} mg caffeine")
    if alcohol:
        parts.append(f"{float(alcohol):g} g alcohol")
    text = "No carbs, fat or protein" + (f" · {' · '.join(parts)} per 100 g" if parts else "")
    return P(text, cls="w-full text-sm text-muted px-1")


def FoodDetailPage(
    user_id: int,
    entry_type: str,
    entry: dict,
    summary: dict,
    recipe_portions: list | None = None,
    recipe_plates: list | None = None,
    tags_block="",
    events: list | None = None,
    plate_options: list | None = None,
    selected_plate_id: int | None = None,
    can_edit: bool = True,
    can_delete: bool = False,
    is_archived: bool = False,
    can_archive: bool | None = None,
    can_publish: bool = False,
    is_published: bool = False,
    is_library: bool = False,
    has_serving: bool = True,
    cooking_factor: float | None = None,
    preparation: dict | None = None,
    recipe_preparation: dict | None = None,
    prefs: LoggingPrefs = SHOW_ALL,
):
    """`prefs`: the user's field list (frontend §9.27). A field of the Log area
    left out of it goes, empty and without its starting value, to `More
    detail` inside the Log form, so it is still posted."""
    can_archive = can_edit if can_archive is None else can_archive
    # catalog and manual_intake are archived (§11.2.2, §11.2.3) under can_archive;
    # recipe keeps can_delete.
    archivable = entry_type in ("catalog", "manual_intake")
    can_remove = can_archive if archivable else can_delete
    base_unit = _display_base_unit(entry_type, entry)
    default_serving = summary.get("default_amount_g")
    # R3: the food page uses 100 g as the initial amount when the food has no
    # serving. It is not a serving: the `serving` option is not offered.
    if entry_type == "recipe":
        # A recipe's serving is its total over its servings; without servings it
        # starts whole (measurement §4.7, frontend §9.7).
        recipe_total = _float_or_zero(default_serving)
        recipe_servings = entry.get("servings")
        serving_amount = recipe_total / recipe_servings if recipe_servings and recipe_total > 0 else None
        default_amount = serving_amount or recipe_total or 100.0
    elif archivable and default_serving is None:
        serving_amount = None
        default_amount = INITIAL_AMOUNT_WITHOUT_SERVING_G
    else:
        serving_amount = max(1.0, _float_or_zero(default_serving) or 100.0)
        default_amount = serving_amount
    amount_display = f"{default_amount:.2f}".replace(".", ",")
    side_unit_label = "serving" if serving_amount is not None else base_unit
    per100 = summary.get("per100") or {}
    info_rows = summary.get("info_rows") or []
    # A food without macros (water) shows only its amount (frontend §9.15).
    plain_food = entry_type != "recipe" and has_no_macros(
        per100.get("carbs_100g"), per100.get("fats_100g"), per100.get("proteins_100g")
    )
    subtitle = summary.get("subtitle") or ""
    if entry_type == "recipe" and entry.get("is_base"):
        # A base recipe says so under its name (frontend §9.7).
        subtitle = " · ".join(part for part in ("Base recipe", subtitle) if part)
    state_text = None
    if archivable:
        if is_library:
            state_text = "General library"
        elif is_published:
            state_text = "Published"
        else:
            state_text = "Personal"
    if is_archived:
        state_text = (
            "Archived: removed from the catalog. You can keep using it."
            if entry_type == "catalog"
            else "Archived: removed from searches. You can keep using it."
        )
    edit_label = EDIT_LABELS[FoodEntryType(entry_type)] if can_edit else COPY_LABEL
    edit_href = {
        "catalog": f"/food/edit/catalog/{entry['id']}/form",
        "manual_intake": f"/food/edit/manual_intake/{entry['id']}/form",
        "recipe": f"/food/edit/recipe/{entry['id']}/form",
    }.get(entry_type, "/food")
    copy_confirm_id = f"copy_confirm_{entry_type}_{entry['id']}"
    delete_confirm_id = f"delete_confirm_{entry_type}_{entry['id']}"
    delete_title = {
        "catalog": "Archive food",
        "manual_intake": "Archive dish",
        "recipe": "Delete recipe",
    }.get(entry_type, "Delete item")
    delete_question = {
        "catalog": "This food will be removed from the catalog and from everyone's searches. Anyone who already has it in favorites or in a recipe can keep using it. This cannot be undone. Continue?",
        "manual_intake": "This dish will be removed from your lists and from everyone's searches. Anyone who already has it in favorites or in a recipe can keep using it. This cannot be undone. Continue?",
        "recipe": "This recipe will be deleted, also from the favorites of anyone who has it. The meals you already logged do not change. Continue?",
    }.get(entry_type, "Are you sure you want to delete this item?")

    root_id = f"food_detail_{entry_type}_{entry['id']}"
    display_id = f"{root_id}_display"
    grams_id = f"{root_id}_grams"
    select_id = f"{root_id}_select"
    side_unit_id = f"{root_id}_side_unit"
    plate_value_id = f"{root_id}_plate_value"
    plate_unit_id = f"{root_id}_plate_unit"
    plate_unit_btn_id = f"{root_id}_plate_unit_btn"
    plate_grams_id = f"{root_id}_plate_grams"
    plate_equivalent_id = f"{root_id}_plate_equivalent"
    leftovers_id = f"{root_id}_leftovers"
    msg_id = f"{root_id}_msg"
    advanced_id = f"{root_id}_advanced"
    advanced_inner_id = f"{root_id}_advanced_inner"
    form_id = f"{root_id}_form"
    persist_key = f"food_detail_amount_{entry_type}_{entry['id']}"

    recipe_mode = entry_type == "recipe"
    show_preparation = prefs.shows(LoggingField.PREPARATION)
    show_ripeness = prefs.shows(LoggingField.RIPENESS)
    show_cooked_weight = prefs.shows(LoggingField.COOKED_WEIGHT)
    show_amount_method = prefs.shows(LoggingField.AMOUNT_METHOD)
    cooked_weight = (
        Div(
            Label(
                "Cooked weight",
                cls="text-xs text-gray-600",
                **{"for": f"is_cooked_weight_{root_id}"},
            ),
            GuideHelpButton("cooked_weight", "Cooked weight"),
            Input(
                type="checkbox",
                name="is_cooked_weight",
                id=f"is_cooked_weight_{root_id}",
                value="true",
                cls=CHECKBOX_CLS,
                onchange=f"dbFoodDetailPlateRefresh('{root_id}')",
            ),
            cls="flex items-center gap-2",
        )
        if entry_type == "catalog" and cooking_factor is not None
        else None
    )
    # A food with no preparation takes no cooking or conservation (study §2.1).
    takes_preparation = entry_type != "catalog" or cooking_applies(
        PortionOrigin.CATALOG, entry.get("category"), entry.get("subtype")
    )
    preparation_inputs = [
        Div(
            _searchable_compact_input(
                name="cooking",
                options=[state.value for state in CookingMethod],
                value="",
                placeholder="Cooking",
                allow_add=False,
            ),
            cls="flex flex-col gap-1",
        )
        if takes_preparation
        else None,
        Div(
            # Starts at the food's initial state (measurement §6.11), only while
            # the user asks for the preparation (frontend §9.27).
            _searchable_compact_input(
                name="final_state",
                options=[state.value for state in FoodPhysicalState],
                value=prefs.initial(LoggingField.PREPARATION, entry.get("initial_state") or "") or ""
                if entry_type == "catalog"
                else "",
                placeholder="Final state",
                allow_add=False,
            ),
            cls="flex flex-col gap-1",
        ),
        # Starchy foods, fruit and dishes only (study §2.1).
        Div(
            _searchable_compact_input(
                name="conservation",
                options=[state.value for state in ConservationMethod],
                value="",
                placeholder="Conservation",
                allow_add=False,
            ),
            cls="flex flex-col gap-1",
        )
        if takes_preparation and (entry_type != "catalog" or entry.get("category") in CONSERVATION_CATEGORIES)
        else None,
    ]
    # A fruit only (study §6.3): kept when logging it to a meal, not in a container.
    ripeness_input = (
        Div(
            _searchable_compact_input(
                name="ripeness",
                options=[r.value for r in Ripeness],
                value="",
                placeholder="Ripeness",
                allow_add=False,
            ),
            cls="flex flex-col gap-1",
        )
        if entry_type == "catalog" and entry.get("category") == RIPENESS_CATEGORY.value
        else None
    )
    shown_inputs = [
        piece
        for piece in (preparation_inputs if show_preparation else []) + ([ripeness_input] if show_ripeness else [])
        if piece is not None
    ]
    folded_inputs = [
        piece
        for piece in (preparation_inputs if not show_preparation else []) + ([ripeness_input] if not show_ripeness else [])
        if piece is not None
    ]
    recipe_id = int(entry["id"]) if recipe_mode else 0
    # A recipe with several plates creates its own: it cannot go into a chosen one (§7.7).
    used_plates = {p.recipe_plate_id for p in recipe_portions or []}
    meal_selector = MealSelector(
        events or [],
        selected_id=(events[0].id if events else None),
        plate_options=plate_options,
        selected_plate_id=selected_plate_id,
        show_plates=not (recipe_mode and len(used_plates) > 1),
    )
    recipe_ingredients = (
        RecipeIngredientsBlock(recipe_id, recipe_portions or [], recipe_plates or [], can_edit, recipe_preparation)
        if recipe_mode
        else ""
    )
    action_button = (
        Button(
            "Add to meal",
            type="button",
            cls="web_button w-full px-4 py-3 text-sm md:text-base rounded-2xl bg-black text-white border-black",
            hx_post=f"/add_recipe/{recipe_id}",
            hx_target=f"#{msg_id}",
            hx_swap="innerHTML",
            hx_push_url="false",
            hx_include=f"#meal_selector, #plate_selector, #{form_id}",
            data_skip_page_loading="true",
            **{"hx-disabled-elt": "this"},
        )
        if recipe_mode
        else Button(
            "Log food",
            type="button",
            cls="web_button w-full px-4 py-3 text-sm md:text-base rounded-2xl bg-black text-white border-black",
            hx_post=f"/food/log/{entry_type}/{entry['id']}",
            hx_target=f"#{msg_id}",
            hx_swap="innerHTML",
            hx_push_url="false",
            hx_include=f"#meal_selector, #plate_selector, #{form_id}, #{root_id}_amount_method",
            data_skip_page_loading="true",
        )
    )
    # The whole amount into a new container, without plating (frontend §9.4).
    storage_buttons = (
        Div(
            *[
                Button(
                    f"Save to {STORAGE_LABELS[location].lower()}",
                    type="button",
                    cls="web_button w-full px-4 py-2 text-sm rounded-2xl",
                    hx_post=(
                        f"/food/fridge/store_recipe/{recipe_id}"
                        if recipe_mode
                        else f"/food/fridge/store/{entry_type}/{entry['id']}"
                    ),
                    hx_vals=json.dumps({"location": location.value}),
                    hx_target=f"#{msg_id}",
                    hx_swap="innerHTML",
                    hx_push_url="false",
                    hx_include=f"#{form_id}, #{root_id}_amount_method",
                    data_skip_page_loading="true",
                    **{"hx-disabled-elt": "this"},
                )
                for location in StorageLocation
            ],
            cls="w-full grid grid-cols-2 gap-3",
        )
        if archivable or recipe_mode
        else ""
    )

    return Div(
        Div(
            _food_back_button(),
            _detail_menu(
                Button(
                    edit_label,
                    type="button",
                    cls=_MENU_ITEM_CLS,
                    hx_get=edit_href,
                    hx_target="#main_content",
                    hx_swap="innerHTML",
                    hx_push_url="true",
                    **{"hx-on:click": "window.scrollTo({ top: 0, behavior: 'auto' });"},
                )
                if can_edit
                else None,
                # Anyone who sees the item can copy it, the owner too (decision 2026-10-27).
                Button(COPY_LABEL, type="button", cls=_MENU_ITEM_CLS, onclick=open_modal_js(copy_confirm_id)),
                Button(
                    "Unpublish" if is_published else "Publish",
                    type="button",
                    cls=_MENU_ITEM_CLS,
                    hx_post=f"/food/{'unpublish' if is_published else 'publish'}/{entry_type}/{entry['id']}",
                    hx_swap="none",
                    data_skip_page_loading="true",
                )
                if can_publish
                else None,
                Button(
                    delete_title,
                    type="button",
                    cls=_MENU_ITEM_CLS.replace("text-ink", "text-danger"),
                    onclick=open_modal_js(delete_confirm_id),
                )
                if can_remove
                else None,
                label="More actions",
            ),
            cls="w-full flex items-center justify-between",
        ),
        Div(
            Div(
                Div(
                    H1(entry.get("name") or "-", cls="text-2xl font-bold text-gray-900"),
                    P(subtitle, cls="text-sm text-gray-600"),
                    (
                        P(state_text, cls="text-xs font-semibold text-amber-700")
                        if is_archived
                        else (P(state_text, cls="text-xs text-gray-500") if state_text else "")
                    ),
                    # The user's own tags on this entry (frontend_conventions.md §9.4.1).
                    tags_block,
                    cls="flex flex-col gap-1",
                ),
                cls="flex items-start justify-between gap-3",
            ),
            cls="flex flex-col gap-1 w-full",
        ),
        meal_selector,
        Div(
            Form(
                Div(
                    Label(
                        "Food amount",
                        **{"for": display_id},
                        style="position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0;",
                    ),
                    Input(
                        type="text",
                        id=display_id,
                        name="amount_value",
                        inputmode="decimal",
                        value=amount_display,
                        aria_label="Food amount",
                        cls="web_input bg-white/60 rounded-lg border border-gray-300 px-2 py-1 w-24 text-base",
                        onchange=f"dbFoodDetailRefresh('{root_id}')",
                        onclick="this.select()",
                    ),
                    Span(side_unit_label, id=side_unit_id, cls="text-xs text-gray-600"),
                    Label(
                        "Food unit selector",
                        **{"for": select_id},
                        style="position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0;",
                    ),
                    Select(
                        *_detail_unit_options(serving_amount, base_unit),
                        id=select_id,
                        name="amount_unit",
                        data_display_id=display_id,
                        data_grams_id=grams_id,
                        data_side_unit_id=side_unit_id,
                        data_persist_key=f"food_detail_unit_{entry_type}_{entry['id']}",
                        aria_label="Food unit selector",
                        cls="web_input bg-white/60 rounded-lg border border-gray-300 px-2 py-1 text-xs md:text-sm justify-self-end",
                        onchange=f"dbFoodDetailOnUnitChange('{root_id}')",
                    ),
                    # Presentation-only helpers for food_detail.js: they have no
                    # `name`, so they are not submitted; the server converts the
                    # typed values itself (code_conventions.md 7.13).
                    Input(type="hidden", id=grams_id, value=f"{default_amount:.6f}"),
                    cls="flex items-center gap-2",
                ),
                Div(
                    Span("To plate", cls="text-xs text-gray-600"),
                    Label(
                        "Amount to plate",
                        **{"for": plate_value_id},
                        style="position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0;",
                    ),
                    Input(
                        type="text",
                        id=plate_value_id,
                        name="plate_value",
                        inputmode="decimal",
                        value="100",
                        aria_label="Amount to plate",
                        cls="web_input bg-white/60 rounded-lg border border-gray-300 px-2 py-1 w-16 md:w-20 text-base",
                        oninput=f"dbFoodDetailPlateRefresh('{root_id}')",
                        onchange=f"dbFoodDetailPlateRefresh('{root_id}')",
                        onclick="this.select()",
                    ),
                    Button(
                        "%",
                        type="button",
                        id=plate_unit_btn_id,
                        aria_label="Toggle to plate unit",
                        onclick=f"dbFoodDetailTogglePlateUnit('{root_id}')",
                        cls="""
                            web_button px-2 py-1 text-sm min-w-10
                            border border-gray-300 bg-white/85
                        """,
                    ),
                    Input(type="hidden", id=plate_unit_id, name="plate_unit", value=AmountInputUnit.PERCENT.value),
                    Input(type="hidden", id=plate_grams_id, value=f"{default_amount:.6f}"),
                    cls="flex items-center gap-2",
                ),
                # A cooked recipe weighs differently from its raw ingredients: in g, the
                # plate is weighed against the cooked total; empty, the amount above
                # (frontend §9.7).
                Div(
                    Label("Cooked total (g)", cls="text-xs text-gray-600", **{"for": f"{root_id}_cooked_total"}),
                    Input(
                        type="text",
                        id=f"{root_id}_cooked_total",
                        name="cooked_total",
                        inputmode="decimal",
                        placeholder="all",
                        cls="web_input bg-white/60 rounded-lg border border-gray-300 px-2 py-1 w-20 text-base",
                        oninput=f"dbFoodDetailPlateRefresh('{root_id}')",
                        onclick="this.select()",
                    ),
                    data_detail_cooked_total="true",
                    cls="flex items-center gap-2",
                    style="display:none;",
                )
                if recipe_mode
                else None,
                P(
                    f"Total amount (plate amount): {default_amount:.1f} ({default_amount:.1f}) {base_unit}",
                    id=plate_equivalent_id,
                    data_detail_plate_equivalent="true",
                    cls="text-xs text-gray-600",
                ),
                P(
                    f"Will be saved: {0.0:.1f} {base_unit}",
                    id=leftovers_id,
                    data_detail_leftovers="true",
                    cls="text-xs text-gray-600",
                ),
                # Where the rest goes, and in how many equal containers (frontend
                # §9.4, measurement §4.8.5); food_detail.js shows it with a rest.
                Div(
                    Div(
                        *[
                            PillRadio(
                                "leftover_location",
                                location.value,
                                STORAGE_LABELS[location],
                                location is StorageLocation.FRIDGE,
                                compact=True,
                            )
                            for location in StorageLocation
                        ],
                        cls="flex items-center gap-2",
                    ),
                    ContainersField("leftover_containers"),
                    data_detail_leftovers_choice="true",
                    cls="flex items-center justify-between gap-2 flex-wrap",
                    style="display:none;",
                ),
                cooked_weight if show_cooked_weight else None,
                None
                if plain_food or recipe_mode or not shown_inputs
                else Div(
                    Button(
                        "Preparation",
                        type="button",
                        cls="web_button px-2 py-1 text-[11px] w-fit",
                        onclick=(
                            f"const el=document.getElementById('{advanced_id}');"
                            f"const inner=document.getElementById('{advanced_inner_id}');"
                            "if(!el) return;"
                            "const isOpen = el.getAttribute('data-open') === '1';"
                            "if(!isOpen){"
                            "el.setAttribute('data-open','1');"
                            "el.style.overflow='hidden';"
                            "el.style.maxHeight = (inner ? (inner.scrollHeight + 8) : 220) + 'px';"
                            "el.style.opacity = '1';"
                            "setTimeout(function(){ if(el.getAttribute('data-open')==='1'){ el.style.overflow='visible'; } }, 320);"
                            "} else {"
                            "el.setAttribute('data-open','0');"
                            "el.style.overflow='hidden';"
                            "el.style.maxHeight = '0px';"
                            "el.style.opacity = '0';"
                            "}"
                        ),
                    ),
                    GuideHelpButton("preparation", "preparation"),
                    cls="flex items-center justify-end gap-1.5",
                ),
                None
                if plain_food or recipe_mode or not shown_inputs
                else Div(
                    Div(
                        *shown_inputs,
                        id=advanced_inner_id,
                        cls="grid grid-cols-2 md:grid-cols-3 gap-2",
                    ),
                    id=advanced_id,
                    data_open="0",
                    cls="w-full relative transition-all duration-300 ease-out overflow-hidden",
                    style="max-height:0px;opacity:0;",
                ),
                # In view, not inside Preparation: its tick fills Preparation's fields
                # and leaves the summary line below (§9.4).
                PreparationToConfirm(preparation, entry.get("name") or "this food", scope_id=form_id)
                if preparation and not plain_food and not recipe_mode and show_preparation
                else None,
                P(data_prep_summary=form_id, hidden=True, cls="text-xs text-gray-600")
                if preparation and not plain_food and not recipe_mode and show_preparation
                else None,
                None
                if plain_food or recipe_mode
                else MoreDetail(
                    Div(*folded_inputs, cls="grid grid-cols-2 md:grid-cols-3 gap-2") if folded_inputs else None,
                    None if show_cooked_weight else cooked_weight,
                    None if show_amount_method else _amount_method_field(root_id, None, boxed=False),
                    fold=prefs.folds,
                ),
                P("Grams are those of the ingredients as written.", cls="text-xs text-gray-600")
                if recipe_mode
                else None,
                id=form_id,
                cls="web_container p-3 rounded-2xl flex flex-col gap-2",
            ),
            cls="w-full",
        ),
        _amount_method_field(root_id, entry.get("default_amount_method"))
        if not (recipe_mode or plain_food) and show_amount_method
        else "",
        (
            RecipeMacrosGrid(recipe_id, summary)
            if recipe_mode
            else _no_macros_line(per100)
            if plain_food
            else DetailNutritionLabel(per100, default_amount, label_id=f"{root_id}_macros")
        ),
        RecipeDetailsGrid(recipe_id, summary) if recipe_mode else "" if plain_food else _detail_info_rows(info_rows),
        recipe_ingredients,
        RecipeNotesSection(entry.get("notes")) if recipe_mode else "",
        Div(action_button, cls="w-full"),
        storage_buttons,
        ConfirmActionModal(
            modal_id=copy_confirm_id,
            title=COPY_LABEL,
            question=COPY_QUESTION,
            yes_button=modal_confirm_button(
                "Yes",
                danger=False,
                hx_post=f"/food/copy/{entry_type}/{entry['id']}",
                hx_swap="none",
                hx_push_url="false",
                data_skip_page_loading="true",
                onclick=close_modal_js(copy_confirm_id),
            ),
        ),
        (
            ConfirmActionModal(
                modal_id=delete_confirm_id,
                title=delete_title,
                question=delete_question,
                yes_button=modal_confirm_button(
                    "Yes",
                    danger=True,
                    hx_post=(
                        f"/food/archive/{entry_type}/{entry['id']}"
                        if archivable
                        else f"/food/delete/recipe/{entry['id']}"
                    ),
                    hx_swap="none",
                    hx_push_url="false",
                    data_skip_page_loading="true",
                    onclick=close_modal_js(delete_confirm_id),
                ),
            )
            if can_remove
            else ""
        ),
        Div(id=msg_id, cls="min-h-6 text-xs"),
        _searchable_autocomplete_bootstrap_script(),
        Script(src=asset_busted("/js/cart_units.js"), defer="defer"),
        # A recipe's unit and plate written as text (frontend §9.7).
        Script(src=asset_busted("/js/inline_fields.js"), defer="defer"),
        Script(src=asset_busted("/js/food_detail.js"), defer="defer"),
        Script(src=asset_busted("/js/recipe_add.js"), defer="defer") if recipe_mode else None,
        data_food_detail="true",
        # Without a saved copy: coming back from its ingredient search must show what
        # was added there (frontend_conventions.md §5, §6).
        hx_history="false" if recipe_mode else None,
        data_detail_display_id=display_id,
        data_detail_select_id=select_id,
        data_detail_grams_id=grams_id,
        data_detail_side_unit_id=side_unit_id,
        data_detail_plate_value_id=plate_value_id,
        data_detail_plate_unit_id=plate_unit_id,
        data_detail_plate_unit_btn_id=plate_unit_btn_id,
        data_detail_plate_grams_id=plate_grams_id,
        data_detail_plate_equivalent_id=plate_equivalent_id,
        data_detail_leftovers_id=leftovers_id,
        data_detail_base_unit=base_unit,
        # Only emit the factor when the food really has one; the calculation
        # treats a missing factor as neutral (decision 2026-09-24).
        data_detail_cooking_factor=(
            str(cooking_factor) if entry_type == "catalog" and cooking_factor is not None else None
        ),
        data_detail_persist_key=persist_key,
        data_hide_cart="true",
        # Its blocks come in one after another (frontend_conventions.md §10).
        data_stagger="true",
        id=root_id,
        cls="""
            flex flex-col items-center
            gap-4
            md:mt-7 lg:mt-7 mt-2
            md:w-md lg:w-md w-xs
            w-full mx-auto
        """,
    )


def RecipeIngredientPickerCard(food: dict, recipe_id: int, recipe_name: str, recipe_plate_id: int | None = None):
    query = f"?recipe_plate_id={recipe_plate_id}" if recipe_plate_id else ""
    add_path = f"/food/recipe/{recipe_id}/ingredients/add/{food['entry_type']}/{food['id']}{query}"
    subtitle = ""
    if food.get("entry_type") == "catalog":
        subtitle = (food.get("brand") or "").strip()
    elif food.get("entry_type") == "manual_intake":
        subtitle = (food.get("origin") or "").strip()
    return Div(
        Div(
            H1(Span(food["name"]), cls="text-left text-[15px] font-semibold leading-snug"),
            Div(Span(subtitle, cls="truncate"), cls="flex items-center text-xs text-gray-500 min-w-0") if subtitle else "",
            P(_entry_meta(food), cls="text-xs text-gray-700 mt-0.5"),
            cls="flex flex-col min-w-0",
        ),
        Div(
            AddButton(
                label="+",
                include_meal_selector=False,
                hx_post=add_path,
                hx_disabled_elt="this",
                data_recipe_name=recipe_name,
                **{
                    "hx-on:htmx:after-request": (
                        "if(event.detail.successful&&window.dbShowAppNotice)"
                        "window.dbShowAppNotice('Added to '+this.dataset.recipeName);"
                    )
                },
            ),
            cls="flex items-center gap-2 ml-3",
        ),
        cls="web_container food_entry rounded-2xl flex items-center justify-between",
    )


def _recipe_picker_filters(recipe_id: int):
    """`Food` and `Favs`: the same two lists of Food, without recipes (frontend §9.7)."""
    buttons = []
    for text, value in (("Food", "food"), ("Favs", "favs")):
        buttons.append(
            Button(
                text,
                type="button",
                cls=f"{FILTER_ITEM_CLS} {'bg-black text-white shadow-md' if value == 'food' else 'bg-transparent text-gray-700'}",
                data_recipe_picker_filter="true",
                data_skip_page_loading="true",
                hx_get=f"/food/recipe/{recipe_id}/ingredients/list",
                hx_target="#recipe-ingredient-list",
                hx_swap="innerHTML",
                hx_include="#recipe_ingredient_search_input, #recipe_ingredient_filter, #recipe_ingredient_plate",
                **{
                    "hx-on:click": (
                        f"document.getElementById('recipe_ingredient_filter').value='{value}';"
                        "document.querySelectorAll('[data-recipe-picker-filter]').forEach(function(btn){"
                        "btn.classList.remove('bg-black','text-white','shadow-md');"
                        "btn.classList.add('bg-transparent','text-gray-700');"
                        "});"
                        "this.classList.remove('bg-transparent','text-gray-700');"
                        "this.classList.add('bg-black','text-white','shadow-md');"
                    )
                },
            )
        )
    return Div(
        Input(type="hidden", id="recipe_ingredient_filter", name="filter", value="food"),
        *buttons,
        cls="flex items-center gap-1.5",
    )


def RecipeIngredientPickerPage(recipe_entry: dict, list_nodes: list, recipe_plate_id: int | None = None):
    """The search of Food to pick ingredients, without the island or the buttons to
    create or scan: only foods, never recipes (frontend_conventions.md §9.7)."""
    recipe_id = int(recipe_entry.get("id") or 0)
    return Div(
        # Inside the page, so the island comes back on its own when the page is left.
        Style("#floating_island{display:none}"),
        Div(
            Button(
                "Back to recipe",
                type="button",
                cls="web_button self-start px-3 py-1.5 text-sm",
                onclick=back_js(f"/food/item/recipe/{recipe_id}"),
            ),
            cls="w-full flex justify-start",
        ),
        H1(f"Add ingredient to {recipe_entry.get('name') or 'recipe'}", cls="text-xl font-bold text-gray-900 w-full"),
        RecipeIngredientSearchInput(recipe_id),
        _recipe_picker_filters(recipe_id),
        _recipe_picker_plate_input(recipe_plate_id),
        Div(
            *list_nodes,
            id="recipe-ingredient-list",
            cls="w-full flex flex-col items-center gap-2",
        ),
        data_hide_cart="true",
        cls="""
            flex flex-col items-center
            gap-4
            md:mt-7 lg:mt-7 mt-2
            md:w-md lg:w-md w-xs
            w-full mx-auto
        """,
    )
