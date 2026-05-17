# Screen Coach

A stealth Windows tray tool that watches your live Python lesson on CodeSignal and pings your phone via Telegram when there's an error or a clear next step. Nothing is drawn on your shared desktop. Students never see it.

## What it does

Every 90 seconds, Screen Coach:
1. Takes a screenshot of your desktop (invisibly).
2. Sends it to Claude Opus 4.7 with a tuned prompt.
3. If the model spots one of:
   - a Python error that will stop the code running, or
   - a clearly-unstarted step from the on-screen Requirements,

   it sends a short, actionable message to your phone via Telegram.

The tool draws nothing on your shared desktop. Students never see it.

## Setup (one-time, ~10 minutes)

### 1. Run the executable

Either run `dist\ScreenCoach.exe` directly, or for development run `python -m src.main` from this folder.

### 2. Create a Telegram bot

1. On Telegram, open `@BotFather` and send `/newbot`. Follow the prompts. Copy the bot token (looks like `123456789:ABCdef...`).
2. Search for your new bot, open a chat, and send it any message.
3. In a browser, visit `https://api.telegram.org/bot<TOKEN>/getUpdates`. Find `"chat":{"id": NNN, ...}`. Copy that number.

### 3. Get an Anthropic API key

Sign in at <https://console.anthropic.com/>, create an API key, copy it.

### 4. Fill in `config.yaml`

```powershell
Copy-Item config.example.yaml config.yaml
notepad config.yaml
```

Fill in `api_key`, `telegram_bot_token`, `telegram_chat_id`.

### 5. Hide the tray icon

1. Right-click the taskbar → Taskbar settings.
2. Scroll to "Other system tray icons".
3. Find `ScreenCoach` and toggle it **Off**.

The icon now lives in the small `^` overflow tray. Students sharing your desktop won't see it.

## Using it during a lesson

1. Open `ScreenCoach.exe` (or run `python -m src.main`).
2. Click the `^` overflow tray, right-click the Screen Coach icon, choose **Send test alert**. Confirm your phone receives a test message.
3. Right-click again, choose **Start session**.
4. Start your lesson.
5. When you finish, right-click and **Stop session**, then **Quit**.

## What the alerts look like

**Errors (with a fix):**
- "Add a colon at the end of the for loop."
- "Define `result` first, e.g. `result = []` above the loop."

**Next-step nudges (with a code fragment):**
- "Define insert next: `def insert(self, n):`"
- "Add `import statistics` — Level 2 will need the median."

Persistent issues are re-pinged once every 6 minutes (configurable) so you don't miss them.

## Cost

About $2–$3 of Anthropic API usage per 90-minute lesson with Opus 4.7. Well below the £15 ceiling.

## Privacy

Every cycle, a screenshot of your whole desktop is sent to Anthropic. Keep anything you wouldn't want sent (passwords, personal data, unrelated documents) off the screen during lessons. The API key and Telegram token live only in your local `config.yaml`.

## Logs

`%LOCALAPPDATA%\ScreenCoach\logs\screen-coach.log` (rotating, max 3 × 1 MB).

## Troubleshooting

| Symptom | Fix |
|---|---|
| No tray icon appears | Check the overflow tray (`^`). If still missing, run `python -m src.main` from a console to see the error. |
| Test alert doesn't arrive | Re-check `telegram_bot_token` and `telegram_chat_id` in `config.yaml`. Visit `https://api.telegram.org/bot<TOKEN>/getMe` — should return `{"ok":true,...}`. |
| Lots of false alerts | The prompt may need retuning for your lesson style. Run `python scripts/tune_analyser.py` with new fixture screenshots and iterate. |
| Messages show literal backticks instead of monospace | Telegram client is too old or `parse_mode` was rejected. Check the log for `telegram 400` errors. |
| App flagged by antivirus | PyInstaller exes are often flagged. Run via `pythonw.exe -m src.main` instead, or add an exception in your AV. |

## Development

```powershell
# One-time setup
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item config.example.yaml config.yaml   # then fill in your secrets

# Run tests
pytest -v

# Run the app directly (no PyInstaller)
python -m src.main

# Rebuild the executable
pyinstaller --noconsole --onefile --icon=assets/icon.ico --add-data "assets/icon.png;assets" --name ScreenCoach --paths . src/main.py
```

## Architecture

See `docs/superpowers/specs/2026-05-17-screen-coach-design.md` for the full design and `docs/superpowers/plans/2026-05-17-screen-coach.md` for the implementation plan.

Key modules:
- `src/capture.py` — `mss` + Pillow screenshot, downscale, JPEG encode.
- `src/analyser.py` — Anthropic SDK call with cached system prompt; defensive JSON parsing.
- `src/alerts.py` — pure-functional alert manager with commit-after-send dedup.
- `src/notifier.py` — Telegram `sendMessage` with `parse_mode=Markdown`.
- `src/cost.py` — per-session token-to-dollars CostMeter.
- `src/main.py` — worker-thread loop, `cycle()` with per-stage error fences.
- `src/tray.py` — `pystray` icon with Start/Stop/Test/Status/Quit menu.
