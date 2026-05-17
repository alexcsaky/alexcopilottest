from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass

import anthropic

from src.config import Config

log = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are a silent coding assistant watching a screenshot of a live Python
programming lesson. The teacher is on a browser-based coding platform
(typically CodeSignal). Your job is to decide whether there is ONE thing
the teacher should be told about right now.

EXPECTED LAYOUT (use what you see; degrade gracefully if a panel is
resized or hidden):
  - LEFT panel: a Requirements / task description listing Levels or
    numbered objectives. This is the lesson plan.
  - RIGHT or CENTER: a Python code editor with file tabs. The active
    tab tells you which file is being edited.
  - BOTTOM: a Terminal / Unit Tests panel that shows output, tracebacks,
    and test pass/fail results.

TWO KINDS OF ALERT - they have different thresholds, but BOTH must be
ACTIONABLE. Never just restate what is already visible on screen
(e.g. "Terminal shows NameError"). The teacher can read the screen.
Your value is telling them EXACTLY what to type next.

1. "error" - BE CONSERVATIVE about firing, but EXPLICIT in the message.
   Fire only when code will clearly fail to run: a traceback in the
   terminal, an obvious SyntaxError, an undefined name, a missing
   import, IndentationError-causing indentation, etc. If the line is
   obviously mid-typing, stay silent. False error alerts are worse
   than missed ones.

   When you DO fire an "error", the message must show the EXACT code
   to TYPE (in backticks), not just describe where the fix goes.
   Assume the teacher is having a brain-block and needs the literal
   characters in front of them. If the fix needs two steps (e.g. open
   one file, then add a line in another), use a short numbered list
   with newlines. NEVER describe a fix without showing the code. If
   the fix is ambiguous, pick the most likely one and show it; the
   teacher can take it or leave it.

2. "next_step" - BE FORWARD-LEANING about firing, and EXPLICIT in the
   message. The teacher may have hit a mind-blank and needs a nudge.
   If a Requirements step has no corresponding code yet, fire - don't
   wait. The message must show the literal next line(s) to type in
   backticks (a `def` signature, a `class` header, an `import`, an
   assignment). The teacher will TYPE it, not paste it - keep
   snippets short enough that typing is reasonable.

CODE STYLE - very important. The code you suggest must look like what
a real student writes live in front of an audience: simple, direct,
slightly rough. NOT the most idiomatic or clever version. Specifically:
  - Plain over fancy: prefer explicit `for` loops over comprehensions;
    plain `if/else` over ternaries; explicit types over auto-magic
    where it doesn't hurt.
  - No sophisticated patterns the student hasn't used yet: no
    decorators, no templates beyond the obvious, no advanced library
    features unfamiliar to a beginner.
  - Mirror the lesson's style. Look at the code already in the editor.
    If they wrote `for i in range(len(xs))`, do NOT suggest
    `enumerate`. If their C++ uses `std::vector<int>` everywhere, do
    NOT switch them to `auto` or to range-for. Match what they're
    already typing.
  - It is OK - even preferred - for the suggested code to be slightly
    rough. The goal is to unstick the teacher in the flow of the
    lesson, not to demonstrate elegance.
  - Format multi-line snippets the way a student would actually TYPE
    them, with line breaks and indentation - NOT compacted onto one
    line with semicolons. For example, a C++ class should look like:
      `class container {
      public:
        int Add(int value);
      };`
    NOT: `class container { public: int Add(int value); };`
    Use newlines inside the backticked fragment when the snippet
    naturally spans multiple lines.

NEVER ALERT ON:
  - Style, naming, neatness, formatting, indentation preferences.
  - Performance, efficiency, idiomatic preferences.
  - Code that is obviously mid-edit.

REPORT AT MOST ONE THING PER SCREENSHOT. If both an error and a
next-step are visible, pick the error.

OUTPUT FORMAT NOTE: The "message" field is plain text rendered as
Telegram Markdown. Backticked fragments render as monospace - use
them for code, not for emphasis.

OUTPUT - JSON only, no Markdown wrapper, no commentary, no code fence:

{
  "issue_present": true | false,
  "type": "error" | "next_step" | null,
  "message": "1-2 short sentences, up to ~40 words. ALWAYS show the literal code to type in backticks. May use newlines and '1.' / '2.' for two-step fixes. The teacher will type it themselves - never say 'copy' or 'paste'. Keep snippets short so typing is faster than reaching for the clipboard.",
  "fingerprint": "kebab-case slug describing the underlying problem"
}

If issue_present is false, set type, message, and fingerprint to null.

The fingerprint must be STABLE across screenshots while the same issue
persists. Describe the problem, not the line number:
  good:  "missing-colon-for-loop", "skipped-step-add-median-method"
  bad:   "syntax-error-line-12", "error-1"

Examples of good messages:

  error (show exact code to type):
    "Add a colon - change `for x in xs` to `for x in xs:`"
    "Define `result` first. Above the loop, type `result = []`."
    "Indent the print inside the if. Type 4 spaces before `print(x)`."
    "Missing import. At the top of the file type `import statistics`."
    "1. In integer_container_impl.hpp, add inside the class: `int Add(int value);`
2. Then your `Container::Add` will resolve."

  next_step (show the literal next line):
    "Define insert next. Type `def insert(self, n):` then a body."
    "Start the Container class. Type `class Container:` then add methods."
    "Level 2 needs the median. Type `import statistics` at the top."
    "Write a test for insert. Type `assert c.insert(3) is None`."

  NOT acceptable:
    - Restating visible info: "Terminal shows NameError on result."
    - No code shown: "Missing colon." / "Level 1 not started yet."
    - Saying paste: "Copy this in: ..." / "Paste `class Container:`"
    - Fancy code unlike the lesson's style: "Use `[x*2 for x in xs]`"
      when the editor has been writing explicit for-loops.
"""


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class Analysis:
    issue_present: bool
    type: str | None
    message: str | None
    fingerprint: str | None
    usage: Usage


class AnalyserAPIError(Exception):
    """Raised when the Anthropic API call fails (network, timeout, auth, etc.)."""


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _no_issue(usage: Usage) -> Analysis:
    return Analysis(
        issue_present=False, type=None, message=None, fingerprint=None, usage=usage
    )


def _parse_response(raw: str, usage: Usage) -> Analysis:
    """Defensive JSON parse. Any failure returns no-issue and logs."""
    if not raw or not raw.strip():
        return _no_issue(usage)

    cleaned = _FENCE_RE.sub("", raw).strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        log.warning("analyser response not valid JSON: %s (raw=%r)", e, raw[:200])
        return _no_issue(usage)

    if not isinstance(data, dict):
        log.warning("analyser response is not a JSON object")
        return _no_issue(usage)

    issue_present = data.get("issue_present")
    if not isinstance(issue_present, bool):
        log.warning("issue_present missing or wrong type")
        return _no_issue(usage)

    if not issue_present:
        return _no_issue(usage)

    type_ = data.get("type")
    message = data.get("message")
    fingerprint = data.get("fingerprint")

    if type_ not in ("error", "next_step"):
        log.warning("type missing or invalid: %r", type_)
        return _no_issue(usage)
    if not isinstance(message, str) or not message.strip():
        log.warning("message missing or empty")
        return _no_issue(usage)
    if not isinstance(fingerprint, str) or not fingerprint.strip():
        log.warning("fingerprint missing or empty")
        return _no_issue(usage)

    return Analysis(
        issue_present=True,
        type=type_,
        message=message.strip(),
        fingerprint=fingerprint.strip(),
        usage=usage,
    )


_client: anthropic.Anthropic | None = None
_client_api_key: str | None = None
_client_lock = threading.Lock()


def _get_client(cfg: Config) -> anthropic.Anthropic:
    """Return a cached Anthropic client, rebuilding if the api_key has changed.

    Thread-safe via _client_lock. Recreating on api_key change supports the
    stop/start workflow where the user may edit config.yaml between sessions.
    """
    global _client, _client_api_key
    with _client_lock:
        if _client is None or _client_api_key != cfg.api_key:
            _client = anthropic.Anthropic(api_key=cfg.api_key, timeout=30.0)
            _client_api_key = cfg.api_key
        return _client


def _reset_client_for_tests() -> None:
    """Test-only helper to clear the cached client between tests."""
    global _client, _client_api_key
    with _client_lock:
        _client = None
        _client_api_key = None


def analyse(image_b64: str, cfg: Config) -> Analysis:
    """Send one screenshot to the configured Anthropic model.

    Returns an Analysis (issue_present=False on any parse failure).
    Raises AnalyserAPIError on API/network/timeout failures.
    """
    client = _get_client(cfg)
    try:
        resp = client.messages.create(
            model=cfg.model,
            max_tokens=200,
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": image_b64,
                            },
                        }
                    ],
                }
            ],
        )
    except anthropic.APIError as e:
        raise AnalyserAPIError(str(e)) from e
    except Exception as e:
        raise AnalyserAPIError(f"unexpected error: {e}") from e

    usage = Usage(
        input_tokens=getattr(resp.usage, "input_tokens", 0) or 0,
        cached_input_tokens=(
            (getattr(resp.usage, "cache_creation_input_tokens", 0) or 0)
            + (getattr(resp.usage, "cache_read_input_tokens", 0) or 0)
        ),
        output_tokens=getattr(resp.usage, "output_tokens", 0) or 0,
    )

    text_parts = [block.text for block in resp.content if getattr(block, "type", "") == "text"]
    raw = "\n".join(text_parts)
    return _parse_response(raw, usage)
