"""The sensor change pop-up (frontend_conventions.md §9.23, decisions of the user
of 2026-12-03): instead of a card, a body seen from behind (the back view of
the injection zones), split in its left and right halves. The
arm is chosen by tapping its half; ✓ saves, after a short animation of the
applicator pressing the sensor onto the back of that arm, from the side.

The display (the time and the day it went on, real inputs laid over it) uses
the glucometer's digits. static/js/applicator.js paints it, marks the arm and
plays the animation. The ids and the URLs follow components/study_log.py.
"""

import json
from dataclasses import dataclass
from datetime import datetime

from fasthtml.common import *

from DayBetes_food.components.glucometer import (
    BRAND_LOGO,
    DIGIT_SEGMENTS,
    SAVE_ICON,
    lcd_colon,
    lcd_date_text,
    lcd_digits,
    lcd_time_text,
    lcd_zone,
)
from DayBetes_food.components.modal import (
    MODAL_LAYER_CLS,
    ModalFormError,
    close_modal_js,
    modal_confirm_button,
    modal_secondary_button,
    open_modal_js,
)
from DayBetes_food.domain.constants import SensorArm
from DayBetes_food.domain.study_log import SENSOR_BRAND_NAME_MAX_LENGTH, SENSOR_LIFE_DAYS, SENSOR_LIFE_DAYS_RANGE
from DayBetes_food.time_utils import to_local

# The torso seen from behind (decision of the user of 2026-12-03, from their
# picture): neck, shoulders, the arms down to the forearms and the back down
# to the waist, cut off at the top and the bottom; no head, no collarbones.
# Drawn flat: skin with a darker band as its edge. Its left contour, in a
# 240 x 182 box whose middle is x = 120; the right one is its mirror.
_MID = 120
# From the neck down the outside of the arm to where the forearm is cut off.
_OUTER = (
    (91, 0),
    ((92, 10), (90, 14), (84, 18)),
    ((76, 23), (66, 28), (58, 31)),
    ((46, 33), (38, 40), (33, 52)),
    ((29, 62), (30, 74), (30, 82)),
    ((29, 90), (26, 96), (25, 106)),
    ((22, 122), (18, 138), (13, 150)),
    ((9, 160), (7, 170), (6, 180)),
)
# From the cut of the forearm up its inside to the armpit, and down the side
# of the back to the waist.
_INNER = (
    (37, 180),
    ((40, 170), (40, 160), (39, 152)),
    ((38, 146), (42, 142), (46, 138)),
    ((52, 124), (57, 112), (58, 100)),
    ((59, 88), (54, 78), (53, 68)),
    ((57, 80), (62, 92), (68, 101)),
    ((66, 110), (67, 118), (71, 130)),
    ((74, 140), (72, 150), (69, 160)),
    ((67, 168), (64, 174), (62, 180)),
)


def _mirror(point):
    return (2 * _MID - point[0], point[1])


def _reverse(contour):
    """The same curve walked the other way."""
    points = [contour[0]]
    for c1, c2, end in contour[1:]:
        points += [c1, c2, end]
    points.reverse()
    return (points[0],) + tuple(tuple(points[i : i + 3]) for i in range(1, len(points), 3))


def _flip(contour):
    return (_mirror(contour[0]),) + tuple(tuple(_mirror(p) for p in seg) for seg in contour[1:])


def _p(point) -> str:
    return f"{point[0]:g},{point[1]:g}"


def _curves(contour, *, move=True) -> str:
    head = f"M{_p(contour[0])} " if move else f"L{_p(contour[0])} "
    return head + " ".join("C" + " ".join(_p(p) for p in seg) for seg in contour[1:])


# The skin: the left contours, the bottom, and the right ones walked back.
_TORSO_FILL = " ".join(
    [
        _curves(_OUTER),
        _curves(_INNER, move=False),
        _curves(_reverse(_flip(_INNER)), move=False),
        _curves(_reverse(_flip(_OUTER)), move=False),
        "Z",
    ]
)
# The sensor's place: a pill on the back of the upper arm, leaning with it.
_SENSOR_X, _SENSOR_Y = 28, 98


def _side(side: SensorArm) -> str:
    """The sensor's place on one arm, the sensor, and the applicator that comes
    in from the outside to press it on. The right arm's are mirrored."""
    x, y = _SENSOR_X, _SENSOR_Y
    flip = f' transform="translate({2 * _MID} 0) scale(-1 1)"' if side is SensorArm.RIGHT else ""
    return (
        f'<g class="applicator_side applicator_side_{side.value}"{flip}>'
        f'<g transform="rotate(10 {x} {y})">'
        f'<rect x="{x - 3}" y="{y - 9}" width="6" height="18" rx="3" class="applicator_arm_spot"/>'
        f'<g class="applicator_sensor"><rect x="{x - 3}" y="{y - 9}" width="6" height="18" rx="3" class="applicator_sensor_dome"/></g>'
        f'<g class="applicator_press">'
        f'<rect x="{x - 25}" y="{y - 12}" width="20" height="24" rx="6" class="applicator_press_body"/>'
        f'<rect x="{x - 6}" y="{y - 10}" width="4" height="20" rx="1.5" class="applicator_press_rim"/></g>'
        f"</g></g>"
    )


def _torso_svg(uid: str) -> NotStr:
    # The gradients' ids are unique per pop-up: one inside a closed (hidden)
    # dialog does not paint for another. Their colours come from the CSS:
    # the chosen side in skin, the other grey, fading into each other in the
    # middle of the back.
    skin, edge = f"{uid}_skin", f"{uid}_edge"

    def fade(gid, var):
        return (
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{2 * _MID}" y2="0">'
            f'<stop offset=".36" class="applicator_stop" style="stop-color:var(--{var}-left)"/>'
            f'<stop offset=".64" class="applicator_stop" style="stop-color:var(--{var}-right)"/></linearGradient>'
        )

    outline = " ".join(
        [_curves(_OUTER), _curves(_INNER), _curves(_flip(_OUTER)), _curves(_flip(_INNER))]
    )
    return NotStr(
        f'<svg viewBox="-34 -2 308 186" class="applicator_torso" aria-hidden="true">'
        f"<defs>{fade(skin, 'arm-skin')}{fade(edge, 'arm-edge')}</defs>"
        f'<path d="{_TORSO_FILL}" fill="url(#{skin})"/>'
        f'<path d="{outline}" class="applicator_torso_edge" stroke="url(#{edge})"/>'
        # A hint of the spine and the shoulder blades: it is the back.
        f'<path d="M120,40 L120,150" class="applicator_torso_fold" stroke="url(#{edge})"/>'
        f'<path d="M86,52 C80,64 80,78 90,88 M154,52 C160,64 160,78 150,88" class="applicator_torso_fold" stroke="url(#{edge})"/>'
        f"{_side(SensorArm.LEFT)}{_side(SensorArm.RIGHT)}"
        f"</svg>"
    )


def _arm(side: SensorArm, current: SensorArm | None):
    """Half of the torso, to be tapped: a radio laid over it."""
    label = "Left arm" if side is SensorArm.LEFT else "Right arm"
    return Label(
        Input(
            type="radio",
            name="arm",
            value=side.value,
            checked=current is side,
            aria_label=label,
            data_applicator_arm="true",
            cls="sr-only",
        ),
        Span("LEFT" if side is SensorArm.LEFT else "RIGHT", cls="applicator_arm_label"),
        cls=f"applicator_arm applicator_arm_{side.value}",
    )


SENSOR_BRANDS_URL = "/log/sensor/brands"
# The fields of the web's forms (components/study_log.py).
_FIELD_CLS = "web_input border border-white rounded-lg px-2 py-1 text-base w-full min-w-0"


@dataclass(frozen=True)
class SensorBrands:
    """The applicator's brands as the route read them, and the one a new
    sensor starts on: drawn with the pop-up, so it opens full."""

    brands: tuple
    new_id: int | None


def sensor_brands_for(brands, current_sensor) -> SensorBrands:
    """A new sensor starts on the brand of the one in place, or the first."""
    new_id = current_sensor.brand.id if current_sensor and current_sensor.brand else None
    if new_id is None and brands:
        new_id = brands[0].id
    return SensorBrands(tuple(brands), new_id)


def sensor_brand_chips(brands, selected_id, *, managing=False, error=None):
    """The brands to choose from, as chips (a radio each), and `+`, which
    unfolds the way to add one or delete one (code §11.2.16). Swapped whole by
    its routes. Without brands, the sensor counts 15 days."""
    chips = [
        Span(
            Label(
                Input(
                    type="radio",
                    name="sensor_brand_id",
                    value=str(brand.id),
                    checked=brand.id == selected_id,
                    cls="sr-only",
                ),
                Span(brand.name),
                Span(f"{brand.life_days}d", cls="applicator_chip_days"),
                cls="applicator_chip",
            ),
            Button(
                "×",
                type="button",
                aria_label=f"Delete {brand.name}",
                cls="applicator_chip_delete",
                hx_post=f"{SENSOR_BRANDS_URL}/{brand.id}/delete",
                hx_include="closest [data-applicator-brands]",
                hx_target="closest [data-applicator-brands]",
                hx_swap="outerHTML",
            ),
            cls="applicator_chip_wrap",
        )
        for brand in brands
    ]
    return Div(
        Div(
            *chips,
            Button(
                "−" if managing else "+",
                type="button",
                aria_label="Sensor brands",
                aria_expanded="true" if managing else "false",
                data_applicator_manage="true",
                cls="applicator_chip applicator_chip_add",
            ),
            cls="applicator_chips",
        ),
        # The new brand, folded under the chips until `+`.
        Div(
            Div(
                Div(
                    Div(
                        Label(
                            Span("Name", cls="text-xs text-gray-600"),
                            Input(
                                type="text",
                                name="brand_name",
                                placeholder="Libre 3",
                                maxlength=str(SENSOR_BRAND_NAME_MAX_LENGTH),
                                autocomplete="off",
                                cls=_FIELD_CLS,
                            ),
                            cls="flex flex-col gap-1 min-w-0 flex-1",
                        ),
                        Label(
                            Span("Days", cls="text-xs text-gray-600"),
                            Input(
                                type="number",
                                name="brand_days",
                                value=str(SENSOR_LIFE_DAYS),
                                min=str(int(SENSOR_LIFE_DAYS_RANGE.minimum)),
                                max=str(int(SENSOR_LIFE_DAYS_RANGE.maximum)),
                                inputmode="numeric",
                                cls=f"{_FIELD_CLS} text-center",
                            ),
                            cls="flex flex-col gap-1 w-16",
                        ),
                        cls="flex items-end gap-2",
                    ),
                    ModalFormError(error) if error else None,
                    Div(
                        modal_secondary_button("Cancel", data_applicator_manage="true"),
                        modal_confirm_button(
                            "Add",
                            cls="applicator_brand_add",
                            hx_post=SENSOR_BRANDS_URL,
                            hx_include="closest [data-applicator-brands]",
                            hx_target="closest [data-applicator-brands]",
                            # The form folds first (static/js/applicator.js).
                            hx_swap="outerHTML swap:240ms",
                        ),
                        cls="flex justify-end gap-2",
                    ),
                    cls="applicator_brand_form",
                ),
                cls="min-h-0 overflow-hidden",
            ),
            cls="applicator_brand_fold",
        ),
        data_applicator_brands="true",
        data_managing="true" if managing else None,
        cls="applicator_brands",
    )


def _display(at: datetime, editing: bool):
    return Div(
        lcd_zone(
            *lcd_digits(lcd_time_text(at)[:2], 2, "lcd_small"),
            lcd_colon(),
            *lcd_digits(lcd_time_text(at)[2:], 2, "lcd_small"),
            native=Input(
                type="time",
                name="changed_hour",
                value=at.strftime("%H:%M"),
                aria_label="Time",
                data_lcd_hour="true",
                cls="lcd_native",
            ),
            cls="lcd_time",
        ),
        Span("EDIT", cls="scale_badge") if editing else None,
        lcd_zone(
            *lcd_digits(lcd_date_text(at), 5, "lcd_small"),
            native=Input(
                type="date",
                name="changed_date",
                value=at.strftime("%Y-%m-%d"),
                aria_label="Date",
                data_lcd_day="true",
                cls="lcd_native",
            ),
            cls="lcd_date",
        ),
        data_lcd="true",
        cls="applicator_display",
    )


def ApplicatorModal(modal_id: str, now_local: datetime, *, post_url: str, error_id: str, values=None, delete_modal_id=None, sensor_brands: SensorBrands | None = None):
    """The applicator as a pop-up: a new sensor, or `values` to correct it.
    `sensor_brands`: its brands, drawn with it; without them it asks for them."""
    editing = delete_modal_id is not None
    at = to_local(values.changed_at) if values else now_local
    arm = values.arm if values else None
    brand = Div(
        Img(src=BRAND_LOGO, alt="DayBetes", cls="meter_brand_logo"),
        Button(
            "DELETE",
            type="button",
            aria_label="Delete sensor change",
            cls="meter_brand_delete",
            onclick=close_modal_js(modal_id) + open_modal_js(delete_modal_id),
        )
        if editing
        else None,
        cls="applicator_brand",
    )
    # The brands come with the pop-up when its route read them; otherwise on
    # their own: GET /log/sensor/brands, with the one to choose.
    if sensor_brands is not None:
        brands = sensor_brand_chips(
            sensor_brands.brands, values.sensor_brand_id if values else sensor_brands.new_id
        )
    else:
        brands = Div(
            hx_get=f"{SENSOR_BRANDS_URL}?selected={(values.sensor_brand_id or 'none') if values else 'current'}",
            hx_trigger="load",
            hx_swap="outerHTML",
            cls="applicator_brands",
        )
    device = Div(
        _display(at, editing),
        brands,
        Div(
            _torso_svg(modal_id),
            _arm(SensorArm.LEFT, arm),
            _arm(SensorArm.RIGHT, arm),
            role="radiogroup",
            aria_label="Arm",
            cls="applicator_stage",
        ),
        Div(
            brand,
            Button(
                NotStr(SAVE_ICON),
                type="button",
                aria_label="Save sensor change",
                data_applicator_save="true",
                cls="clock_save",
                hx_post=post_url,
                hx_include="closest form",
                hx_target=f"#{error_id}",
                hx_swap="innerHTML",
                hx_disabled_elt="this",
                # The animation first (static/js/applicator.js), then the request.
                hx_trigger="applied",
            ),
            cls="applicator_keys",
        ),
        Input(type="hidden", name="note", value=(values.note or "") if values else ""),
        data_applicator="true",
        data_editing="true" if editing else None,
        data_lcd_digits=json.dumps(DIGIT_SEGMENTS),
        cls="applicator_box",
    )
    return Dialog(
        Div(
            Form(
                device,
                Div(id=error_id, cls="meter_error w-full"),
                onclick="event.stopPropagation()",
                onsubmit="return false;",
                tabindex="-1",
                autofocus=True,
                cls="applicator_sheet",
            ),
            id=modal_id,
            onclick=close_modal_js(modal_id),
            cls=MODAL_LAYER_CLS,
        ),
        cls="db_modal",
        data_applicator_modal="true",
    )
