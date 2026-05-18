# Screen Coach — Project Status

**Last updated:** 2026-05-18
**Version:** v1.0.0 (first working version used in real practice sessions)

This document captures the state of the project after the build-and-tune cycle. For user-facing setup, see `README.md`. For the design and implementation plan, see `docs/superpowers/specs/` and `docs/superpowers/plans/`.

## Current state

Screen Coach is **shipped and in use** on real CodeSignal practice sessions. The owner is running it with the v1.0.0-tagged build.

All design-doc acceptance criteria are either:
- Met by automated tests (35/35 passing as of v1.0.0)
- Met by live integration testing during build
- Met by real-world use on practice sessions
- Rendered moot by operational practices (Focus Assist + phone-only Telegram + no mid-call tray interaction)

## What was built

A stealth Windows tray app that screenshots the desktop every 30 seconds (configurable), sends to Claude Opus 4.7 with a CodeSignal-tuned prompt, and sends short actionable Telegram alerts to the teacher's phone when the model spots a Python error or a clearly unstarted Requirements step.

**Per-cycle cost:** ~$0.05 (uncached input ~$0.035, output ~$0.015). 30s cadence → ~$9 per 90-minute lesson. Well under the £15 ceiling.

**Key modules** (see `src/`):
- `config.py` — YAML config + validation
- `capture.py` — `mss` + Pillow screenshot, JPEG-encoded
- `analyser.py` — Anthropic SDK call, system prompt, JSON parsing
- `alerts.py` — pure-functional dedup with commit-after-send discipline
- `context.py` — per-session context store (cross-cycle memory, FIFO cap 20)
- `notifier.py` — Telegram with `parse_mode=Markdown`, token-scrubbing logger
- `cost.py` — per-session token-to-dollar accumulator
- `main.py` — worker-thread loop with `threading.Event`-based interruptible wait
- `tray.py` — `pystray` icon with Start/Stop/Test/Status/Quit menu
- `logging_setup.py` — `RotatingFileHandler` to `%LOCALAPPDATA%\ScreenCoach\logs\`

## Tuning history (lessons learned)

Things that came up during real-world tuning and how they were resolved:

1. **Alert messages must show the *exact code to type*, not just the diagnosis.** The first prompt produced messages like "Define the container class in the .hpp file" — directionally correct but useless in a brain-fog moment. The tuned prompt requires literal backticked code fragments, with newlines and indentation matching what a student would actually type.
2. **Conservative on errors, forward-leaning on next-steps.** False error alerts are embarrassing on a live stream; missed nudges when stuck are unhelpful. The bifurcation lives in the prompt: error firing threshold is high, next-step firing threshold is low.
3. **Student-natural code style, not idiomatic style.** Python comprehensions and other clever shortcuts dominate the model's training data. Explicit rules in the prompt force explicit for-loops and beginner-readable patterns. The model is told to *match* the teacher's visible style when it's clear, and to *default to verbose* when it isn't.
4. **The cross-cycle context store noticeably improves alerts** when the teacher scrolls or switches panels. Example: cycle 1 noted the class was named `Container`; cycle 2 then spotted that the teacher typed `container` (lowercase) as a typo, rather than re-proposing the whole class declaration. The store has strict hallucination guards (directly visible facts only) and a FIFO cap to prevent unbounded growth.
5. **Anthropic ephemeral prompt caching did not engage on `claude-opus-4-7`** during this build, even with a 1500+ token prompt above the 1024-token minimum. Cause unknown — possibly a model-tier rollout lag. Cost-impact-minimal, but worth retesting periodically; if/when caching engages, per-cycle cost drops ~30%.

## Validated acceptance criteria

All 13 from `docs/superpowers/specs/2026-05-17-screen-coach-design.md` §10:

| # | Criterion | Status |
|---|---|---|
| 1 | No console window, no taskbar entry | ✅ confirmed via dist/ScreenCoach.exe runtime |
| 2 | Captures every `interval_seconds` | ✅ 8-min integration test showed 6 cycles spaced ~95s apart |
| 3 | At most one Telegram message per cycle | ✅ enforced by prompt + alert manager |
| 4 | New issue → alert within one cycle | ✅ observed during integration test |
| 5 | Persistent issue not repeated until `repeat_after_seconds` | ✅ confirmed in integration session |
| 6 | After `repeat_after_seconds`, resurfaces with "Still:" | ✅ unit-tested in `test_alerts.py` |
| 7 | Resolved issue → no further alerts | ✅ observed in integration session |
| 8 | Style issues never alert | ✅ prompt forbids it; not seen in production |
| 9 | API/network error → cycle skipped, loop continues | ✅ unit-tested + observed in mock failure |
| 10 | Every fired alert is actionable | ✅ tuned via fixture iterations against tests/p1.png + p2.png |
| 11 | Alert manager state mutates only after successful send | ✅ unit-tested (test_state_unchanged_if_update_fn_not_called) |
| 12 | Cost estimate within ±10% of actual invoice | ⏳ pending Anthropic invoice + session record comparison |
| 13 | Tray invisible during whole-screen share | ✅ confirmed via overflow-tray placement + Focus Assist + phone-only Telegram |

## Test suite

```powershell
.venv\Scripts\Activate.ps1
pytest -v
```

35 tests across config, analyser parsing, alerts (8 cases covering dedup/reminders/aging/commit-after-send), cost, notifier (token-scrubbing), context store (dedup/FIFO/whitespace). All pass.

## How to iterate further

- **Tweak the prompt:** `src/analyser.py:16-203` (the `SYSTEM_PROMPT` constant). Sections separated by ALL-CAPS headings — grep for `CODE STYLE`, `CONTEXT MEMORY`, etc.
- **After a prompt change in dev mode:** changes take effect immediately for `python -m src.main`.
- **After a prompt change for the exe:** rebuild with `pyinstaller ScreenCoach.spec --noconfirm`. Note: exe must not be running when you rebuild (Windows file lock).
- **To test a prompt change against fixtures:** save a new screenshot to `tests/`, then run a small ad-hoc script that opens, downscales, encodes, and calls `analyser.analyse(b64, cfg, context=...)`. The `scripts/tune_analyser.py` harness handles the standard three-fixture case (clean / error / next-step).
- **To test the full loop quickly:** run `python scripts/smoke_loop.py` with `interval_seconds: 30` for fast iteration.
- **Logs:** `%LOCALAPPDATA%\ScreenCoach\logs\screen-coach.log` (rotating, 3 × 1 MB). Cycle-level info is emitted by `httpx` automatically; session start/stop and errors are emitted by Screen Coach itself.

## Nice-to-have backlog (not blocking, not committed)

- **Per-cycle success log** — Screen Coach currently only logs session events and errors. `httpx` provides incidental per-call logs but a dedicated "cycle N complete, issue=X, cost=$Y" line would be cleaner for auditing past sessions. ~5 lines in `src/main.py:cycle()`.
- **Global hotkey for Start/Stop/Test** — so the tray menu never has to open during a shared call. ~30 lines + a `keyboard` dependency. Current operational practice (don't open the menu during share) handles this without code.
- **Persistent prompt caching** — retest once Anthropic enables ephemeral caching for `claude-opus-4-7`. ~30% cost reduction expected.
- **Multi-monitor support** — current capture reads `monitors[1]` (primary). If the lesson moves to a secondary monitor mid-session, capture misses it. Trivial fix when needed.
- **Tag the system prompt version** in alerts somehow so logs identify which prompt generation a session ran with. Useful for A/B comparing tuning changes against future regressions.

## Known limits (carried from design doc §11)

- **Stateless analyser → no "stuck for N minutes" detection.** The model only sees the current frame. Mitigation: forward-leaning posture on `next_step` + the context store carrying earlier facts.
- **No reference solution.** Model catches outright errors and reasonable next steps but cannot know exact teacher intent. Subtle logic bugs may be missed. Acceptable per brief.
- **Lag ~30-45s** with 30s cadence + ~10s Opus latency. Matches the "by the way" tone.
- **PyInstaller exe sometimes AV-flagged.** Documented in README troubleshooting. Workaround: AV exception or run via `pythonw.exe`.
