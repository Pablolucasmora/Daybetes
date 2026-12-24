from fasthtml.common import *
from fastcore.xml import to_xml
from starlette.responses import HTMLResponse
from DayBetes_food.components.app_head import APP_HEAD_HTML
from DayBetes_food.components.menu.layout import FloatingIsland, Cart
from DayBetes_food.config import CSRF_COOKIE_NAME
from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.components.guide import GuideModal

# ============================================
# BASE COMPONENTS
# ============================================

def PageLoadingOverlay():
    return Div(
        Div(
            Div(
                cls="h-8 w-8 rounded-full",
                style="border:2px solid #d1d5db; border-top-color:#4b5563; animation: dbspin .8s linear infinite;",
            ),
            P("Loading...", cls="text-sm text-gray-700"),
            cls="bg-surface border border-line shadow-lg px-4 py-3 rounded-2xl flex items-center gap-3"
        ),
        id="page_loading_overlay",
        cls="""
            fixed inset-0 z-40
            flex items-center justify-center
            bg-page/35
            pointer-events-none opacity-0 invisible
            transition-opacity duration-200
        """
    )

def AppToast():
    """
    Single channel for the web's error notices (decision 2026-09-10, finding
    37 of audit/audit_intake_event.md).

    HTMX routes keep their semantic status (`422`/`404`/`409`, §3.2 and §3.6
    of error_conventions.md) and return an empty body —htmx does not swap on
    a `4xx`—, but they send along the code and the public message from the
    error catalog. `static/js/app_toast.js` paints them here, so an error is
    no longer invisible without any route having to rebuild its fragment
    (error_conventions.md §7: "never return an empty body for an error the
    user needs to see").
    """
    return Div(
        Div(
            id="app_toast_message",
            cls="text-sm md:text-base",
        ),
        id="app_toast",
        data_tone="error",
        role="status",
        aria_live="polite",
        cls="""
            fixed inset-x-0 bottom-24 z-[80]
            mx-auto w-[92vw] max-w-md
            web_container web_glass_floating px-4 py-3 rounded-2xl
            border border-red-200 bg-red-50 text-red-700
            opacity-0 invisible pointer-events-none
            transition-opacity duration-200
        """,
    )


def UndoBar():
    """The bar of `Undo` (frontend_conventions.md §9.17): what was just changed and
    the button. Outside #main_content, like the toast; static/js/undo.js shows
    it on `undoAvailable` and hides it when the page changes."""
    return Div(
        Span(id="undo_bar_label", cls="min-w-0 truncate text-sm text-gray-900"),
        Button(
            "Undo",
            type="button",
            id="undo_bar_button",
            data_skip_page_loading="true",
            cls="shrink-0 text-sm font-semibold text-ink underline underline-offset-2 cursor-pointer",
        ),
        id="undo_bar",
        role="status",
        aria_live="polite",
        cls="""
            fixed inset-x-0 bottom-32 z-[79]
            mx-auto w-[92vw] max-w-md
            web_container web_glass_floating px-4 py-3 rounded-2xl
            flex items-center justify-between gap-3
            opacity-0 invisible pointer-events-none
            transition-opacity duration-200
        """,
    )


def _clean_fragment(fragment):
    if fragment is None or isinstance(fragment, bool):
        return None
    if isinstance(fragment, tuple):
        cleaned = tuple(item for item in (_clean_fragment(x) for x in fragment) if item is not None)
        return cleaned
    if isinstance(fragment, list):
        cleaned = [item for item in (_clean_fragment(x) for x in fragment) if item is not None]
        return cleaned
    return fragment

def _safe_fragment_to_html(fragment) -> str:
    fragment = _clean_fragment(fragment)
    if fragment is None:
        return ""
    try:
        return str(to_xml(fragment))
    except TypeError:
        if isinstance(fragment, tuple):
            cleaned = tuple(item for item in fragment if not isinstance(item, bool))
            return str(to_xml(cleaned))
        raise

def render_fragment(fragment, status_code: int = 200):
    return HTMLResponse(_safe_fragment_to_html(fragment), status_code=status_code)

def _base_html_shell(content_html: str) -> str:
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    {APP_HEAD_HTML}
    <meta name="description" content="DayBetes Food: plan meals, track ingredients, and manage macros for diabetes nutrition.">
    <title>DayBetes</title>
    <link rel="icon" type="image/svg+xml" href="/images/ui/favicon.svg?v=2">
    <link rel="stylesheet" href="{asset_busted("/css/output.css")}">
    <meta name="csrf-cookie-name" content="{CSRF_COOKIE_NAME}">
    <script src="/js/vendor/htmx-2.0.7.min.js" defer></script>
    <script src="/js/vendor/htmx-ext-preload-2.1.2.min.js" defer></script>
    <script src="{asset_busted("/js/preload.js")}" defer></script>
    <script src="{asset_busted("/js/csrf.js")}" defer></script>
    <script src="{asset_busted("/js/page_loading.js")}" defer></script>
    <script src="{asset_busted("/js/app_toast.js")}" defer></script>
    <script src="{asset_busted("/js/undo.js")}" defer></script>
    <script src="{asset_busted("/js/island_indicator.js")}" defer></script>
    <script src="{asset_busted("/js/browser_tweaks.js")}" defer></script>
    <script src="{asset_busted("/js/timezone.js")}" defer></script>
    <script src="{asset_busted("/js/dropdown_layer.js")}" defer></script>
    <script src="{asset_busted("/js/modal.js")}" defer></script>
    <script src="{asset_busted("/js/navigation.js")}" defer></script>
    <script src="{asset_busted("/js/entry_motion.js")}" defer></script>
    <script src="{asset_busted("/js/cart_button.js")}" defer></script>
    <script src="{asset_busted("/js/page_cache.js")}" defer></script>
    <script src="{asset_busted("/js/history_days.js")}" defer></script>
    <script src="{asset_busted("/js/swipe_nav.js")}" defer></script>
    <script src="{asset_busted("/js/food_quick_create.js")}" defer></script>
    <script src="{asset_busted("/js/amount_unit.js")}" defer></script>
    <script src="{asset_busted("/js/rescue.js")}" defer></script>
    <script src="{asset_busted("/js/food_actions.js")}" defer></script>
    <script src="{asset_busted("/js/fridge.js")}" defer></script>
    <script src="{asset_busted("/js/meal_selector.js")}" defer></script>
    <script src="{asset_busted("/js/insulin_pens.js")}" defer></script>
    <script src="{asset_busted("/js/dose_pen.js")}" defer></script>
    <script src="{asset_busted("/js/study_log.js")}" defer></script>
    <script src="{asset_busted("/js/glucometer.js")}" defer></script>
    <script src="{asset_busted("/js/scale.js")}" defer></script>
    <script src="{asset_busted("/js/alarm_clock.js")}" defer></script>
    <script src="{asset_busted("/js/applicator.js")}" defer></script>
    <script src="{asset_busted("/js/glucose_chart.js")}" defer></script>
    <script src="{asset_busted("/js/weight_chart.js")}" defer></script>
    <script src="{asset_busted("/js/form_drafts.js")}" defer></script>
    <script src="{asset_busted("/js/preparation_confirm.js")}" defer></script>
    <script src="{asset_busted("/js/guide.js")}" defer></script>
    <script src="{asset_busted("/js/cart_eaten.js")}" defer></script>
    <script src="{asset_busted("/js/assistant.js")}" defer></script>
    <script src="{asset_busted("/js/welcome.js")}" defer></script>
    <style>
      html {{
        background-color: var(--color-page);
        scrollbar-gutter: stable;
      }}
      body {{
        background-color: transparent;
      }}
      @keyframes dbspin {{
        to {{ transform: rotate(360deg); }}
      }}
    </style>
  </head>
  <body hx-ext="preload">
    {content_html}
  </body>
</html>"""

def render_page(request, content, show_cart=True):
    """A page with the common structure around `content`, already built by the
    route: this helper never reads the database (code_conventions.md §1.4). An
    htmx request gets the content alone."""
    if request.headers.get("HX-Request") == "true":
        return render_fragment(content)

    page_fragment = Div(
        Main(
            content,
            id="main_content",
            # The history snapshot and a restore that misses the cache
            # both use this element, so a page comes back as the same
            # fragment the routes return to htmx (navigation.js).
            hx_history_elt="true",
            # A page loaded whole (a reload): DiaBot does not rise in, as it
            # opens at its last turn (input.css, frontend §10). Dropped at the
            # first swap (navigation.js).
            data_first_load="true",
            style="transition: opacity 220ms ease;",
        ),
        FloatingIsland(),
        Cart(display=show_cart),
        # Asks once per page load whether the cart button shows at all (the
        # quick mode, frontend §9.27); again when the mode changes.
        Div(
            hx_get="/cart/visibility",
            hx_trigger="load, loggingModeChanged from:body",
            hx_swap="none",
            data_skip_page_loading="true",
            hidden=True,
        ),
        PageLoadingOverlay(),
        AppToast(),
        UndoBar(),
        # Outside #main_content, so a page swap never removes it (frontend §9.12).
        GuideModal(),
        # A page swiped off to one side never makes the document wider (frontend
        # §13): a phone's browser would zoom out to fit it. `clip` makes no scroll
        # container, so sticky bars keep working; fixed children are not clipped.
        cls="overflow-x-clip",
    )
    return HTMLResponse(_base_html_shell(_safe_fragment_to_html(page_fragment)))
