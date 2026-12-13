"""The welcome a new account sees first (frontend_conventions.md §9.28): DiaBot
says what DayBetes is and asks three questions, as in its chat. Each answer is a
glass card; tapping a chosen one again, or `Clear`, leaves it empty. Everything
can be changed later in Settings > Meals.

The page is rendered whole; static/js/welcome.js then plays it as a chat: each
`data-step` shows in turn, DiaBot's bubbles after its typing dots, and the next
question once the current one has an answer or is skipped. It also unticks and
moves DiaBot's face at the bottom as answers come."""

from fasthtml.common import H1, Button, Div, Form, Img, Input, Label, NotStr, P, Span, Template

from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.domain.constants import InsulinMethod, WelcomeLevel

WELCOME_ERROR_ID = "welcome_error"

# Small line drawings in the app's ink, on a wash of the page's own colours.
_ICONS = {
    "bolt": '<path d="M13 2 4.5 13.5H11L10 22l8.5-11.5H12L13 2z"/>',
    "plate": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/>',
    "list": '<rect x="5" y="3.5" width="14" height="17" rx="2.5"/><path d="M8.5 8.5h7M8.5 12h7M8.5 15.5h4.5"/>',
    "pen": '<path d="M6.5 20.5 3.5 17.5 14 7l3 3L6.5 20.5z"/><path d="m15.5 5.5 1.5-1.5 3 3-1.5 1.5M3.5 17.5 2 22l4.5-1.5"/>',
    "pump": '<rect x="3.5" y="6" width="11" height="13" rx="2.5"/><rect x="6" y="8.5" width="6" height="4" rx="1"/><path d="M14.5 13c3.5 0 6 1.5 6 5"/>',
    "no_drop": '<path d="M12 3s-6 7-6 11.5a6 6 0 0 0 12 0C18 10 12 3 12 3z"/><path d="M4 4l16 16"/>',
    "look": '<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 5.5 5.5"/>',
    "straight_in": '<path d="M12 3.5v11M7.5 10.5 12 15l4.5-4.5M4 19.5h16"/>',
}

LEVEL_CHOICES = (
    (WelcomeLevel.QUICK, "Quick", "What you ate, roughly. A tap per food, nothing to weigh.", "bolt", "bg-wash-sun"),
    (WelcomeLevel.MEALS_BASIC, "Meals, basic", "Each meal with its foods and amounts. Just the essentials.", "plate", "bg-wash-peach"),
    (WelcomeLevel.MEALS_FULL, "Meals, full", "Every detail: weighing, cooking, timing. For the curious.", "list", "bg-wash-green"),
)

INSULIN_CHOICES = (
    (InsulinMethod.PENS, "Pens", "Injections with insulin pens.", "pen", "bg-wash-blue"),
    (InsulinMethod.PUMP, "Pump", "A pump gives your doses.", "pump", "bg-wash-blue"),
    (InsulinMethod.NONE, "No insulin", "The app won't ask about doses.", "no_drop", "bg-control"),
)

REVIEW_CHOICES = (
    ("yes", "Let me check", "I see its values first and fix them if needed.", "look", "bg-wash-peach"),
    ("no", "Use it at once", "Straight into my foods. I can edit it later.", "straight_in", "bg-wash-green"),
)

_TICK_SVG = (
    '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="3" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>'
)


def _icon(name: str, wash: str):
    return Span(
        NotStr(
            '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" '
            f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_ICONS[name]}</svg>'
        ),
        cls=f"welcome_chip {wash}",
    )


def _choice(name: str, value: str, title: str, hint: str, icon: str, wash: str):
    return Label(
        Input(type="radio", name=name, value=value, cls="sr-only"),
        Span(
            _icon(icon, wash),
            Span(
                Span(title, cls="text-[15px] font-semibold text-stone-900"),
                Span(hint, cls="text-xs text-gray-600 leading-snug"),
                cls="flex flex-col gap-0.5 min-w-0 pr-5",
            ),
            Span(NotStr(_TICK_SVG), cls="welcome_tick"),
            cls="welcome_tile",
        ),
        cls="welcome_choice block",
    )


def _face(face: str):
    return Img(
        src=asset_busted(f"/images/diabot/diabot_{face}.svg"),
        alt="",
        aria_hidden="true",
        cls="welcome_face h-10 w-10 shrink-0 -mb-1",
    )


def _bubble(*children, cls: str = "", **attrs):
    """A bubble of DiaBot; each one is a step of the chat (static/js/welcome.js)."""
    return Div(
        *children,
        data_step="say",
        cls=f"web_container rounded-2xl rounded-bl-md px-3.5 py-2.5 text-sm text-gray-900 {cls}",
        **attrs,
    )


def _typing_bubble():
    """DiaBot is typing: the three dots of its chat (§9.11), copied in by
    static/js/welcome.js before each bubble."""
    return Template(
        Div(
            Span(Span(cls="db_typing_dot"), Span(cls="db_typing_dot"), Span(cls="db_typing_dot"),
                 cls="flex items-end gap-1 h-5 text-gray-500"),
            aria_hidden="true",
            cls="welcome_typing web_container rounded-2xl rounded-bl-md px-3.5 py-2.5",
        ),
        data_welcome_typing="true",
    )


def _say(face: str, *bubbles):
    """A turn of DiaBot: its face at the bottom left of its bubbles, as in its chat."""
    return Div(
        _face(face),
        Div(*bubbles, cls="flex-1 min-w-0 flex flex-col gap-1.5 items-start"),
        data_turn="true",
        cls="w-full flex items-end gap-2",
    )


def _question(number: int, title: str, name: str, choices, *, face: str = "normal", extra=()):
    return Div(
        _say(
            face,
            *extra,
            _bubble(
                Span(f"{number} of 3", cls="web_section_label block mb-0.5"),
                Span(title, cls="font-semibold text-[15px]"),
            ),
        ),
        Div(
            Div(
                *[_choice(name, getattr(value, "value", value), *rest) for value, *rest in choices],
                role="radiogroup",
                aria_label=title,
                cls=f"grid gap-2 {'md:grid-cols-3' if len(choices) == 3 else 'md:grid-cols-2'} md:pl-12",
            ),
            Div(
                Span("Tap a chosen card again to leave it empty.", cls="welcome_hint min-w-0 text-xs text-muted"),
                Button("Clear", type="button", data_welcome_clear=name, cls="welcome_clear"),
                # Only while the chat waits on this question: leaves it empty and goes on.
                Button("Skip this one", type="button", data_welcome_next=name, cls="welcome_skip_one"),
                cls="flex items-center gap-2 md:pl-12 min-h-5",
            ),
            data_step="choices",
            cls="w-full flex flex-col gap-2.5",
        ),
        data_question=name,
        cls="welcome_question w-full flex flex-col gap-2.5",
    )


def _review_example():
    """The question can sound like nonsense at first: DiaBot gives an example."""
    return _bubble(
        "Say you look for “banana” and pick one from a food table. ",
        Span("Checking", cls="font-semibold"),
        " shows you its values before it joins your foods. ",
        Span("Not checking", cls="font-semibold"),
        " puts it in your foods, and in your meal, straight away.",
    )


def _closing_turn():
    """DiaBot at the bottom: its face and its words follow how many questions
    have an answer (static/js/welcome.js sets `data-answered` on the form)."""
    return Div(
        Span(
            *(
                Img(src=asset_busted(f"/images/diabot/diabot_{face}.svg"), alt="", data_avatar_face=face, cls="db_avatar_face")
                for face in ("normal", "happy", "celebrating")
            ),
            data_avatar="normal",
            data_welcome_face="true",
            aria_hidden="true",
            cls="welcome_face db_avatar relative shrink-0 h-12 w-12 -mb-1",
        ),
        _bubble(
            Span("Answer what you like, or skip it all.", data_answered_text="none"),
            Span("Good. The rest can stay empty.", data_answered_text="some"),
            Span("All set. Let's go!", data_answered_text="all"),
            aria_live="polite",
        ),
        data_turn="true",
        cls="w-full flex items-end gap-2",
    )


def WelcomePage(username: str | None):
    hello = f"Hi {username}, I'm DiaBot." if username else "Hi, I'm DiaBot."
    return Div(
        Img(
            src=asset_busted("/images/ui/Logo_DayBetes.webp"),
            alt="DayBetes",
            cls="w-40 md:w-48 mt-[calc(env(safe-area-inset-top)+1rem)]",
        ),
        H1("Welcome to DayBetes", cls="sr-only"),
        _say(
            "hello",
            _bubble(hello, cls="font-semibold"),
            _bubble(
                "DayBetes puts what you eat next to your glucose, so you don't have to work out the patterns "
                "yourself. No scores, no telling off."
            ),
            _bubble("Three quick questions and it fits the way you live. Not sure? Leave it empty."),
        ),
        # A short tutorial or video will go here (frontend §9.28).
        Form(
            _question(1, "How much do you want to log?", "level", LEVEL_CHOICES),
            _question(2, "How do you take insulin?", "insulin_method", INSULIN_CHOICES),
            _question(
                3,
                "Check new foods before using them?",
                "food_review",
                REVIEW_CHOICES,
                face="thinking",
                extra=(_review_example(),),
            ),
            _closing_turn(),
            Div(id=WELCOME_ERROR_ID, cls="w-full -my-3"),
            Div(
                Button("Start", type="submit", cls="web_button web_button_primary w-full py-3 text-base font-semibold"),
                Button(
                    "Skip for now",
                    type="button",
                    cls="w-full py-1 text-sm font-medium text-muted underline underline-offset-2 cursor-pointer",
                    hx_post="/welcome/skip",
                    hx_target=f"#{WELCOME_ERROR_ID}",
                    hx_swap="innerHTML",
                ),
                P("You can change all of this later in Settings.", cls="text-xs text-muted text-center"),
                data_step="block",
                cls="w-full flex flex-col gap-2",
            ),
            data_welcome="true",
            data_answered="none",
            hx_post="/welcome",
            hx_target=f"#{WELCOME_ERROR_ID}",
            hx_swap="innerHTML",
            cls="w-full flex flex-col gap-8",
        ),
        _typing_bubble(),
        data_welcome_page="true",
        data_hide_cart="true",
        cls="w-full max-w-xl mx-auto px-4 flex flex-col items-center gap-6 pb-16",
    )
