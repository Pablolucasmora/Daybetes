"""Helpers and mappings for injection zones (code_conventions.md §4.2).

The labels and images do not go into domain/constants.py (§4.2): they are
presentation artifacts, not domain concepts.
"""

from pathlib import Path

from fasthtml.common import Div, Img, Input, P
from fasthtml.svg import Rect, Svg

from DayBetes_food.domain.constants import InjectionZone

BASE_INJECTION_ZONE_IMAGE = "/images/content/injection_zones/injection_zones.webp"

# The size of the map images, in pixels: the hotspots below are drawn in it.
INJECTION_ZONE_MAP_SIZE = (1316, 786)

# Where each zone is on the map, as (x, y, width, height) in its pixels, a bit
# larger than the drawn patch so a finger finds it. Arms and thighs are drawn
# twice, front (left half) and back (right half); front, the person's right is
# the viewer's left, and back, the viewer's right.
INJECTION_ZONE_HOTSPOTS: dict[InjectionZone, tuple[tuple[int, int, int, int], ...]] = {
    InjectionZone.RIGHT_ARM: ((80, 140, 90, 165), (1130, 145, 90, 165)),
    InjectionZone.LEFT_ARM: ((437, 140, 90, 165), (780, 145, 90, 165)),
    InjectionZone.ABDOMEN: ((200, 280, 205, 180),),
    InjectionZone.RIGHT_THIGH: ((150, 550, 80, 225), (1075, 558, 75, 222)),
    InjectionZone.LEFT_THIGH: ((375, 550, 80, 225), (845, 558, 75, 222)),
    InjectionZone.LEFT_GLUTEUS: ((862, 415, 132, 140),),
    InjectionZone.RIGHT_GLUTEUS: ((1000, 415, 132, 140),),
}

# Enum → presentation mappings (typed dictionaries, code_conventions.md §3.2)
INJECTION_ZONE_IMAGE_BY_ZONE: dict[InjectionZone, str] = {
    InjectionZone.RIGHT_ARM: "/images/content/injection_zones/injection_zones_right_arm.webp",
    InjectionZone.LEFT_ARM: "/images/content/injection_zones/injection_zones_left_arm.webp",
    InjectionZone.RIGHT_THIGH: "/images/content/injection_zones/injection_zones_right_thigh.webp",
    InjectionZone.LEFT_THIGH: "/images/content/injection_zones/injection_zones_left_thigh.webp",
    InjectionZone.ABDOMEN: "/images/content/injection_zones/injection_zones_abdomen.webp",
    InjectionZone.RIGHT_GLUTEUS: "/images/content/injection_zones/injection_zones_right_gluteus.webp",
    InjectionZone.LEFT_GLUTEUS: "/images/content/injection_zones/injection_zones_left_gluteus.webp",
}

INJECTION_ZONE_LABEL_BY_ZONE: dict[InjectionZone, str] = {
    InjectionZone.RIGHT_ARM: "Right arm",
    InjectionZone.LEFT_ARM: "Left arm",
    InjectionZone.RIGHT_THIGH: "Right thigh",
    InjectionZone.LEFT_THIGH: "Left thigh",
    InjectionZone.ABDOMEN: "Abdomen",
    InjectionZone.RIGHT_GLUTEUS: "Right gluteus",
    InjectionZone.LEFT_GLUTEUS: "Left gluteus",
}


def asset_busted(path: str) -> str:
    """Add cache busting (timestamp) to static asset paths."""
    static_root = Path(__file__).resolve().parents[1] / "static"
    rel = path[1:] if path.startswith("/") else path
    full = static_root / rel
    if not full.exists():
        return path
    return f"{path}?v={int(full.stat().st_mtime)}"


def injection_zone_label(zone: InjectionZone | None) -> str:
    """Readable label for an injection zone.

    If zone is None (not recorded), it returns "Zone not recorded".
    """
    return INJECTION_ZONE_LABEL_BY_ZONE[zone] if zone else "Zone not recorded"


def injection_zone_image(zone: InjectionZone | None) -> str:
    """Image/icon for an injection zone.

    If zone is None (not recorded), it returns BASE_INJECTION_ZONE_IMAGE.
    """
    return INJECTION_ZONE_IMAGE_BY_ZONE[zone] if zone else BASE_INJECTION_ZONE_IMAGE


ZONE_MAP_PROMPT = "Tap where you injected"


def zone_map_status(zone: InjectionZone | None) -> str:
    """The line under the map: what to do, or what is marked and how to clear it."""
    return f"{injection_zone_label(zone)} · tap again to clear" if zone else ZONE_MAP_PROMPT


# One handler for a tap and for Enter or Space on a focused zone: tapping the
# marked zone clears it (frontend_conventions.md §9.9).
_ZONE_MAP_JS = (
    "var hit=event.target.closest('[data-zone]');if(!hit)return;"
    "if(event.type==='keydown'){if(event.key!=='Enter'&&event.key!==' ')return;event.preventDefault();}"
    "var map=this.closest('[data-zone-map]');"
    "var input=map.querySelector('[data-zone-map-input]');"
    "var img=map.querySelector('[data-zone-map-image]');"
    "var status=map.querySelector('[data-zone-map-status]');"
    "var zone=hit.getAttribute('data-zone');var off=input.value===zone;"
    "input.value=off?'':zone;"
    "img.src=off?img.getAttribute('data-base-img'):hit.getAttribute('data-zone-img');"
    f"status.textContent=off?'{ZONE_MAP_PROMPT}':hit.getAttribute('data-zone-label')+' · tap again to clear';"
    "map.querySelectorAll('[data-zone][role=button]').forEach(function(el){"
    "el.setAttribute('aria-pressed',String(el.getAttribute('data-zone')===input.value));});"
)


def _zone_rect(zone: InjectionZone, box: tuple[int, int, int, int], selected: InjectionZone | None, first: bool):
    x, y, w, h = box
    common = {
        "data_zone": zone.value,
        "data_zone_img": asset_busted(INJECTION_ZONE_IMAGE_BY_ZONE[zone]),
        "data_zone_label": injection_zone_label(zone),
    }
    # A zone drawn twice is one control: its first box is the button, the
    # second only a larger target, so a screen reader hears it once.
    access = (
        {
            "role": "button",
            "tabindex": "0",
            "aria_label": injection_zone_label(zone),
            "aria_pressed": "true" if zone is selected else "false",
        }
        if first
        else {"aria_hidden": "true"}
    )
    return Rect(
        x=x, y=y, width=w, height=h, rx=30, fill="transparent",
        cls="cursor-pointer outline-none focus-visible:stroke-cyan-500 focus-visible:stroke-[6]",
        **common, **access,
    )


def InjectionZonePicker(selected_zone: InjectionZone | None = None, *, name: str = "zone"):
    """The injection zone, chosen on the body map alone (frontend_conventions.md
    §9.9): the image marks the zone, a line underneath says which one or what to
    do, and a hidden input carries it with its form. Tapping the marked zone
    clears it: the zone is optional. The zones are a transparent SVG over the
    image with the same `meet` fit as its `object-contain`, so they line up at
    any size, and each is a button for keyboards and screen readers."""
    width, height = INJECTION_ZONE_MAP_SIZE
    rects = [
        _zone_rect(zone, box, selected_zone, index == 0)
        for zone, boxes in INJECTION_ZONE_HOTSPOTS.items()
        for index, box in enumerate(boxes)
    ]
    return Div(
        Div(
            Img(
                src=asset_busted(injection_zone_image(selected_zone)),
                alt="",
                # Not downloaded until its pop-up opens.
                loading="lazy",
                cls="w-full max-h-[38vh] md:max-h-[46vh] object-contain rounded-2xl border border-gray-200 bg-white",
                data_zone_map_image="true",
                data_base_img=asset_busted(BASE_INJECTION_ZONE_IMAGE),
            ),
            Svg(
                *rects,
                viewBox=f"0 0 {width} {height}",
                role="group",
                aria_label="Injection zone",
                cls="absolute inset-0 w-full h-full",
                onclick=_ZONE_MAP_JS,
                onkeydown=_ZONE_MAP_JS,
            ),
            cls="w-full relative",
        ),
        P(
            zone_map_status(selected_zone),
            aria_live="polite",
            data_zone_map_status="true",
            cls="text-xs text-muted text-center",
        ),
        Input(type="hidden", name=name, value=selected_zone.value if selected_zone else "", data_zone_map_input="true"),
        data_zone_map="true",
        cls="w-full flex flex-col gap-1.5",
    )
