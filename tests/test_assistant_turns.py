"""Messages answered in the background (code_conventions.md §8.12)."""

from datetime import datetime, timezone

from fasthtml.common import to_xml

from DayBetes_food.components.assistant.assistant_page import FailedTurnBlock, PendingTurnBlock
from DayBetes_food.domain.assistant import AssistantTurnRead
from DayBetes_food.domain.constants import AssistantTurnStatus


def _turn(status, **fields):
    values = dict(
        id=9,
        user_id=1,
        status=status,
        conversation_id=None,
        intake_event_id=None,
        meal_created=False,
        user_text="two eggs",
        photo_count=1,
        notices=(),
        error_message=None,
        created_at=datetime.now(timezone.utc),
        finished_at=None,
        seen_at=None,
    )
    values.update(fields)
    return AssistantTurnRead(**values)


def test_only_queued_and_running_are_pending():
    assert _turn(AssistantTurnStatus.QUEUED).pending
    assert _turn(AssistantTurnStatus.RUNNING).pending
    assert not _turn(AssistantTurnStatus.DONE).pending
    assert not _turn(AssistantTurnStatus.FAILED).pending


def test_a_pending_turn_asks_for_its_answer_every_second():
    html = to_xml(PendingTurnBlock(_turn(AssistantTurnStatus.RUNNING)))
    assert 'hx-get="/assistant/turn/9"' in html
    assert 'hx-trigger="every 1s"' in html
    assert 'hx-swap="outerHTML"' in html
    assert "two eggs" in html and "Photo" in html
    assert "Thinking" in html and '{"step": ""}' in html


def test_a_pending_turn_says_what_the_assistant_is_doing():
    import dataclasses

    from DayBetes_food.domain.assistant import turn_step_text

    turn = dataclasses.replace(_turn(AssistantTurnStatus.RUNNING), step="search_reference_foods")
    html = to_xml(PendingTurnBlock(turn))
    assert "Searching food databases" in html and '{"step": "search_reference_foods"}' in html
    assert turn_step_text("some_new_tool") == "Thinking"


def test_a_chat_title_is_one_short_clean_line():
    from DayBetes_food.domain.assistant import CHAT_TITLE_MAX_LENGTH, parse_chat_title

    assert parse_chat_title(' "Desayuno con avena."\n') == "Desayuno con avena"
    assert parse_chat_title("  ") is None
    long = parse_chat_title("palabra " * 20)
    assert len(long) <= CHAT_TITLE_MAX_LENGTH and long.endswith("…")


def test_a_failed_turn_gives_its_text_back_and_says_why():
    html = to_xml(FailedTurnBlock(_turn(AssistantTurnStatus.FAILED, error_message="Send it again.")))
    assert 'data-assistant-failed-text="two eggs"' in html
    assert "Send it again." in html
    assert "hx-get" not in html


def test_a_preload_lists_a_failed_turn_instead_of_marking_it_seen(monkeypatch):
    """code_conventions.md §9.2: a preload writes nothing; the page marks it once shown."""
    from DayBetes_food.routes import assistant_routes

    marked = []
    monkeypatch.setattr(assistant_routes, "mark_assistant_turn_seen", lambda c, u, t: marked.append(t))
    monkeypatch.setattr(assistant_routes, "get_pending_assistant_turn", lambda c, u: None)
    failed = _turn(AssistantTurnStatus.FAILED, conversation_id=4, error_message="x")

    deferred = []
    tail = assistant_routes._turn_tail(None, 1, 4, failed, deferred)
    assert len(tail) == 1 and deferred == [9] and marked == []

    tail = assistant_routes._turn_tail(None, 1, 4, failed)
    assert len(tail) == 1 and marked == [9]


def test_a_preloaded_page_carries_the_turns_to_mark_seen():
    from fasthtml.common import Div

    from DayBetes_food.components.assistant.assistant_page import AssistantPage

    html = to_xml(AssistantPage(None, [], None, [], Div(), mark_seen=(9, 12)))
    assert 'data-mark-seen="9,12"' in html
    assert "data-mark-seen" not in to_xml(AssistantPage(None, [], None, [], Div()))


def test_a_chat_is_named_once_after_its_first_answer(monkeypatch):
    from types import SimpleNamespace

    from DayBetes_food.errors import ExternalServiceError
    from DayBetes_food.services import assistant_turns

    saved, calls = [], []
    monkeypatch.setattr(assistant_turns, "conversation_needs_title", lambda c, u, cid: not saved)
    monkeypatch.setattr(assistant_turns, "set_conversation_title", lambda c, u, cid, t: saved.append((cid, t)))
    monkeypatch.setattr(assistant_turns, "create_title", lambda text, answer: calls.append(text) or '"Avena con plátano."')
    result = SimpleNamespace(conversation_id=4, turn=SimpleNamespace(user_text="avena y plátano", replies=["Añadido."]))

    assistant_turns._name_chat(None, 1, result, 9)
    assistant_turns._name_chat(None, 1, result, 10)
    assert saved == [(4, "Avena con plátano")] and len(calls) == 1

    # Photos alone wait for a message with words; a failed call leaves no title.
    saved.clear(), calls.clear()
    assistant_turns._name_chat(None, 1, SimpleNamespace(conversation_id=4, turn=SimpleNamespace(user_text=" ", replies=[])), 11)
    assert not calls

    def fail(text, answer):
        raise ExternalServiceError("assistant_timeout")

    monkeypatch.setattr(assistant_turns, "create_title", fail)
    assistant_turns._name_chat(None, 1, result, 12)
    assert not saved


def test_a_stopping_turn_says_so_and_polls_for_its_end():
    import dataclasses

    from DayBetes_food.components.assistant.assistant_page import pending_turn_key

    turn = dataclasses.replace(_turn(AssistantTurnStatus.RUNNING), step="add_food", stopping=True)
    html = to_xml(PendingTurnBlock(turn))
    assert "Stopping" in html and "db_typing_dot" not in html
    assert 'data-turn-pending="true"' in html
    assert pending_turn_key(turn) == "stopping:add_food"


def test_a_message_without_an_answer_is_marked_stopped():
    from DayBetes_food.components.assistant.assistant_page import TurnBlock
    from DayBetes_food.domain.assistant import TurnView

    stopped = to_xml(TurnBlock(TurnView("dos huevos", 0, [], [], [], []), 4))
    answered = to_xml(TurnBlock(TurnView("dos huevos", 0, ["Añadido."], [], [], []), 4))
    assert "Stopped" in stopped and "Stopped" not in answered


def test_the_chat_pill_shows_its_title_over_the_meal():
    from DayBetes_food.components.assistant.assistant_page import MealBar

    titled = to_xml(MealBar(None, [], without_meal=True, title="Tamaños de café"))
    plain = to_xml(MealBar(None, [], without_meal=True))
    assert "Tamaños de café" in titled and "No meal" in titled
    assert "Chats. Now: No meal" in plain


def _turn_route_client(monkeypatch, turn):
    """The assistant routes on an app of their own, with the session and the
    database replaced, to go through the route's real code."""
    from contextlib import contextmanager

    from fasthtml.common import FastHTML
    from starlette.testclient import TestClient

    from DayBetes_food.routes import assistant_routes

    @contextmanager
    def no_connection():
        yield None

    monkeypatch.setattr(assistant_routes, "get_current_user_id", lambda: 1)
    monkeypatch.setattr(assistant_routes, "get_connection", no_connection)
    monkeypatch.setattr(assistant_routes, "get_assistant_turn", lambda c, u, t: turn)
    monkeypatch.setattr(assistant_routes, "request_assistant_turn_stop", lambda c, u: turn.id)
    app = FastHTML()
    assistant_routes.setup_assistant_routes(app.route)
    return TestClient(app)


def test_the_turn_route_answers_a_new_step_and_204_for_the_same(monkeypatch):
    import dataclasses

    turn = dataclasses.replace(_turn(AssistantTurnStatus.RUNNING), step="search_my_foods")
    client = _turn_route_client(monkeypatch, turn)
    headers = {"HX-Request": "true"}
    changed = client.get("/assistant/turn/9", params={"step": ""}, headers=headers)
    assert changed.status_code == 200 and "Looking through your foods" in changed.text
    same = client.get("/assistant/turn/9", params={"step": "search_my_foods"}, headers=headers)
    assert same.status_code == 204


def test_the_stop_route_answers_the_stopping_block(monkeypatch):
    import dataclasses

    turn = dataclasses.replace(_turn(AssistantTurnStatus.RUNNING), stopping=True)
    client = _turn_route_client(monkeypatch, turn)
    response = client.post("/assistant/turn/stop", headers={"HX-Request": "true"})
    assert response.status_code == 200 and "Stopping" in response.text
