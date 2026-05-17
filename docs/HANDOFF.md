# Handoff — what's done and what's left for you

**Status as of 2026-05-17:** All code-only and test-only tasks from the implementation plan are complete and pushed to https://github.com/alexcsaky/alexcopilottest. The PyInstaller build produced `dist/ScreenCoach.exe` successfully. The remaining work needs your hands-on validation with real credentials and a real lesson screen.

## What's done

| Phase | Status | Notes |
|---|---|---|
| 0 — Scaffold | ✅ | git, .gitignore, requirements.txt, config.example.yaml, .venv populated |
| 1 — Capture | ✅ code | `src/capture.py` produces ~166KB JPEG. **Visual legibility check pending** (see below). |
| 2 — Analyser code | ✅ | `src/analyser.py` with full SYSTEM_PROMPT, `_parse_response`, `analyse()`, Anthropic SDK call, `cache_control: ephemeral`. **Prompt tuning pending** (see below). |
| 3 — Notifier | ✅ code | `src/notifier.py` with `parse_mode=Markdown`. **Live Telegram send pending**. |
| 4 — Alert manager | ✅ | `src/alerts.py` + 8 unit tests, all passing. |
| 4.5 — Cost | ✅ | `src/cost.py` + 3 unit tests, all passing. |
| 5 — Main loop | ✅ code | `src/main.py` with `cycle()`, worker thread, Event-based wait, commit-after-send. **Full smoke test pending**. |
| 6 — Tray | ✅ code | `src/tray.py` with menu items and tooltip refresh. **Visual smoke test pending**. |
| 7 — Packaging | ✅ build | `dist/ScreenCoach.exe` (~28 MB) builds. **Runtime check pending**. |

**Test suite: 20/20 passing** (`pytest -v` from `.venv`).

## What's left for you (in priority order)

### 1. Set up your real credentials (~5 min)

```powershell
Copy-Item config.example.yaml config.yaml
notepad config.yaml
```

Fill in:
- `api_key`: from <https://console.anthropic.com/>
- `telegram_bot_token`: from `@BotFather` on Telegram (`/newbot`)
- `telegram_chat_id`: from `https://api.telegram.org/bot<TOKEN>/getUpdates` after sending your bot a message

### 2. Live Telegram smoke test (~1 min)

```powershell
.venv\Scripts\Activate.ps1
python -c "from pathlib import Path; from src.config import load_config; from src.notifier import send_test_message; send_test_message(load_config(Path('config.yaml'))); print('sent')"
```

**Pass criteria:** A test message arrives on your phone, with the code fragment `def insert(self, n):` rendered as monospace (not literal backticks).

### 3. Capture legibility check (~1 min)

```powershell
python -c "from pathlib import Path; from src.config import load_config; from src.capture import grab; cap = grab(load_config(Path('config.yaml'))); Path('tmp_capture.jpg').write_bytes(cap.jpeg_bytes); print('saved tmp_capture.jpg')"
```

Open `tmp_capture.jpg` and verify the Python code visible on your desktop is **clearly legible at the downscaled size**. If too small, raise `capture_downscale_max_px` in `config.yaml` (try 1920 or 2200) and retry.

### 4. CodeSignal fixture screenshots for prompt tuning (~10 min)

Open the CodeSignal practice question typical of your lessons. Position your panels as you normally would for teaching. Capture three screenshots and save into `tests/fixtures/`:

| File | Contents |
|---|---|
| `screen_clean.png` | Partially-written **Python** code that is correct so far. No errors visible. No clearly-skipped step. |
| `screen_error.png` | Python code with one deliberate error (missing colon on a `for`/`if`/`def`, undefined variable in use, missing `import`, or `IndentationError`). |
| `screen_next_step.png` | A clean editor with the Requirements panel showing a Level that has no corresponding code yet. |

```powershell
New-Item -ItemType Directory -Force -Path "tests\fixtures" | Out-Null
# Save the three PNGs into tests/fixtures/, then:
git add tests/fixtures/*.png
git commit -m "test: add CodeSignal fixture screenshots for analyser tuning"
git push
```

### 5. Run the prompt-tuning loop (~10–30 min depending on iterations)

```powershell
python scripts/tune_analyser.py
```

Expected on each fixture:
- `screen_clean.png` → `issue_present: False`
- `screen_error.png` → `issue_present: True`, `type: error`, `message` proposes a fix (not just restating the symptom)
- `screen_next_step.png` → `issue_present: True`, `type: next_step`, `message` includes a code fragment in backticks

If any fail, edit `SYSTEM_PROMPT` in `src/analyser.py` and rerun. Tuning hints:

- **False positive on clean screen** → tighten the "BE CONSERVATIVE about firing" wording for `error`, or add an explicit "if no error and no clearly-unstarted step, stay silent" sentence near the end.
- **Missed error** → add an example of that error type to the "Examples of good messages" block.
- **Restated symptom for an error** → strengthen the "actionable instruction, not symptom restatement" language and add a matching NOT-acceptable example.
- **next_step missing snippet** → add an explicit "include a code fragment in backticks whenever possible" reminder in the next_step section.

Once all three fixtures pass, commit:

```powershell
git add src/analyser.py
git commit -m "feat(analyser): tune prompt against CodeSignal fixtures"
git push
```

### 6. Full integration smoke test (~10 min)

Temporarily lower `interval_seconds` to 30 in `config.yaml` for faster iteration.

```powershell
python scripts/smoke_loop.py
```

While it runs:
- Minute 0: leave editor clean. Expect no alerts.
- Minute 1: introduce a deliberate error. Expect ONE Telegram alert within ~30s.
- Minute 3: fix the error. Expect no further alerts (issue resolves).
- Minute 4: re-introduce the same error. Expect a fresh alert (not "Still:").
- Minute 6: open a CodeSignal task with an unstarted Level. Expect a `next_step` alert with a code fragment.

Restore `interval_seconds: 90` afterward.

If anything is off, check the log at `%LOCALAPPDATA%\ScreenCoach\logs\screen-coach.log`.

### 7. Tray + stealth visual check (~5 min)

```powershell
python -m src.main
```

Right-click the tray icon → exercise each menu item (Start, Stop, Send test, Status, Quit). Hover the icon — tooltip should update with running cycles + cost.

Then drag the icon into the overflow tray:
- Right-click taskbar → Taskbar settings → Other system tray icons → set `ScreenCoach` to **Off**.

Start a Google Meet "share entire screen" to a second device or another window. Verify the tray icon is **invisible** in the shared stream.

### 8. PyInstaller exe runtime check (~3 min)

Double-click `dist\ScreenCoach.exe`. Expect:
- Tray icon appears.
- No console window.
- No taskbar entry.
- Right-click → "Send test alert" → message arrives on phone.

### 9. Final acceptance test — full mock lesson (~20 min)

Run through the 13 acceptance criteria in §10 of `docs/superpowers/specs/2026-05-17-screen-coach-design.md`. Tick each one. If any fail, fix and re-test that specific criterion.

When all pass:

```powershell
git tag -a v1.0.0 -m "Screen Coach v1.0.0 - acceptance criteria 1-13 passing"
git push --tags
```

## Useful commands

```powershell
# Activate venv
.venv\Scripts\Activate.ps1

# Run tests
pytest -v

# Run app (dev mode, no PyInstaller)
python -m src.main

# Rebuild the exe
pyinstaller ScreenCoach.spec

# View logs
notepad "$env:LOCALAPPDATA\ScreenCoach\logs\screen-coach.log"
```

## Open notes / known limits

- The model used is **Claude Opus 4.7** as you chose during brainstorming. Cost: about $2–$3 per 90-minute lesson with caching, well under the £15 ceiling.
- The system prompt is tuned for **Python on CodeSignal** with graceful degradation to other layouts.
- Cross-cycle context is not passed to the model (v1 limit). The forward-leaning `next_step` posture compensates by firing nudges earlier; dedup absorbs the cost of unwanted ones.
- Telegram message rendering uses `parse_mode=Markdown`. If you see literal backticks instead of monospace in your phone, the Telegram client may be too old — try Telegram Desktop or update your phone app.
- pystray 0.19.5 is the current version. If you see flickering or icon-rendering issues on Windows 11, bump to 0.20+ in `requirements.txt` and reinstall.
