"""Helpers and mappings for injection zones (code_conventions.md §4.2).

The labels and images do not go into domain/constants.py (§4.2): they are
presentation artifacts, not domain concepts.
"""

from pathlib import Path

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


def InjectionZoneHotspots(modal_id: str):
    """Tappable zones over the map (frontend_conventions.md §9.9): a tap presses
    that zone's button in the pop-up `modal_id`, so the map and the buttons share
    one behaviour. Over the image with the same `meet` fit as its
    `object-contain`, so they line up at any size. Hidden from screen readers:
    the buttons are the accessible way to choose."""
    width, height = INJECTION_ZONE_MAP_SIZE
    return Svg(
        *[
            Rect(x=x, y=y, width=w, height=h, rx=30, fill="transparent", cls="cursor-pointer", data_zone_hit=zone.value)
            for zone, boxes in INJECTION_ZONE_HOTSPOTS.items()
            for x, y, w, h in boxes
        ],
        viewBox=f"0 0 {width} {height}",
        aria_hidden="true",
        cls="absolute inset-0 w-full h-full",
        onclick=(
            "var hit=event.target.closest('[data-zone-hit]');if(!hit)return;"
            f"var box=document.getElementById('{modal_id}');"
            "var button=box&&box.querySelector('button[data-zone=\"'+hit.getAttribute('data-zone-hit')+'\"]');"
            "if(button)button.click();"
        ),
    )
