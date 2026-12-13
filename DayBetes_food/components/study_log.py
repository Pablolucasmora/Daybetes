"""Study logs (frontend_conventions.md §9.18, code_conventions.md §11.2.15): the
`Log` page with the open periods and the last days, the glucometer's readings
page, the pop-up of each log (the glucometer's is the drawn meter of
components/glucometer.py), and the menu's `Study` block. static/js/study_log.js
closes a pop-up on `studyLogChanged`, gives the notice and repaints the list
that shows the logs (`data-study-log-refresh`) or the menu."""

import json
from datetime import date, datetime

from fasthtml.common import *

from DayBetes_food.components.alarm_clock import AlarmClockModal
from DayBetes_food.components.applicator import ApplicatorModal
from DayBetes_food.components.glucometer import READINGS_URL, GlucometerModal
from DayBetes_food.components.modal import (
    ConfirmActionModal,
    ModalFormError,
    ModalLayer,
    close_modal_js,
    modal_confirm_button,
    modal_secondary_button,
    open_modal_js,
)
from DayBetes_food.components.navigation import back_js
from DayBetes_food.components.scale import ScaleLayer, ScaleModal
from DayBetes_food.domain.constants import (
    ContextEventKind,
    FeverStatus,
    GlucometerReason,
    IllnessType,
    MedicationRoute,
    PeriodKind,
    SensorArm,
    StudyLogKind,
)
from DayBetes_food.domain.study_log import (
    LOG_KIND_MAX_LENGTH,
    MEDICATION_DOSE_MAX_LENGTH,
    MEDICATION_NAME_MAX_LENGTH,
    NOTE_MAX_LENGTH,
    STUDY_NOTE_MAX_LENGTH,
    check_in_due,
    sensor_timing,
)
from DayBetes_food.time_utils import to_local

KIND_TITLES = {
    StudyLogKind.GLUCOMETER: "Glucometer",
    StudyLogKind.DAILY: "Morning check-in",
    StudyLogKind.CONTEXT: "Context event",
    StudyLogKind.PERIOD: "Period",
    StudyLogKind.MEDICATION: "Medication",
    StudyLogKind.WEIGHT: "Weight",
    StudyLogKind.SENSOR: "Sensor change",
    StudyLogKind.NOTE: "Note",
}
_KIND_HINTS = {
    StudyLogKind.GLUCOMETER: "finger prick",
    StudyLogKind.DAILY: "sleep, stress, mood",
    StudyLogKind.CONTEXT: "exam, night out…",
    StudyLogKind.PERIOD: "exams, illness…",
    StudyLogKind.MEDICATION: "and supplements",
    StudyLogKind.WEIGHT: "weekly",
    StudyLogKind.SENSOR: "new sensor",
    StudyLogKind.NOTE: "anything else",
}

PERIOD_LABELS = {
    PeriodKind.EXAMS: "Exams",
    PeriodKind.HOLIDAYS: "Holidays",
    PeriodKind.ILLNESS: "Illness",
    PeriodKind.TRAVEL: "Travel",
    PeriodKind.ROUTINE_CHANGE: "Change of routine",
    PeriodKind.TREATMENT_CHANGE: "Change of treatment",
    PeriodKind.OTHER: "Other",
}
ILLNESS_LABELS = {
    IllnessType.RESPIRATORY: "Respiratory",
    IllnessType.GASTROINTESTINAL: "Gastrointestinal",
    IllnessType.LOCAL_INFECTION: "Local infection (skin, wound, dental…)",
    IllnessType.OTHER: "Other",
}
FEVER_LABELS = {FeverStatus.YES: "Yes", FeverStatus.NO: "No", FeverStatus.NOT_MEASURED: "Not measured"}
CONTEXT_LABELS = {
    ContextEventKind.EXAM: "Exam",
    ContextEventKind.INTERVIEW: "Interview",
    ContextEventKind.PRESENTATION: "Presentation",
    ContextEventKind.COMPETITION: "Competition",
    ContextEventKind.OTHER_STRESS: "Other stressful moment",
    ContextEventKind.NIGHT_OUT: "Night out",
    ContextEventKind.RELAXATION: "Relaxation (piano, music…)",
}
ROUTE_LABELS = {
    MedicationRoute.ORAL: "Oral",
    MedicationRoute.TOPICAL: "Cream / topical",
    MedicationRoute.INHALED: "Inhaled",
    MedicationRoute.INJECTED: "Injected (not insulin)",
    MedicationRoute.OTHER: "Other",
}
ARM_LABELS = {SensorArm.LEFT: "Left arm", SensorArm.RIGHT: "Right arm"}
REASON_LABELS = {
    GlucometerReason.MORNING: "Morning check",
    GlucometerReason.LOW: "Checking a low",
    GlucometerReason.HIGH: "Checking a high",
    GlucometerReason.OTHER: "Other",
}
# The 0-4 scales of the check-in (study §2.2 O), from the lowest to the highest.
SLEEP_SCALE = ("Very bad", "Bad", "OK", "Good", "Very good")
STRESS_SCALE = ("None", "Low", "Some", "High", "Very high")
MOOD_SCALE = ("Very low", "Low", "OK", "Good", "Very good")

_FIELD_CLS = "web_input border border-white rounded-lg px-2 py-1 text-base w-full min-w-0"
_SMALL_BUTTON_CLS = "web_button px-3 py-1 text-xs"
MODAL_SLOT_ID = "study_log_modal_slot"
NEW_MODAL_PREFIX = "study_log_new_"


def _page_link(url: str) -> dict:
    """htmx attributes of a button that opens a page of the web (§5)."""
    return {
        "hx_get": url,
        "hx_target": "#main_content",
        "hx_swap": "innerHTML",
        "hx_push_url": "true",
        "hx-on:click": "window.scrollTo({ top: 0, behavior: 'auto' });",
    }


def new_modal_id(kind: StudyLogKind) -> str:
    return f"{NEW_MODAL_PREFIX}{kind.value}"


def edit_modal_id(kind: StudyLogKind, log_id: int) -> str:
    return f"study_log_edit_{kind.value}_{log_id}"


def delete_modal_id(kind: StudyLogKind, log_id: int) -> str:
    return f"study_log_delete_{kind.value}_{log_id}"


# --- Fields ------------------------------------------------------------------------


def _labelled(label: str, *controls, cls: str = ""):
    return Div(Label(label, cls="text-xs text-gray-600"), *controls, cls=f"flex flex-col gap-1 min-w-0 {cls}")


def _moment(prefix: str, label: str, value_local: datetime):
    """A time with its date, both visible: these logs are often written later."""
    return Div(
        _labelled(
            f"{label} time",
            Input(type="time", name=f"{prefix}_hour", value=value_local.strftime("%H:%M"), cls=_FIELD_CLS),
        ),
        _labelled(
            f"{label} date",
            Input(type="date", name=f"{prefix}_date", value=value_local.strftime("%Y-%m-%d"), cls=_FIELD_CLS),
        ),
        cls="grid grid-cols-2 gap-3",
    )


def _select(name: str, labels: dict, current, *, placeholder: str | None = None, **attrs):
    options = []
    if placeholder is not None:
        options.append(Option(placeholder, value="", selected=current is None))
    options += [Option(text, value=member.value, selected=member == current) for member, text in labels.items()]
    return Select(*options, name=name, cls=_FIELD_CLS, **attrs)


def kind_label(labels: dict, kind: str) -> str:
    """The words of a kind: a built-in one's label, or the user's own."""
    return labels.get(kind, kind)


def kind_value(labels: dict, raw) -> str:
    """What a kind field holds once sent: a built-in kind written as its label
    (or its value), any case, is that kind; anything else, the user's words."""
    text = " ".join(str(raw or "").split())
    for member, label in labels.items():
        if text.lower() in (label.lower(), member.value):
            return member.value
    return text


def _kind_field(name: str, labels: dict, current: str | None, used, *, list_id: str, placeholder: str, **attrs):
    """Choose a kind or write a new one (like the medication names): the
    built-in kinds and the ones used before are suggested."""
    options = list(labels.values()) + [kind for kind in (used or ()) if kind not in labels]
    return (
        Input(
            type="text",
            name=name,
            list=list_id,
            value=kind_label(labels, current) if current else "",
            maxlength=str(LOG_KIND_MAX_LENGTH),
            placeholder=placeholder,
            autocomplete="off",
            onclick="this.select()",
            cls=_FIELD_CLS,
            **attrs,
        ),
        Datalist(*[Option(value=text) for text in options], id=list_id),
    )


def _note(current: str | None, *, name: str = "note", label: str = "Note (optional)", max_length=NOTE_MAX_LENGTH, rows=2):
    return _labelled(
        label,
        Textarea(current or "", name=name, rows=str(rows), maxlength=str(max_length), cls=f"{_FIELD_CLS} text-sm"),
    )


def _scale(name: str, question: str, words: tuple, current: int | None, *, optional: bool = False):
    """0-4 as five pills, one tap each (radio buttons: no script needed)."""
    pills = []
    for value, word in enumerate(words):
        pills.append(
            Label(
                Input(type="radio", name=name, value=str(value), checked=current == value, cls="peer sr-only"),
                Span(
                    Span(str(value), cls="font-bold"),
                    Span(word, cls="text-[10px] leading-tight text-center"),
                    cls="flex flex-col items-center gap-0.5 rounded-xl border border-line bg-control px-1 py-1.5 "
                    "peer-checked:bg-ink peer-checked:text-white peer-checked:border-ink cursor-pointer",
                ),
                cls="flex-1 min-w-0",
            )
        )
    if optional:
        pills.append(
            Label(
                Input(type="radio", name=name, value="", checked=current is None, cls="peer sr-only"),
                Span(
                    "–",
                    cls="flex h-full items-center justify-center rounded-xl border border-line bg-control px-2 "
                    "peer-checked:bg-ink peer-checked:text-white peer-checked:border-ink cursor-pointer",
                ),
                aria_label="Not given",
            )
        )
    return Div(P(question, cls="text-xs text-gray-600"), Div(*pills, cls="flex gap-1"), cls="flex flex-col gap-1")


def _yes_no(name: str, question: str, current: bool | None):
    pills = [
        Label(
            Input(type="radio", name=name, value=value, checked=current is checked, cls="peer sr-only"),
            Span(
                text,
                cls="block rounded-xl border border-line bg-control px-4 py-1.5 text-sm text-center "
                "peer-checked:bg-ink peer-checked:text-white peer-checked:border-ink cursor-pointer",
            ),
            cls="flex-1",
        )
        for value, text, checked in (("no", "No", False), ("yes", "Yes", True))
    ]
    return Div(P(question, cls="text-xs text-gray-600"), Div(*pills, cls="flex gap-2"), cls="flex flex-col gap-1")


def _fields(kind: StudyLogKind, values, now_local: datetime, suggestions=None):
    """The fields of one log, empty or with `values` (aware instants)."""
    if kind is StudyLogKind.DAILY:
        return (
            _labelled(
                "Morning of",
                Input(
                    type="date",
                    name="log_date",
                    value=(values.log_date if values else now_local.date()).isoformat(),
                    cls=_FIELD_CLS,
                ),
            ),
            _scale("sleep_quality", "How did you sleep last night?", SLEEP_SCALE, values.sleep_quality if values else None),
            _scale("stress", "Stress yesterday", STRESS_SCALE, values.stress if values else None),
            _scale("mood", "Mood yesterday", MOOD_SCALE, values.mood if values else None),
            _yes_no("symptoms", "Any symptom of illness yesterday?", values.symptoms if values else None),
            _note(values.note if values else None),
            P(
                "A stressful moment yesterday you did not log? Add it as a context event.",
                cls="text-xs text-gray-600",
            ),
        )
    if kind is StudyLogKind.CONTEXT:
        start = to_local(values.started_at) if values else now_local
        end = to_local(values.ended_at) if values else now_local
        return (
            _labelled(
                "What",
                *_kind_field(
                    "kind",
                    CONTEXT_LABELS,
                    values.kind if values else None,
                    (suggestions or {}).get(StudyLogKind.CONTEXT),
                    list_id="study_log_context_kinds",
                    placeholder="Choose or write: exam, gig…",
                ),
            ),
            _moment("start", "Start", start),
            _moment("end", "End", end),
            _scale("stress", "Stress you felt (optional)", STRESS_SCALE, values.stress if values else None, optional=True),
            _note(values.note if values else None),
        )
    if kind is StudyLogKind.PERIOD:
        is_illness = values is not None and values.kind == PeriodKind.ILLNESS.value
        illness_words = json.dumps([PERIOD_LABELS[PeriodKind.ILLNESS].lower(), PeriodKind.ILLNESS.value])
        toggle_js = (
            "const box=this.closest('form').querySelector('[data-illness-fields]');"
            f"if(box){{box.classList.toggle('hidden',!{illness_words}.includes(this.value.trim().toLowerCase()));}}"
        )
        return (
            _labelled(
                "Kind",
                *_kind_field(
                    "kind",
                    PERIOD_LABELS,
                    values.kind if values else None,
                    (suggestions or {}).get(StudyLogKind.PERIOD),
                    list_id="study_log_period_kinds",
                    placeholder="Choose or write: exams, moving…",
                    oninput=toggle_js,
                ),
            ),
            Div(
                _labelled(
                    "From",
                    Input(
                        type="date",
                        name="started_on",
                        value=(values.started_on if values else now_local.date()).isoformat(),
                        cls=_FIELD_CLS,
                    ),
                ),
                _labelled(
                    "To (empty while it lasts)",
                    Input(
                        type="date",
                        name="ended_on",
                        value=values.ended_on.isoformat() if values and values.ended_on else "",
                        cls=_FIELD_CLS,
                    ),
                ),
                cls="grid grid-cols-2 gap-3",
            ),
            Div(
                _labelled(
                    "Illness",
                    _select(
                        "illness_type",
                        ILLNESS_LABELS,
                        values.illness_type if values else None,
                        placeholder="Not given",
                    ),
                ),
                _labelled("Fever", _select("fever", FEVER_LABELS, values.fever if values else None, placeholder="Not given")),
                data_illness_fields="true",
                cls="grid grid-cols-2 gap-3" + ("" if is_illness else " hidden"),
            ),
            _note(values.note if values else None),
        )
    if kind is StudyLogKind.MEDICATION:
        at = to_local(values.taken_at) if values else now_local
        list_id = "study_log_medication_names"
        return (
            _labelled(
                "What",
                Input(
                    type="text",
                    name="name",
                    list=list_id,
                    value=values.name if values else "",
                    maxlength=str(MEDICATION_NAME_MAX_LENGTH),
                    placeholder="e.g. Ibuprofen, creatine",
                    autocomplete="off",
                    cls=_FIELD_CLS,
                ),
            ),
            Datalist(*[Option(value=name) for name in (suggestions or {}).get(StudyLogKind.MEDICATION, ())], id=list_id),
            Div(
                _labelled("How", _select("route", ROUTE_LABELS, values.route if values else MedicationRoute.ORAL)),
                _labelled(
                    "Dose (optional)",
                    Input(
                        type="text",
                        name="dose",
                        value=(values.dose or "") if values else "",
                        maxlength=str(MEDICATION_DOSE_MAX_LENGTH),
                        placeholder="e.g. 600 mg",
                        cls=_FIELD_CLS,
                    ),
                ),
                cls="grid grid-cols-2 gap-3",
            ),
            _moment("taken", "Taken", at),
            _note(values.note if values else None),
            P(
                "With 1 g of carbs or more per dose (gummies, protein powder), log it as a food instead.",
                cls="text-xs text-gray-600",
            ),
        )
    if kind is StudyLogKind.WEIGHT:
        at = to_local(values.measured_at) if values else now_local
        return (
            _labelled(
                "Weight (kg)",
                Input(
                    type="text",
                    inputmode="decimal",
                    name="weight_kg",
                    value=f"{values.weight_kg:g}" if values else "",
                    placeholder="e.g. 72.4",
                    cls=_FIELD_CLS,
                ),
            ),
            _moment("measured", "Weighed", at),
            _note(values.note if values else None),
            P("Same scale, fasting, after the toilet.", cls="text-xs text-gray-600"),
        )
    if kind is StudyLogKind.SENSOR:
        at = to_local(values.changed_at) if values else now_local
        return (
            _labelled("Arm", _select("arm", ARM_LABELS, values.arm if values else None, placeholder="Choose")),
            _moment("changed", "Put on", at),
            _note(values.note if values else None),
        )
    if kind is StudyLogKind.NOTE:
        at = to_local(values.noted_at) if values else now_local
        return (
            _note(values.body if values else None, name="body", label="Note", max_length=STUDY_NOTE_MAX_LENGTH, rows=4),
            _moment("noted", "Noted", at),
        )
    raise ValueError(kind)


def StudyLogModal(kind: StudyLogKind, now_local: datetime, *, row=None, suggestions=None, values=None):
    """The pop-up of a new log, or of `row` to edit or delete it. `values` fills a
    new one (today's check-in, already filled, is edited from the menu)."""
    editing = row is not None
    modal_id = edit_modal_id(kind, row.id) if editing else new_modal_id(kind)
    error_id = f"{modal_id}_error"
    post_url = f"/log/{kind.value}/{row.id}/update" if editing else f"/log/{kind.value}"
    if kind is StudyLogKind.GLUCOMETER:
        return GlucometerModal(
            modal_id,
            now_local,
            post_url=post_url,
            error_id=error_id,
            values=row.values if editing else values,
            delete_modal_id=delete_modal_id(kind, row.id) if editing else None,
        )
    if kind is StudyLogKind.DAILY:
        return AlarmClockModal(
            modal_id,
            now_local,
            post_url=post_url,
            error_id=error_id,
            values=row.values if editing else values,
            delete_modal_id=delete_modal_id(kind, row.id) if editing else None,
        )
    if kind is StudyLogKind.SENSOR:
        return ApplicatorModal(
            modal_id,
            now_local,
            post_url=post_url,
            error_id=error_id,
            values=row.values if editing else values,
            delete_modal_id=delete_modal_id(kind, row.id) if editing else None,
        )
    if kind is StudyLogKind.WEIGHT:
        return ScaleModal(
            modal_id,
            now_local,
            post_url=post_url,
            values=row.values if editing else values,
            delete_modal_id=delete_modal_id(kind, row.id) if editing else None,
        )
    buttons = [
        modal_secondary_button("Cancel", onclick=close_modal_js(modal_id)),
        modal_confirm_button(
            "Save",
            hx_post=post_url,
            hx_include="closest form",
            hx_target=f"#{error_id}",
            hx_swap="innerHTML",
            hx_disabled_elt="this",
        ),
    ]
    if editing:
        buttons.insert(
            0,
            Button(
                "Delete",
                type="button",
                cls=f"{_SMALL_BUTTON_CLS} text-danger mr-auto",
                onclick=f"{close_modal_js(modal_id)}{open_modal_js(delete_modal_id(kind, row.id))}",
            ),
        )
    return ModalLayer(
        P(KIND_TITLES[kind], cls="text-lg font-semibold"),
        Form(
            *_fields(kind, row.values if editing else values, now_local, suggestions),
            Div(id=error_id),
            Div(*buttons, cls="flex items-center justify-end gap-2"),
            cls="flex flex-col gap-3",
        ),
        modal_id=modal_id,
        card_cls="gap-3 max-h-[88vh] overflow-y-auto",
    )


def StudyLogDeleteModal(kind: StudyLogKind, row):
    return ConfirmActionModal(
        modal_id=delete_modal_id(kind, row.id),
        title=f"Delete {KIND_TITLES[kind].lower()}",
        question=f"Delete this {KIND_TITLES[kind].lower()} for good? {summary(row)}",
        yes_button=modal_confirm_button(
            "Delete", danger=True, hx_post=f"/log/{kind.value}/{row.id}/delete", hx_swap="none"
        ),
    )


def edit_modals(row, now_local: datetime, suggestions=None):
    """What GET /log/{kind}/{id}/edit puts in the slot: the edit pop-up and its
    delete confirmation; static/js/study_log.js opens the first."""
    kind = StudyLogKind(row.kind)
    return Div(
        StudyLogModal(kind, now_local, row=row, suggestions=suggestions),
        StudyLogDeleteModal(kind, row),
    )


def scale_edit(row, now_local: datetime):
    """What GET /log/weight/{id}/scale sends: the scale with `row` loaded, in
    place of the open one (frontend §9.20), and, into the new scale's slot, the
    confirmation of deleting it."""
    kind = StudyLogKind.WEIGHT
    return (
        ScaleLayer(
            edit_modal_id(kind, row.id),
            now_local,
            post_url=f"/log/{kind.value}/{row.id}/update",
            values=row.values,
            delete_modal_id=delete_modal_id(kind, row.id),
            shown=True,
        ),
        Div(StudyLogDeleteModal(kind, row), id=f"{new_modal_id(kind)}_delete_slot", hx_swap_oob="true"),
    )


def scale_new(now_local: datetime):
    """The new scale again, once a correction on it is closed."""
    return ScaleLayer(new_modal_id(StudyLogKind.WEIGHT), now_local, post_url=f"/log/{StudyLogKind.WEIGHT.value}")


# --- Rows ------------------------------------------------------------------------


def _hm(value: datetime) -> str:
    return to_local(value).strftime("%H:%M")


def _day_text(value: date) -> str:
    return value.strftime("%a %d %b")


def summary(row) -> str:
    """One line with what a log says."""
    kind = StudyLogKind(row.kind)
    v = row.values
    if kind is StudyLogKind.GLUCOMETER:
        reason = f" · {REASON_LABELS[v.reason].lower()}" if v.reason else ""
        return f"{v.glucose_mg_dl} mg/dL at {_hm(v.measured_at)}{reason}"
    if kind is StudyLogKind.DAILY:
        symptoms = " · symptoms" if v.symptoms else ""
        return f"Sleep {v.sleep_quality} · stress {v.stress} · mood {v.mood}{symptoms}"
    if kind is StudyLogKind.CONTEXT:
        stress = f" · stress {v.stress}" if v.stress is not None else ""
        return f"{kind_label(CONTEXT_LABELS, v.kind)} {_hm(v.started_at)}–{_hm(v.ended_at)}{stress}"
    if kind is StudyLogKind.PERIOD:
        end = _day_text(v.ended_on) if v.ended_on else "ongoing"
        return f"{kind_label(PERIOD_LABELS, v.kind)} · {_day_text(v.started_on)} – {end}"
    if kind is StudyLogKind.MEDICATION:
        dose = f" {v.dose}" if v.dose else ""
        return f"{v.name}{dose} at {_hm(v.taken_at)}"
    if kind is StudyLogKind.WEIGHT:
        return f"{v.weight_kg:g} kg at {_hm(v.measured_at)}"
    if kind is StudyLogKind.SENSOR:
        return f"{ARM_LABELS[v.arm]} at {_hm(v.changed_at)}"
    if kind is StudyLogKind.NOTE:
        text = v.body if len(v.body) <= 80 else v.body[:79] + "…"
        return f"{_hm(v.noted_at)} · {text}"
    return ""


def _row(row):
    kind = StudyLogKind(row.kind)
    return Button(
        Span(KIND_TITLES[kind], cls="text-[11px] font-semibold uppercase tracking-wide text-gray-500"),
        Span(summary(row), cls="text-sm text-gray-900 text-left break-words"),
        type="button",
        cls="web_container food_entry w-full flex flex-col items-start gap-0.5 cursor-pointer",
        data_skip_page_loading="true",
        hx_get=f"/log/{kind.value}/{row.id}/edit",
        hx_target=f"#{MODAL_SLOT_ID}",
        hx_swap="innerHTML",
    )


def _add_button(kind: StudyLogKind, *, primary: bool = False, hint=None):
    """Opens the pop-up of a new log."""
    return Button(
        Span(KIND_TITLES[kind]),
        hint if hint is not None else Span(_KIND_HINTS[kind], cls="text-[11px] text-gray-500 font-normal"),
        type="button",
        cls="web_button w-full py-3 text-sm font-medium flex flex-col items-center gap-1"
        + (" web_button_primary" if primary else ""),
        onclick=open_modal_js(new_modal_id(kind)),
    )


def sensor_hint(current_sensor, now_local: datetime):
    """How long the sensor worn now has left (the days of its brand, 15 without
    one, from when it was put on), in `warning` on its last day and in `danger`
    once it has ended."""
    if current_sensor is None:
        return Span("none logged", cls="text-[11px] text-gray-500 font-normal")
    timing = sensor_timing(to_local(current_sensor.row.values.changed_at), now_local, current_sensor.life_days)
    if timing.expired:
        return Span("ended · log the new one", cls="text-[11px] text-danger font-normal")
    if timing.days_left == 0:
        return Span(f"ends today at {timing.ends_at:%H:%M}", cls="text-[11px] text-warning font-normal")
    left = f"{timing.days_left} day{'' if timing.days_left == 1 else 's'} left"
    return Span(
        f"day {timing.days_in + 1} · {left}",
        cls="text-[11px] font-normal " + ("text-warning" if timing.days_left == 1 else "text-gray-500"),
    )


def _sensor_ring(left: int, life: int, tone: str):
    """A ring with the part of its life the sensor has left, and the days."""
    radius = 20
    length = 2 * 3.14159 * radius
    share = max(0.0, min(1.0, left / life)) if life else 0.0
    return Div(
        NotStr(
            f'<svg viewBox="0 0 48 48" class="sensor_ring_svg" aria-hidden="true">'
            f'<circle cx="24" cy="24" r="{radius}" class="sensor_ring_track"/>'
            f'<circle cx="24" cy="24" r="{radius}" class="sensor_ring_bar" '
            f'stroke-dasharray="{length * share:.1f} {length:.1f}" transform="rotate(-90 24 24)"/></svg>'
        ),
        Span(str(left), cls="sensor_ring_days"),
        cls=f"sensor_ring sensor_ring_{tone}",
    )


def SensorCard(current_sensor, now_local: datetime):
    """The menu's sensor row (frontend §9.23): a ring with the days left, the
    arm, the brand and when it ends, and `Change`, which opens the applicator.
    The row itself opens the list of sensor changes."""
    change = Button(
        "Change",
        type="button",
        cls="sensor_card_change",
        onclick="event.stopPropagation();" + open_modal_js(new_modal_id(StudyLogKind.SENSOR)),
    )
    # The row itself opens the sensor changes, fetched each time.
    opens = dict(
        role="button",
        tabindex="0",
        aria_label="Sensor changes",
        hx_get=SENSOR_HISTORY_URL,
        hx_target=f"#{SENSOR_HISTORY_LIST_ID}",
        hx_swap="innerHTML",
        hx_trigger="click, keydown[key=='Enter']",
        onclick=open_modal_js(SENSOR_HISTORY_MODAL_ID),
    )
    if current_sensor is None:
        return Div(
            _sensor_ring(0, 1, "muted"),
            Div(
                Span("Sensor", cls="web_section_label"),
                Span("No sensor logged", cls="sensor_card_title"),
                Span("Log the one you wear", cls="sensor_card_sub"),
                cls="sensor_card_text",
            ),
            change,
            cls="web_button sensor_card",
            **opens,
        )
    values = current_sensor.row.values
    timing = sensor_timing(to_local(values.changed_at), now_local, current_sensor.life_days)
    arm = ARM_LABELS[values.arm].lower()
    if timing.expired:
        title, tone, left = f"Ended · {arm}", "danger", 0
    elif timing.days_left == 0:
        title, tone, left = f"Ends today · {arm}", "warning", 0
    else:
        left = timing.days_left
        title = f"{left} day{'' if left == 1 else 's'} left · {arm}"
        tone = "warning" if left == 1 else "ink"
    brand = current_sensor.brand.name if current_sensor.brand else "Sensor"
    ends = f"ends {timing.ends_at:%a} {timing.ends_at.day} {timing.ends_at:%b %H:%M}"
    return Div(
        _sensor_ring(left, current_sensor.life_days, tone),
        Div(
            Span("Sensor", cls="web_section_label"),
            Span(title, cls="sensor_card_title"),
            Span(f"{brand} · {'ended' if timing.expired else ends}", cls="sensor_card_sub"),
            cls="sensor_card_text",
        ),
        change,
        cls="web_button sensor_card",
        **opens,
    )


SENSOR_HISTORY_URL = "/log/sensor/history"
SENSOR_HISTORY_MODAL_ID = "sensor_history_modal"
SENSOR_HISTORY_LIST_ID = "sensor_history_list"


def SensorHistoryModal():
    """The pop-up of the sensor changes, filled by GET /log/sensor/history."""
    return ModalLayer(
        P("Sensor changes", cls="text-lg font-semibold"),
        Div(id=SENSOR_HISTORY_LIST_ID, cls="flex flex-col gap-2 max-h-[60vh] overflow-y-auto"),
        modal_id=SENSOR_HISTORY_MODAL_ID,
        card_cls="gap-3",
    )


def sensor_history(rows, brands):
    """The last sensor changes, the latest first; one opens the applicator
    with it, to correct or delete it."""
    if not rows:
        return P("No sensor changes yet.", cls="text-sm text-muted text-center py-6")
    items = []
    for row in rows:
        values = row.values
        brand = brands.get(values.sensor_brand_id) if values.sensor_brand_id else None
        items.append(
            Button(
                Span(f"{to_local(values.changed_at):%a %-d %b · %H:%M}", cls="text-sm font-semibold text-ink"),
                Span(
                    f"{ARM_LABELS[values.arm]} · {brand.name if brand else 'no brand'}",
                    cls="text-xs text-muted",
                ),
                type="button",
                cls="web_container w-full flex flex-col items-start gap-0.5 px-4 py-3 text-left cursor-pointer",
                hx_get=f"/log/{StudyLogKind.SENSOR.value}/{row.id}/edit",
                hx_target=f"#{MODAL_SLOT_ID}",
                hx_swap="innerHTML",
                onclick=close_modal_js(SENSOR_HISTORY_MODAL_ID),
            )
        )
    return tuple(items)


def _modal_slot():
    """Where a log's pop-up to edit it comes; only its own swap opens it (a
    swap inside it, the pop-up's error, bubbles here too)."""
    return Div(
        id=MODAL_SLOT_ID,
        **{
            "hx-on::after-swap": (
                "if(event.target!==this)return;"
                "const m=this.querySelector('dialog [id]');if(m&&window.dbOpenModal){window.dbOpenModal(m.id);}"
            )
        },
    )


def _new_modals(now_local: datetime, suggestions, today_daily=None, kinds=tuple(StudyLogKind)):
    """One pop-up per kind to add a log. Today's
    check-in, once filled, opens with its answers: saving it again replaces it."""
    return [
        StudyLogModal(
            kind,
            now_local,
            suggestions=suggestions,
            values=today_daily.values if kind is StudyLogKind.DAILY and today_daily else None,
        )
        for kind in kinds
    ]


def _days(rows, now_local: datetime, empty: str = "Nothing logged in these days."):
    """`rows` grouped by local day, the latest first."""
    by_day: dict[date, list] = {}
    for row in rows:
        day = row.values.started_on if row.kind == StudyLogKind.PERIOD.value else to_local(row.at).date()
        if row.kind == StudyLogKind.DAILY.value:
            day = row.values.log_date
        by_day.setdefault(day, []).append(row)
    return [
        Div(
            P(_day_text(day) if day != now_local.date() else "Today", cls="web_section_label px-1"),
            *[_row(row) for row in day_rows],
            cls="flex flex-col gap-2",
        )
        for day, day_rows in sorted(by_day.items(), key=lambda item: item[0], reverse=True)
    ] or [P(empty, cls="text-sm text-gray-600")]


def study_log_body(rows, open_periods, now_local: datetime, suggestions=None, today_daily=None, current_sensor=None):
    """The page under its title: add buttons, open periods and the last days,
    grouped by local day. Repainted whole after a change."""
    days = _days(rows, now_local)
    open_block = (
        Div(
            P("Open periods", cls="web_section_label px-1"),
            *[_row(period) for period in open_periods],
            P("Close them when they end, so that no period stays open by mistake.", cls="text-xs text-gray-600 px-1"),
            cls="flex flex-col gap-2",
        )
        if open_periods
        else None
    )
    check_in_done = today_daily is not None
    return Div(
        Div(
            _add_button(StudyLogKind.GLUCOMETER, primary=True),
            Button(
                Span("Morning check-in" + (" ✓" if check_in_done else "")),
                Span("done today" if check_in_done else "sleep, stress, mood", cls="text-[11px] text-gray-500 font-normal"),
                type="button",
                cls="web_button w-full py-3 text-sm font-medium flex flex-col items-center gap-1"
                + ("" if check_in_done else " web_button_primary"),
                onclick=open_modal_js(new_modal_id(StudyLogKind.DAILY)),
            ),
            *[
                _add_button(kind, hint=sensor_hint(current_sensor, now_local) if kind is StudyLogKind.SENSOR else None)
                for kind in StudyLogKind
                if kind not in (StudyLogKind.GLUCOMETER, StudyLogKind.DAILY)
            ],
            cls="grid grid-cols-2 gap-3",
        ),
        open_block,
        *days,
        Div(*_new_modals(now_local, suggestions, today_daily)),
        Div(
            # Only its own swap opens the pop-up: a swap inside it (the
            # pop-up's error) bubbles here too.
            id=MODAL_SLOT_ID,
            **{
                "hx-on::after-swap": (
                    "if(event.target!==this)return;"
                    "const m=this.querySelector('dialog [id]');if(m&&window.dbOpenModal){window.dbOpenModal(m.id);}"
                )
            },
        ),
        cls="flex flex-col gap-5 w-full",
    )


def study_log_page(
    rows, open_periods, now_local: datetime, suggestions=None, today_daily=None, current_sensor=None, days: int = 7
):
    return Div(
        Div(
            Button("Back", type="button", cls="web_button self-start px-3 py-1.5 text-sm", onclick=back_js("/menu")),
            cls="w-full flex justify-start",
        ),
        H1("All logs", cls="text-xl font-bold"),
        P(f"What the app does not get from the sensor or the watch. Last {days} days.", cls="text-sm text-gray-600 text-center"),
        Div(
            study_log_body(rows, open_periods, now_local, suggestions, today_daily, current_sensor),
            data_study_log_refresh="/log/list",
            cls="w-full",
        ),
        cls="flex flex-col items-center gap-4 md:mt-7 lg:mt-7 mt-2 md:w-md lg:w-md w-xs w-full mx-auto pb-40",
        data_hide_cart="true",
        # Back to it from the readings page fetches it again instead of a
        # stale copy, so what changed there is in the list.
        hx_history="false",
    )


def glucometer_log_body(rows, now_local: datetime):
    """Under the title of the readings page: a new reading and the readings of
    the last days; a row opens the meter with it, to correct or delete it."""
    return Div(
        _add_button(StudyLogKind.GLUCOMETER, primary=True, hint=Span("new reading", cls="text-[11px] font-normal")),
        *_days(rows, now_local, empty="No readings in these days."),
        Div(*_new_modals(now_local, None, kinds=(StudyLogKind.GLUCOMETER,))),
        Div(
            # Only its own swap opens the pop-up: a swap inside it (the
            # pop-up's error) bubbles here too.
            id=MODAL_SLOT_ID,
            **{
                "hx-on::after-swap": (
                    "if(event.target!==this)return;"
                    "const m=this.querySelector('dialog [id]');if(m&&window.dbOpenModal){window.dbOpenModal(m.id);}"
                )
            },
        ),
        cls="flex flex-col gap-5 w-full",
    )


def glucometer_log_page(rows, now_local: datetime, days: int):
    """The readings page, behind the meter's ☰ (frontend §9.19)."""
    return Div(
        Div(
            Button("Back", type="button", cls="web_button self-start px-3 py-1.5 text-sm", onclick=back_js("/menu")),
            cls="w-full flex justify-start",
        ),
        H1("Glucometer readings", cls="text-xl font-bold"),
        P(f"Last {days} days. Tap one to correct or delete it.", cls="text-sm text-gray-600 text-center"),
        Div(
            glucometer_log_body(rows, now_local),
            data_study_log_refresh=f"{READINGS_URL}/list",
            cls="w-full",
        ),
        cls="flex flex-col items-center gap-4 md:mt-7 lg:mt-7 mt-2 md:w-md lg:w-md w-xs w-full mx-auto pb-40",
        data_hide_cart="true",
        data_glucometer_log="true",
        hx_history="false",
    )


def menu_study_block(now_local: datetime, today_daily=None, current_sensor=None, *, morning_check_in: bool = True):
    """The menu's `My day` block, at the top: the glucometer, the morning check-in,
    the sensor with the days it has left, the scale, and the way to the rest. From 6:00,
    while this morning's check-in is missing, it opens by itself once a day
    (static/js/study_log.js). With the check-in turned off (`morning_check_in`,
    frontend §9.18) it has no button, does not open and has no pop-up."""
    check_in_done = today_daily is not None
    auto = (
        {"data_check_in_auto": new_modal_id(StudyLogKind.DAILY), "data_check_in_day": now_local.date().isoformat()}
        if morning_check_in and check_in_due(now_local, check_in_done)
        else {}
    )
    small_cls = "web_button w-full py-2.5 text-sm font-medium flex flex-col items-center gap-0.5"
    glucometer = _add_button(StudyLogKind.GLUCOMETER, hint=Span("finger prick", cls="text-[11px] text-gray-500 font-normal"))
    if not morning_check_in:
        # Alone in its row, the meter takes the whole width.
        glucometer = Div(glucometer, cls="col-span-2")
    kinds = (StudyLogKind.GLUCOMETER, StudyLogKind.DAILY, StudyLogKind.SENSOR, StudyLogKind.WEIGHT)
    if not morning_check_in:
        kinds = tuple(kind for kind in kinds if kind is not StudyLogKind.DAILY)
    return (
        Div(
            P("My day", cls="web_section_label px-1"),
            Div(
                glucometer,
                Button(
                    Span("Check-in" + (" ✓" if check_in_done else "")),
                    Span("done today" if check_in_done else "this morning", cls="text-[11px] text-gray-500 font-normal"),
                    type="button",
                    cls="web_button w-full py-3 text-sm font-medium flex flex-col items-center gap-1",
                    onclick=open_modal_js(new_modal_id(StudyLogKind.DAILY)),
                )
                if morning_check_in
                else None,
                Button(
                    Span("Weight"),
                    Span("on the scale", cls="text-[11px] text-gray-500 font-normal"),
                    type="button",
                    cls=small_cls,
                    onclick=open_modal_js(new_modal_id(StudyLogKind.WEIGHT)),
                ),
                Button(
                    Span("All logs"),
                    Span("meds, periods, notes…", cls="text-[11px] text-gray-500 font-normal"),
                    type="button",
                    cls=small_cls,
                    **_page_link("/log"),
                ),
                cls="grid grid-cols-2 gap-3",
            ),
            SensorCard(current_sensor, now_local),
            data_menu_study="true",
            cls="web_container w-full p-4 flex flex-col gap-3",
            **auto,
        ),
        Div(
            *_new_modals(now_local, None, today_daily, kinds=kinds),
            SensorHistoryModal(),
            _modal_slot(),
        ),
    )


def form_error(message: str):
    return ModalFormError(message)
