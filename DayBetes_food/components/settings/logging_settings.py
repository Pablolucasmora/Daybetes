"""`How much you log` in Settings > Meals (frontend_conventions.md §9.21, §9.27):
the mode, the three shortcuts and the field list by groups. Every touch saves
at once and the answer is this block read again (§6)."""

import json

from fasthtml.common import Button, Details, Div, Input, Label, P, Span, Summary

from DayBetes_food.components.cart.cart_shared import CHECKBOX_CLS, check_icon
from DayBetes_food.components.logging_fields import (
    ALWAYS_TEXT,
    FIELD_LABELS,
    GROUP_LABELS,
    MODE_LABELS,
    PRESET_LABELS,
)
from DayBetes_food.components.preparation import pill_cls
from DayBetes_food.domain.constants import LoggingMode, LoggingPreset
from DayBetes_food.domain.logging_fields import GROUP_FIELDS, REQUIRED_FIELDS, LoggingPrefs

LOGGING_SETTINGS_ID = "settings_meals_logging"
_TARGET = {"hx_target": f"#{LOGGING_SETTINGS_ID}", "hx_swap": "outerHTML"}


def _choice(label: str, chosen: bool, url: str, values: dict, *, small: bool = False):
    size = " px-2.5! py-1! text-xs!" if small else ""
    return Button(
        label,
        type="button",
        aria_pressed="true" if chosen else "false",
        cls=pill_cls(chosen) + size,
        hx_post=url,
        hx_vals=json.dumps(values),
        **_TARGET,
    )


def _mode_block(prefs: LoggingPrefs):
    return Div(
        Div(
            *[
                _choice(MODE_LABELS[mode][0], prefs.mode is mode, "/settings/meals/logging_mode", {"mode": mode.value})
                for mode in LoggingMode
            ],
            role="group",
            aria_label="Logging mode",
            cls="flex gap-2",
        ),
        P(MODE_LABELS[prefs.mode][1], cls="text-xs text-gray-600"),
        cls="flex flex-col gap-2",
    )


def _field_row(field, ticked: bool, required: bool):
    name, hint = FIELD_LABELS[field]
    box_id = f"logging_field_{field.value}"
    return Label(
        Div(
            Span(name, cls="text-sm text-stone-900"),
            Span(hint, cls="text-xs text-muted") if hint else None,
            Span("Needed by the study", cls="text-xs text-muted") if required else None,
            cls="flex flex-col",
        ),
        Div(
            Input(
                type="checkbox",
                id=box_id,
                checked=ticked or required,
                disabled=required,
                aria_label=name,
                cls=CHECKBOX_CLS,
                hx_post="/settings/meals/logging_field",
                # The state it asks for, so repeating a request never undoes it (§9.3.2).
                hx_vals=json.dumps({"field": field.value, "ticked": "false" if ticked else "true"}),
                hx_trigger="change",
                **_TARGET,
            ),
            check_icon(),
            cls="relative flex items-center",
        ),
        **{"for": box_id},
        cls="flex items-center justify-between gap-3 py-2 border-t border-line-soft cursor-pointer",
    )


def _group(group, fields, ticked, open_: bool):
    count = sum(1 for field in fields if field in ticked or field in REQUIRED_FIELDS)
    return Details(
        Summary(
            Span(GROUP_LABELS[group], cls="text-sm font-semibold text-stone-900"),
            Span(f"{count} of {len(fields)}", cls="ml-auto text-xs text-muted"),
            Span("›", cls="text-lg leading-none text-gray-500 transition-transform group-open:rotate-90"),
            cls="flex items-center gap-2 py-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden",
        ),
        Div(*[_field_row(field, field in ticked, field in REQUIRED_FIELDS) for field in fields]),
        open=open_,
        data_logging_group=group.value,
        cls="group border-t border-line",
    )


def _list_block(prefs: LoggingPrefs, open_group):
    ticked = prefs.ticked
    return Div(
        P("What I want to log", cls="web_section_label"),
        Div(
            *[
                _choice(PRESET_LABELS[preset], prefs.preset is preset, "/settings/meals/logging_preset",
                        {"preset": preset.value}, small=True)
                for preset in (LoggingPreset.MINIMUM, LoggingPreset.NORMAL, LoggingPreset.ALL)
            ],
            # Not a button: it is what the list becomes when edited.
            Span(PRESET_LABELS[LoggingPreset.CUSTOM], cls=pill_cls(True) + " px-2.5! py-1! text-xs!")
            if prefs.preset is LoggingPreset.CUSTOM
            else None,
            role="group",
            aria_label="Shortcuts",
            cls="flex flex-wrap gap-2",
        ),
        P(ALWAYS_TEXT, cls="text-xs text-gray-600"),
        P("Anything left out is still under More detail in each meal or food.", cls="text-xs text-gray-600"),
        Div(*[_group(group, fields, ticked, group is open_group) for group, fields in GROUP_FIELDS.items()], cls="flex flex-col"),
        cls="flex flex-col gap-2",
    )


def logging_settings_block(prefs: LoggingPrefs, open_group=None):
    """The mode and, in `meals`, the list (frontend §9.27). `open_group`: the
    group whose field was just touched, still open after the swap."""
    return Div(
        P("How much you log", cls="web_section_label"),
        _mode_block(prefs),
        _list_block(prefs, open_group) if prefs.mode is LoggingMode.MEALS else None,
        id=LOGGING_SETTINGS_ID,
        cls="web_container w-full flex flex-col gap-3 p-4",
    )
