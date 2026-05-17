# Screen Coach — Design (v1)

**Date:** 2026-05-17
**Status:** Approved for implementation
**Source brief:** `Spec.txt` (build spec — unchanged; this doc layers on the decisions and refinements made during brainstorming)

---

## 1. Purpose (short)

A stealth Windows tray app that watches a live Python lesson on a browser-based coding platform (CodeSignal), takes a screenshot every 90 seconds, asks Claude Opus 4.7 whether anything is going wrong or whether the teacher needs a nudge toward the next step, and pushes a short, actionable Telegram message to the teacher's phone. Nothing the tool produces ever appears on the shared desktop.

For full purpose, goals/non-goals, and operational notes, see `Spec.txt` §1–§3 and §10. This document focuses on decisions, architecture, and implementation guidance.

---

## 2. Decisions made in brainstorming

| Area | Decision | Reasoning |
|---|---|---|
| **LLM model** | Claude Opus 4.7 (via Anthropic SDK), with `cache_control: ephemeral` on the system prompt | Best judgement quality. Cost ~$2–$3 per 90-minute lesson with caching — well under the £15 ceiling. Provider-swappable via `analyser.py` if a cheaper model proves good enough later. |
| **Editor platform** | CodeSignal-tuned prompt with graceful degradation | The sample screenshot confirms CodeSignal is the primary platform, which has a fixed layout (Requirements left, file tree, editor right, terminal bottom). The prompt names these regions explicitly but is instructed to degrade gracefully if a panel is resized or hidden. |
| **Language** | Python only | The teacher teaches Python. The sample C++ screenshot was layout reference only. The prompt is Python-tuned (colons, indentation, common error types). |
| **Stealth control** | Tray icon with a neutral blend-in icon, documented as "drag into the overflow tray once" | The whole desktop is shared during Meet — the system tray IS visible. A small neutral icon in the overflow tray is invisible in practice. Menu is never opened mid-lesson. |
| **Cadence** | 90 seconds (unchanged from spec) | Matches the teacher's stated preference and the "by the way" alert style. Opus latency ~5–15s means alert lands ≤105s after the screenshot moment. |
| **Alert tone** | Bifurcated by type: conservative on `error`, forward-leaning on `next_step`. Both must be ACTIONABLE — never restate visible information. | False error alerts are embarrassing on a live stream; missed nudges when stuck are unhelpful. The fix is to apply the conservatism unevenly. |
| **Code fragments in messages** | Allowed — one short fragment in backticks per message, rendered as Telegram Markdown monospace | The teacher specifically wants "a code snippet I need to add" when nudged. Backticks render cleanly on Telegram with `parse_mode=Markdown`. |
| **Architecture shape** | Single Python process: tray (main thread) + timed loop (worker thread). State only in `alerts.py`. | Matches the spec. Alternative architectures (split daemon, Windows service) add complexity without benefit at this scale. |
| **Alert manager design** | Pure functional: `decide(analysis, state, now) → Decision` + explicit `apply(state, update_fn)` step. Telegram send sits BETWEEN decide and apply. | If Telegram fails, state is not mutated, so the issue stays "new" and we retry next cycle. Trivially unit-testable. |
| **Fingerprint robustness** | Alert manager normalizes the model's fingerprint (lowercase, strip trailing punctuation, collapse whitespace) before keying state. | Cheap defensive layer against the model returning slightly different fingerprint variants for the same issue. |
| **Cost tracking** | Anthropic SDK returns `usage` on every response. `analyser.py` returns it on `Analysis`. A `CostMeter` accumulates per session and applies a hardcoded Opus 4.7 rate table. | Status menu shows running cost. Within ±10% of actual invoice. |
| **Logging** | `RotatingFileHandler` to `%LOCALAPPDATA%\ScreenCoach\logs\screen-coach.log`, 1 MB × 3 files. No console output (windowless app). | Standard Python idiom; survives a windowless app. |
| **First-cycle / lock-screen** | Loop just runs. Model returns `issue_present=false` on placeholder code or lock screens. No special-case logic. | YAGNI auto-detection; explicit pause from the tray is cleaner. |
| **Test alert** | Synthetic Telegram message only, no model call | Cheap, deterministic, and what the spec implies. |

---

## 3. Architecture

```
   tray (pystray)                ┌─── analyser.py ────┐
       │ start/stop/test/status
       ▼
   main.py ─── timed loop on worker thread ───┐
       ▲                                       │
       │ status / cost                         ▼ each cycle:
       │ updates                       ┌── capture.py ───────────┐
       │                               │  mss + Pillow downscale │
       │                               │  JPEG encode → base64   │
       │                               └────────────┬────────────┘
       │                                            │ image_b64
       │                                            ▼
       │                               ┌── analyser.py ──────────┐
       │                               │  anthropic SDK          │
       │                               │  claude-opus-4-7        │
       │                               │  cached system prompt   │
       │                               │  + image                │
       │                               └────────────┬────────────┘
       │                                            │ Analysis{issue_present,
       │                                            │   type, message,
       │                                            │   fingerprint, usage}
       │                                            ▼
       │                               ┌── alerts.py (pure) ─────┐
       │                               │  decide(...)            │
       │                               │  → Decision{            │
       │                               │      send_message,      │
       │                               │      update_fn }        │
       │                               └────────────┬────────────┘
       │                                            │ (maybe) send_message
       │                                            ▼
       │                               ┌── notifier.py ──────────┐
       │                               │  Telegram sendMessage,  │
       │                               │  parse_mode=Markdown    │
       │                               └────────────┬────────────┘
       │                                            │ on success
       │                                            ▼
       │                                   apply update_fn
       │                                   to alert state
       └────────────────────────────────────────────┘
```

**Threading model.**
- `pystray` owns the main thread (required on Windows for its message pump).
- The timed loop runs on a single worker thread, started when the tray's "Start session" is selected.
- `threading.Event` ("stop") is used with `event.wait(timeout=interval_seconds)` so that "Stop session" interrupts the wait instantly rather than waiting out the full 90s.
- `last_status` (a small dict) is read by the tray and written by the worker. A single `threading.Lock` guards all `last_status` reads and writes — the cost is negligible and it removes any GIL-dependent reasoning about field-level atomicity.

**State.**
- Capture and analyser are stateless.
- The alert manager holds the only mutable state: `open_issues: dict[str, OpenIssue]`. This lives in the worker thread's memory and is not persisted across app restarts (intentional — a restart implies a new session).

---

## 4. Component specifications

### 4.1 `capture.py`

Unchanged from spec §5.1:
- `mss` grabs the full primary monitor.
- Pillow downscales so the longest edge ≤ `capture_downscale_max_px` (default 1600). Code text must stay legible.
- Encodes as JPEG at `jpeg_quality` (default 80).
- Returns raw bytes plus base64 string.
- No frame differencing in v1. Stub `change_detection` flag left for v2, default off.

### 4.2 `analyser.py`

```python
@dataclass(frozen=True)
class Usage:
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int

@dataclass(frozen=True)
class Analysis:
    issue_present: bool
    type: str | None              # "error" | "next_step" | None
    message: str | None
    fingerprint: str | None
    usage: Usage                  # always populated, even on no-issue

def analyse(image_b64: str) -> Analysis: ...
```

**Implementation.**
- Single Anthropic API call per cycle: `client.messages.create(model="claude-opus-4-7", system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}], messages=[{"role": "user", "content": [{"type": "image", "source": {...}}]}], max_tokens=200)`.
- The system prompt block is cached. Image content is NOT cached (different every cycle).
- Parses the response defensively: strips Markdown code fences if the model accidentally includes them, attempts `json.loads`, on any parse failure returns `Analysis(issue_present=False, ...)` and logs a warning at `WARNING` level.
- Provider-swappable: the rest of the app only depends on the `analyse(image_b64) -> Analysis` signature. A future Gemini or OpenAI backend swaps the body of this function only.
- On API timeout, network error, or non-2xx HTTP: raises `AnalyserAPIError`. Caller (`main.py`) logs and skips the cycle.
- On JSON parse failure: returns no-issue (does NOT raise). This is a safer default than skipping — a malformed response is most often "no issue" with extra commentary.

### 4.3 `alerts.py`

This is the highest-correctness module. Designed as pure functions for trivial testability.

```python
@dataclass(frozen=True)
class OpenIssue:
    message: str
    type: str
    last_alerted_at: float
    cycles_absent: int

@dataclass(frozen=True)
class Decision:
    send_message: str | None
    update_fn: Callable[[dict], dict] | None

def normalize_fingerprint(fp: str) -> str:
    """Lowercase, strip leading/trailing punctuation, collapse whitespace."""
    return " ".join(fp.lower().strip(" .,;:!?-_").split())

def decide(
    analysis: Analysis,
    state: dict[str, OpenIssue],
    now: float,
    repeat_after_seconds: float,
) -> Decision:
    """Pure. Returns what to send and how state should mutate on success."""
    ...

def age_absent_issues(
    state: dict[str, OpenIssue],
    reported_fingerprint: str | None,
    resolve_after_absent_cycles: int,
) -> dict[str, OpenIssue]:
    """Pure. Increments cycles_absent for non-reported issues; removes those at the threshold."""
    ...
```

**Algorithm (per spec §5.3, refined).**

On each cycle, given the `Analysis` result:

1. If `analysis.issue_present`:
   - Normalize the fingerprint.
   - If the normalized fingerprint is **not** in state: NEW. `Decision.send_message = analysis.message`. `update_fn` adds the entry with `last_alerted_at = now`, `cycles_absent = 0`.
   - If it **is** in state:
     - If `now - last_alerted_at >= repeat_after_seconds`: REMINDER. `Decision.send_message = "Still: " + analysis.message`. `update_fn` updates `last_alerted_at = now` and resets `cycles_absent = 0`.
     - Otherwise: SILENT. `Decision.send_message = None`. `update_fn` resets `cycles_absent = 0` for the matching entry (so it's not aged out this cycle).
2. After the send completes successfully (in `main.py`): `state = decision.update_fn(state)`.
3. Then call `age_absent_issues(state, reported_fingerprint, resolve_after_absent_cycles)` — this increments `cycles_absent` for entries NOT reported this cycle and removes any that reach the threshold.
4. At most one Telegram message is sent per cycle (enforced by the prompt returning at most one issue).

**Why the decide/apply split.** If Telegram send fails after we'd marked an issue as alerted, we'd silently swallow the user-visible alert and the teacher would never see it. By returning the state mutation as a callable and only invoking it on send success, we guarantee that the user-visible state of the world (sent messages) and the internal state of the world (`open_issues`) cannot diverge.

### 4.4 `notifier.py`

- Telegram Bot API `sendMessage` to configured `chat_id`.
- **`parse_mode=Markdown`** so that backticked fragments in messages render as monospace. This is the only change from spec §5.4.
- One-way: app does not read incoming messages in v1.
- On send failure: one retry with 1s delay, then raise `NotifierError`. Caller logs and continues (state is not mutated — see §4.3).
- `send_test_message()` for tray's "Send test alert" item. Sends a fixed synthetic message ("✅ Screen Coach test alert — your phone is connected."). No model call.

**Telegram setup** (document in README, teacher does once): same as spec §5.4. No change.

### 4.5 Tray application (`tray.py`, entry point `main.py`)

- `pystray` with a small neutral icon (`assets/icon.png` — small dark dot or generic gear, deliberately indistinct).
- Menu items: `Start session`, `Stop session`, `Send test alert`, `Status`, `Quit`.
- `Status` shows: `Running` or `Idle`, last alert time (or "no alerts this session"), number of cycles run this session, running cost estimate (e.g. `$0.42`).
- No main window, no taskbar entry, no console window.
- Launched via `pythonw.exe` in dev. Packaged with `PyInstaller --noconsole --onefile --icon assets/icon.ico` for distribution.

**Stealth setup (README).** Once installed, the teacher right-clicks the system tray, opens "Taskbar settings → Other system tray icons", and sets Screen Coach to "Off" — this moves it to the hidden overflow tray. Students never see it.

### 4.6 Config (`config.py`, `config.yaml`)

Same as spec §5.6, with `provider` and `model` defaults adjusted:

| Key | Default | Purpose |
|---|---|---|
| `provider` | `anthropic` | Which LLM provider. |
| `model` | `claude-opus-4-7` | Model id. |
| `api_key` | none | Anthropic API key. |
| `telegram_bot_token` | none | From BotFather. |
| `telegram_chat_id` | none | Teacher's chat id. |
| `interval_seconds` | 90 | Capture cadence. |
| `repeat_after_seconds` | 360 | Gap before an unresolved issue is resurfaced. |
| `resolve_after_absent_cycles` | 1 | Cycles an issue must be absent before it is cleared. |
| `capture_downscale_max_px` | 1600 | Longest edge of the sent image. |
| `jpeg_quality` | 80 | JPEG compression. |

- Load from `config.yaml`; ship `config.example.yaml`; `.gitignore` covers `config.yaml` and `.env`.
- Validate on startup with clear messages on missing/invalid fields.
- If config is invalid at startup: tray launches but `Start session` is greyed out and `Status` shows the validation message.

---

## 5. Runtime system prompt

This is what Opus sees every cycle, sent as a cached system block.

```
You are a silent coding assistant watching a screenshot of a live Python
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

TWO KINDS OF ALERT — they have different thresholds, but BOTH must be
ACTIONABLE. Never just restate what is already visible on screen
(e.g. "Terminal shows NameError"). The teacher can read the screen.
Your value is telling them what TO DO next.

1. "error" — BE CONSERVATIVE about firing, but ACTIONABLE in the message.
   Fire only when Python code will clearly fail to run: a traceback in
   the terminal, an obvious SyntaxError, an undefined name, a missing
   import, IndentationError-causing indentation, etc. If the line is
   obviously mid-typing, stay silent. False error alerts are worse
   than missed ones.

   When you DO fire an "error", the message must propose a fix, not
   just name the symptom. Always include a concrete instruction —
   ideally with a tiny code fragment in backticks. If the right fix is
   ambiguous (multiple plausible causes), pick the most likely one
   and propose it; the teacher can take it or leave it. Do not give
   up and just restate the symptom.

2. "next_step" — BE FORWARD-LEANING about firing, and CONCRETE in the
   message. The teacher may have hit a mind-blank and needs a nudge.
   If a Requirements step has no corresponding code yet, fire — don't
   wait. The message should give the teacher something to type, not
   just describe the gap. Include a short code fragment in backticks
   whenever a sensible starting line exists (a `def` signature, an
   `import`, a `class` header, an assignment).

NEVER ALERT ON:
  - Style, naming, neatness, formatting, indentation preferences.
  - Performance, efficiency, idiomatic preferences.
  - Code that is obviously mid-edit.

REPORT AT MOST ONE THING PER SCREENSHOT. If both an error and a
next-step are visible, pick the error.

OUTPUT FORMAT NOTE: The "message" field is plain text rendered as
Telegram Markdown. Backticked fragments render as monospace — use
them for code, not for emphasis.

OUTPUT — JSON only, no Markdown wrapper, no commentary, no code fence:

{
  "issue_present": true | false,
  "type": "error" | "next_step" | null,
  "message": "one short line, ~20 words max, plain text; for both types
              you may include ONE short code fragment in backticks;
              never a multi-line code block",
  "fingerprint": "kebab-case slug describing the underlying problem"
}

If issue_present is false, set type, message, and fingerprint to null.

The fingerprint must be STABLE across screenshots while the same issue
persists. Describe the problem, not the line number:
  good:  "missing-colon-for-loop", "skipped-step-add-median-method"
  bad:   "syntax-error-line-12", "error-1"

Examples of good messages:

  error (with fix):
    "Add a colon at the end of the for loop."
    "Define `result` first, e.g. `result = []` above the loop."
    "Indent the print so it's inside the if block."
    "Import statistics: add `import statistics` at the top."

  next_step (with snippet):
    "Define insert next: `def insert(self, n):`"
    "Start the Container class: `class Container:` then add methods."
    "Add `import statistics` — Level 2 will need the median."
    "Write a test for insert next, e.g. `assert c.insert(3) is None`."

  NOT acceptable (these restate visible information without adding a fix):
    "Terminal shows NameError on result."
    "Missing colon."
    "Level 1 not started yet."
```

This prompt is the v1 starting point. Tune in Phase 2 against real lesson screenshots.

---

## 6. Per-cycle flow with error fences

```python
def cycle(state: dict, cost_meter: CostMeter, cfg: Config) -> dict:
    cycle_id = uuid4().hex[:6]
    try:
        img_b64 = capture.grab(cfg)
    except Exception as e:
        log.warning("capture failed", extra={"cycle": cycle_id, "err": str(e)})
        return state

    try:
        analysis = analyser.analyse(img_b64)
    except AnalyserAPIError as e:
        log.warning("analyser API error", extra={"cycle": cycle_id, "err": str(e)})
        return state

    cost_meter.add(analysis.usage)
    update_status(cycles=+1, cost=cost_meter.total())

    decision = alerts.decide(analysis, state, time.time(), cfg.repeat_after_seconds)
    if decision.send_message is not None:
        try:
            notifier.send(decision.send_message, cfg)
        except NotifierError as e:
            log.error("telegram send failed", extra={"cycle": cycle_id, "err": str(e)})
            return state  # state NOT updated → retry next cycle
        state = decision.update_fn(state)
        update_status(last_alert_at=time.time())

    state = alerts.age_absent_issues(
        state,
        analysis.fingerprint if analysis.issue_present else None,
        cfg.resolve_after_absent_cycles,
    )
    return state
```

**Properties:**
- No exception escapes `cycle()`. Loop keeps running.
- State only mutates after successful Telegram send.
- Cost meter increments on every successful API call (including no-issue cycles — they still cost money).
- Status dict is updated atomically at well-defined points so the tray's `Status` menu reflects current reality within ~1s.

---

## 7. Configuration validation

`config.py` validates on startup. Failure modes:

| Missing field | App behaviour |
|---|---|
| `api_key` | Tray launches, `Start session` greyed out, `Status` shows "Missing api_key in config.yaml". |
| `telegram_bot_token` or `telegram_chat_id` | Same as above with appropriate message. |
| Invalid YAML | Same as above with parse error. |
| `interval_seconds < 30` | Refuses with "interval_seconds too low — would exceed Anthropic rate limits and costs". |

App never silently dies on config issues. The tray icon is always visible (running or in error state), so the teacher can always see something is wrong before a lesson.

---

## 8. Build phases

Same eight phases as spec §8, with refinements integrated. Each phase ends with a concrete pass/fail test before moving on.

| Phase | Deliverable | Done when |
|---|---|---|
| 0 — Scaffold | Project layout, `requirements.txt`, `config.py`, `config.example.yaml`, `.gitignore`, logging set up. | `python -m src.config` loads and validates a sample config. Logs land in `%LOCALAPPDATA%\ScreenCoach\logs\`. |
| 1 — Capture | `capture.py` produces a downscaled JPEG of the desktop. | Saved test image is produced and the Python code visible in it is clearly legible at the downscaled size. |
| 2 — Analyser | `analyser.py` with Anthropic SDK, cached system prompt, JSON parsing, `usage` tracking. | On a real CodeSignal screenshot with a deliberate error, it correctly reports the error with an actionable fix. On a clean screen, it stays silent. On a screen with an unstarted Requirements step, it fires a `next_step` with a code fragment. **Tuning happens here.** |
| 3 — Notifier | `notifier.py` + standalone `python -m src.notifier --test` script. | A test message with a backticked code fragment arrives on the phone, rendered as monospace. |
| 4 — Alert manager | `alerts.py` + `tests/test_alerts.py`. | All 7 unit tests pass (see §9). |
| 5 — Main loop | `main.py` wires everything on the timer, `threading.Event`, `CostMeter`, commit-after-send. | A deliberate on-screen error produces exactly one Telegram alert within one cycle. The alert disappears (no further reminders) when the error is fixed. After `repeat_after_seconds`, an un-fixed error produces exactly one "Still:" reminder. |
| 6 — Tray | `tray.py` with start/stop/test/status/quit, neutral blend-in icon. | The loop can be controlled entirely from the tray. Status menu updates within 1s of cycle completion. |
| 7 — Packaging | `pythonw.exe` run + PyInstaller `--noconsole` build + README with Telegram setup and tray-overflow setup instructions. | Built `.exe` runs with no console and no taskbar entry. A full mock lesson (3 deliberate errors of different kinds + 2 deliberate skipped steps over 10 minutes) produces correct alerts end-to-end. |

---

## 9. Tests

### `tests/test_alerts.py`

Pure unit tests on the alert manager. No mocks, no clock manipulation — just feed in different `state`, `analysis`, `now` values and assert.

1. **New issue alerts.** `decide` with empty state + an issue returns `send_message = analysis.message`, `update_fn` adds the entry with correct timestamp.
2. **Persistent issue stays silent within window.** Two `decide` calls with same fingerprint, `now2 - now1 < repeat_after_seconds`: second returns `send_message = None`.
3. **Persistent issue resurfaces after window.** Two `decide` calls with same fingerprint, `now2 - now1 >= repeat_after_seconds`: second returns `send_message = "Still: <original>"`.
4. **Issue resolves after absent cycles.** Apply state update for issue A; on next cycle pass a no-issue analysis to `age_absent_issues`; entry should be removed when `cycles_absent` reaches `resolve_after_absent_cycles`.
5. **Recurring issue treated as new.** After case 4, a third `decide` with the same fingerprint returns `send_message = analysis.message` (not "Still:"), and `update_fn` re-adds the entry fresh.
6. **Fingerprint normalization collides variants.** Inputs `"Missing-Colon-For-Loop."` and `"missing colon for loop"` and `"  MISSING-COLON-FOR-LOOP  "` are all keyed to the same entry.
7. **Commit-after-send is honoured.** `decide` returns a `Decision`; calling `update_fn` changes state; NOT calling it leaves state unchanged. This proves the "Telegram failed → state unmutated → retry next cycle" property.

### `tests/test_analyser.py`

Light tests on the JSON parsing layer only (no API calls). Feed strings to a `_parse_response(text) -> Analysis` helper.

1. Clean JSON parses correctly.
2. JSON wrapped in ```json ... ``` fences is stripped and parsed.
3. Missing fields → returns `issue_present=False`, logs warning.
4. Wrong types (e.g. `"issue_present": "yes"`) → returns `issue_present=False`, logs warning.
5. Empty string → returns `issue_present=False`.

### Manual smoke tests

No automated tests for `capture`, `notifier`, `main`, `tray`. Smoke tests at the end of each phase:

- Phase 1: Save a capture and visually verify legibility.
- Phase 3: Send a test Telegram message and verify Markdown rendering.
- Phase 5: Run a 10-minute mock lesson with deliberate errors and verify the alert sequence.
- Phase 7: PyInstaller build runs with no console/taskbar entry.

---

## 10. Acceptance criteria

All criteria from `Spec.txt` §12, plus four additions:

1. ✅ Runs from the tray with no console window and no taskbar entry.
2. ✅ Captures the full desktop every `interval_seconds`.
3. ✅ Sends at most one Telegram message per cycle.
4. ✅ A new issue produces an alert within one cycle.
5. ✅ A persistent unresolved issue is not repeated until `repeat_after_seconds` has passed, then resurfaced once with a `Still:` prefix.
6. ✅ A resolved issue produces no further alerts.
7. ✅ Style and neatness issues never produce an alert.
8. ✅ An API or network error skips the cycle and is logged; the loop keeps running.
9. **NEW: Every fired alert message is actionable.** It contains a verb-led instruction or a code fragment to type — not a restatement of an on-screen symptom. (Verified by sampling alerts from the mock lesson in Phase 7.)
10. **NEW: Alert manager state mutates only after successful Telegram send.** (Verified by unit test #7.)
11. **NEW: Status menu cost estimate is within ±10% of actual Anthropic invoice for a 60-cycle mock lesson.** (Verified manually by cross-referencing the API console.)
12. **NEW: Tray icon, dragged into the system tray overflow once during setup, is not visible during a Google Meet "share entire screen" test.** (Verified by sharing screen to a second account.)

---

## 11. Known limits / honest caveats

Carried from `Spec.txt` §3 with one addition:

- **No reference solution.** The model can catch outright errors and reasonable next steps but cannot know the teacher's exact intent. Subtle logic errors may be missed. Acceptable per brief.
- **Up to one cycle of lag.** At 90s cadence + Opus ~10s latency, an alert can land up to ~105s after the mistake. Matches the "by the way" tone.
- **NEW: Stateless analyser → no "stuck for 2 min" detection.** The model only sees the current frame, so it cannot distinguish "paused for breath" from "stuck and stalled." The mitigation is the forward-leaning posture on `next_step`: nudges arrive *earlier* than strictly needed, and the dedup logic absorbs the cost of unwanted ones (one glance, then silence for 6 min).
- **Telegram Markdown rendering** is verified during Phase 3. If for any reason `parse_mode=Markdown` causes issues (e.g. an asterisk in a message), fall back to plain text — the alert is still useful without monospace formatting.
- **PyInstaller and pystray on Windows** sometimes interact awkwardly with antivirus scanners. If the built `.exe` is flagged, the fallback is running via `pythonw.exe` directly with a startup shortcut.

---

## 12. Out of scope for v1

Carried from `Spec.txt` §11:

- Chrome extension reading editor source (linter hybrid).
- Two-way Telegram chat.
- Frame change detection.
- Passing previous cycle's findings to the model (cross-cycle context).
- Session logs / transcripts.
- Audio capture (never).
- Multi-monitor support.
- Languages other than Python.

---

## 13. Project layout

```
screen-coach/
  README.md                      # Setup, Telegram bot creation, stealth tray setup
  requirements.txt
  config.example.yaml
  config.yaml                    # gitignored
  .gitignore
  assets/
    icon.png                     # Small neutral icon for tray
    icon.ico                     # Same, for PyInstaller
  src/
    __init__.py
    main.py                      # Entry point; owns the tray and the loop
    tray.py                      # Tray icon and menu
    capture.py                   # Screenshot and preprocessing
    analyser.py                  # Anthropic client, prompt, JSON parsing, usage
    alerts.py                    # Alert manager (pure, testable)
    notifier.py                  # Telegram sender (Markdown parse mode)
    config.py                    # Config loading and validation
    cost.py                      # CostMeter — per-provider rate table + accumulation
    logging_setup.py             # RotatingFileHandler setup
  tests/
    __init__.py
    test_alerts.py               # 7 unit tests for alert manager
    test_analyser.py             # 5 tests for JSON parsing
  docs/
    superpowers/
      specs/
        2026-05-17-screen-coach-design.md   # this file
```

`cost.py` and `logging_setup.py` are new small modules not called out in the spec — they keep `main.py` and `analyser.py` focused.

---

## 14. Dependencies

Listed in `requirements.txt`:

- `anthropic` — Anthropic Python SDK (Opus 4.7 calls, prompt caching, usage reporting)
- `mss` — fast screen capture on Windows
- `Pillow` — image downscale + JPEG encode
- `pystray` — system tray icon and menu
- `requests` — Telegram Bot API HTTP calls
- `pyyaml` — config loading
- `pyinstaller` — packaging (dev-only)

No web framework, no DB, no async runtime. Single-process, synchronous code.
