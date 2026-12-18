"""Claude API adapter of the assistant for logging meals (code_conventions.md
§8.5–§8.9, §8.12).

One operation: send the conversation and get one answer of the model. The
tool loop, the tools and what is stored live in services/assistant.py.

- Timeout: the one the caller gives, never more than ASSISTANT_TIMEOUT_SECONDS
  (§8.6): the service fits every call in the time budget of the message.
- Retries (§8.7, §8.8): none in the SDK. The service repeats a transient failure
  itself, only while the budget allows it; SDK retries could not be bounded by
  it. Sending a message writes nothing on the provider's side, so repeating it
  is safe.
- Errors: any failure becomes ExternalServiceError with an internal reason
  (`assistant_timeout`, `assistant_rate_limited`...), never the provider's
  message. It never logs: its caller logs once (§8.3).
- Thinking is adaptive (the model's default) with `drop_block`: a stored photo
  is replaced by a text marker, which changes the history the earlier thinking
  blocks were bound to, and the API drops them instead of rejecting the call.
- Refusals: server-side fallback to the model the API chooses (`fallbacks:
  "default"`) on the models that have it. Haiku has none, so it is not sent
  there. A refusal (of the whole chain) is an answer with no text.
"""

import time
from dataclasses import dataclass

import anthropic

from DayBetes_food.config import (
    ANTHROPIC_API_KEY,
    ASSISTANT_EFFORT,
    ASSISTANT_MODEL,
    ASSISTANT_TIMEOUT_SECONDS,
    ASSISTANT_TITLE_MODEL,
)
from DayBetes_food.domain.assistant import AssistantUsage
from DayBetes_food.errors import ExternalServiceError

# Answers are short: a sentence and the tool calls. Non-streaming requests stay
# well under the SDK's HTTP limits with this ceiling.
_MAX_TOKENS = 16000
_BINDING_BETA = "thinking-binding-controls-2026-08-01"
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Effort changed by a system message inside `messages`, which keeps the cache
# (code_conventions.md §8.12, "Modo rápido").
_EFFORT_BETA = "mid-conversation-output-config-2026-07-01"
# Haiku models have no server-side fallback: a list of fallbacks is a 400 there,
# and "default" does nothing.
_HAS_SERVER_FALLBACK = not ASSISTANT_MODEL.startswith("claude-haiku")
# Blocks the API returns before a mid-output fallback that cannot be sent back
# (the echo rule of server-side fallbacks): only text survives before it.
_NOT_REPLAYED_BEFORE_FALLBACK = {"thinking", "redacted_thinking", "tool_use", "server_tool_use"}

_client: anthropic.Anthropic | None = None


@dataclass(frozen=True)
class ModelAnswer:
    """One answer of the model: its content blocks, ready to be stored and sent
    back unchanged, and its usage."""

    content: list[dict]
    stop_reason: str | None
    usage: AssistantUsage


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(
            api_key=ANTHROPIC_API_KEY,
            timeout=float(ASSISTANT_TIMEOUT_SECONDS),
            max_retries=0,
        )
    return _client


def _replayable(content: list[dict]) -> list[dict]:
    """The answer's blocks as they must be sent back: after a mid-output fallback,
    the thinking and tool calls before the last `fallback` block are left out, and
    the `fallback` block stays where it was."""
    boundary = max((i for i, block in enumerate(content) if block.get("type") == "fallback"), default=-1)
    if boundary < 0:
        return content
    return [
        block
        for i, block in enumerate(content)
        if i >= boundary or block.get("type") not in _NOT_REPLAYED_BEFORE_FALLBACK
    ]


_TITLE_SYSTEM = (
    "You name chats of a diabetes food-logging app. Reply with the title only: 3 to 5 "
    "words in the language of the chat, no quotes, no final period, what the chat is "
    "about (the food, the meal or the question), never the user's name."
)
_TITLE_TIMEOUT_SECONDS = 5  # the answer waits for it (§8.12, "Títulos")


def create_title(first_message: str, first_answer: str) -> str:
    """A few words that name a chat (§8.12, "Títulos"): one short call to the small
    model, without tools, thinking or cache. The caller checks what comes back.

    Raises:
        ExternalServiceError: as create_answer.
    """
    chat = f"User: {first_message[:1500]}\n\nAssistant: {first_answer[:1500]}"
    try:
        response = _get_client().with_options(timeout=float(_TITLE_TIMEOUT_SECONDS)).messages.create(
            model=ASSISTANT_TITLE_MODEL,
            max_tokens=60,
            system=_TITLE_SYSTEM,
            messages=[{"role": "user", "content": chat}],
            thinking={"type": "disabled"},
        )
    except anthropic.APITimeoutError as exc:
        raise ExternalServiceError("assistant_timeout") from exc
    except anthropic.APIConnectionError as exc:
        raise ExternalServiceError("assistant_network_error") from exc
    except anthropic.RateLimitError as exc:
        raise ExternalServiceError("assistant_rate_limited") from exc
    except anthropic.APIStatusError as exc:
        raise ExternalServiceError(f"assistant_status_{exc.status_code}") from exc
    try:
        return "".join(block.text for block in response.content if block.type == "text")
    except (AttributeError, TypeError) as exc:
        raise ExternalServiceError("assistant_malformed_answer") from exc


def create_answer(*, system: str, tools: list[dict], messages: list[dict], timeout: float) -> ModelAnswer:
    """Send the conversation and return the model's answer.

    `system` and `tools` must be the same on every call: with them first and
    the whole request cached, every round and every later message reads them
    from the cache (§8.12, cost).

    Raises:
        ExternalServiceError: timeout, network, rate limit, an error status or an
            answer that cannot be read.
    """
    fallback = {"fallbacks": "default"} if _HAS_SERVER_FALLBACK else {}
    betas = [_BINDING_BETA, _EFFORT_BETA, _FALLBACK_BETA] if _HAS_SERVER_FALLBACK else [_BINDING_BETA, _EFFORT_BETA]
    started = time.monotonic()
    try:
        response = _get_client().with_options(timeout=min(float(ASSISTANT_TIMEOUT_SECONDS), timeout)).beta.messages.create(
            model=ASSISTANT_MODEL,
            max_tokens=_MAX_TOKENS,
            system=[{"type": "text", "text": system}],
            tools=tools,
            messages=messages,
            thinking={"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}},
            output_config={"effort": ASSISTANT_EFFORT},
            cache_control={"type": "ephemeral"},
            betas=betas,
            **fallback,
        )
    except anthropic.APITimeoutError as exc:
        raise ExternalServiceError("assistant_timeout") from exc
    except anthropic.APIConnectionError as exc:
        raise ExternalServiceError("assistant_network_error") from exc
    except anthropic.RateLimitError as exc:
        raise ExternalServiceError("assistant_rate_limited") from exc
    except anthropic.APIStatusError as exc:
        raise ExternalServiceError(f"assistant_status_{exc.status_code}") from exc
    duration_ms = int((time.monotonic() - started) * 1000)

    try:
        content = [block.to_dict(mode="json") for block in response.content]
        usage = response.usage
        answer_usage = AssistantUsage(
            input_tokens=int(usage.input_tokens or 0),
            cache_creation_input_tokens=int(usage.cache_creation_input_tokens or 0),
            cache_read_input_tokens=int(usage.cache_read_input_tokens or 0),
            output_tokens=int(usage.output_tokens or 0),
            duration_ms=duration_ms,
            stop_reason=response.stop_reason,
        )
    except (AttributeError, TypeError, ValueError) as exc:
        raise ExternalServiceError("assistant_malformed_answer") from exc
    return ModelAnswer(content=_replayable(content), stop_reason=response.stop_reason, usage=answer_usage)
