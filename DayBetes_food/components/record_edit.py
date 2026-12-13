"""A record of the History opened in its own edit pop-up (frontend_conventions.md
§9.14): an injection, a glucometer reading or a sensor change. The row asks
for the pop-up and it lands in the page's slot, which opens it; after a save
static/js/history_days.js (`dbRepaintHistory`) closes it and repaints what
shows the record."""

from fasthtml.common import Div

from DayBetes_food.components.study_log import MODAL_SLOT_ID
from DayBetes_food.domain.constants import StudyLogKind

# The same slot as the log pages: one per page, and its pop-ups are the same.
RECORD_SLOT_ID = MODAL_SLOT_ID

# Marks a page whose records open their pop-up here, so a save repaints it.
HISTORY_RECORDS_ATTR = {"data_history_records": "true"}


def injection_edit_url(injection_id: int) -> str:
    return f"/settings/injections/{injection_id}/edit"


def log_edit_url(kind: StudyLogKind | str, log_id: int) -> str:
    value = kind.value if isinstance(kind, StudyLogKind) else kind
    return f"/log/{value}/{log_id}/edit"


def record_open_attrs(url: str) -> dict:
    """What a row needs to open the record's pop-up in the slot."""
    return {
        "hx_get": url,
        "hx_target": f"#{RECORD_SLOT_ID}",
        "hx_swap": "innerHTML",
        "data_skip_page_loading": "true",
    }


def RecordModalSlot():
    """Where the pop-up of a record comes. Only its own swap opens it: a swap
    inside it (the pop-up's error) bubbles here too. It opens once the swap has
    settled: the same pop-up asked for again keeps its ids, so htmx gives the
    new layer the old one's classes and, on settling, its own back, with
    `opacity-0`. Opened before that, it was left open but invisible, over the
    page, taking every tap."""
    return Div(
        id=RECORD_SLOT_ID,
        **{
            "hx-on::after-settle": (
                "if(event.target!==this)return;"
                "const m=this.querySelector('dialog [id]');if(m&&window.dbOpenModal){window.dbOpenModal(m.id);}"
            )
        },
    )
