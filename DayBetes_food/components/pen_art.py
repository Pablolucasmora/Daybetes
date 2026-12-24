"""The user's insulin pens as they really look (frontend_conventions.md §9.9): in the
home's kit and in `Log injection`, where the dose is typed in the pen's own window.
The pictures are static/images/pens; where each one has its window and its cap is in
static/css/input.css, by `data-pen-art`."""

from fasthtml.common import *

from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.domain.constants import InsulinType, PenFormat

# Prefilled pens with their own picture, by a word of the brand's name. Any other
# gets the plain pen of its insulin type with its name on the label.
_BRAND_PENS = {"fiasp": "fiasp_flextouch", "toujeo": "toujeo"}
_PLAIN_PENS = {InsulinType.RAPID: "plain_rapid", InsulinType.BASAL: "plain_basal"}
# A cartridge goes inside the reusable smart pen, seen through its window; without a
# picture of its own, a white one with the brand's name.
_SMART_PEN = "smart"
_BRAND_CARTRIDGES = {"fiasp": "cartridge_fiasp"}


def _of_brand(drawn: dict[str, str], brand_name: str) -> str | None:
    name = brand_name.lower()
    return next((file for word, file in drawn.items() if word in name), None)


def pen_art(pen) -> str:
    """The picture of a pen; None, a plain one, for a form with no pen chosen."""
    if pen is None:
        return _PLAIN_PENS[InsulinType.RAPID]
    if pen.format is PenFormat.CARTRIDGE:
        return _SMART_PEN
    return _of_brand(_BRAND_PENS, pen.brand_name) or _PLAIN_PENS[pen.insulin_type]


def _picture(name: str, cls: str):
    kind = "svg" if name.startswith("plain_") else "webp"
    return Img(src=asset_busted(f"/images/pens/{name}.{kind}"), alt="", draggable="false", cls=cls)


def PenDrawing(pen, *, opens: bool = False, **attrs):
    """`opens`: with its cap apart and a needle under it, for the injection."""
    art = pen_art(pen)
    inside, label = (), ()
    if art == _SMART_PEN:
        cartridge = _of_brand(_BRAND_CARTRIDGES, pen.brand_name)
        inside = _picture(cartridge, "pen_art_cartridge") if cartridge else Span(pen.brand_name, cls="pen_art_cartridge pen_art_label")
    elif pen is not None and art in _PLAIN_PENS.values():
        label = Span(pen.brand_name, cls="pen_art_label")
    cap = (Span(cls="pen_art_needle"), _picture(art, "pen_art_cap")) if opens else ()
    return Span(
        inside, cap, _picture(art, "pen_art_body"), label,
        data_pen_art=art,
        aria_hidden="true",
        cls="pen_art" + (" pen_art_opens" if opens else ""),
        **attrs,
    )


def DosePenDrawing(pen, *, chosen: bool):
    """One pen of `DosePen`, shown while it is the one chosen in the selector."""
    return PenDrawing(pen, opens=True, data_dose_pen=str(pen.id) if pen else "", hidden=not chosen)


def DosePen(pens, chosen_id: int | None, *, input_id: str):
    """The dose, typed in the window of the pen that is chosen (§9.9): a close-up of
    its dial. The whole picture is the field's label, so a tap anywhere types.
    static/js/dose_pen.js changes the pen and plays the injection once it is saved."""
    chosen = next((pen for pen in pens if pen.id == chosen_id), None)
    return Label(
        Div(
            DosePenDrawing(None, chosen=chosen is None),
            *[DosePenDrawing(pen, chosen=pen is chosen) for pen in pens],
            Input(
                type="text",
                id=input_id,
                name="units",
                inputmode="decimal",
                autocomplete="off",
                pattern="[0-9]+([\\.,][0-9]+)?",
                maxlength="5",
                placeholder="–",
                aria_label="Dose in units",
                cls="dose_window",
            ),
            data_pen_art=pen_art(chosen),
            data_dose_pens="true",
            cls="dose_pens",
        ),
        Span(cls="dose_skin", aria_hidden="true"),
        Span("Tap the pen and type the units", cls="dose_hint", data_dose_hint="true"),
        data_dose_stage="true",
        data_pen=str(chosen.id) if chosen else "",
        cls="dose_stage",
        **{"for": input_id},
    )
