# Screen Coach Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a stealth Windows tray app that screenshots the desktop every 90s, asks Claude Opus 4.7 whether the on-screen Python lesson has an error or needs a nudge, and pushes a short actionable Telegram alert to the teacher's phone.

**Architecture:** Single Python process. `pystray` owns the main thread for the tray icon and menu; a worker thread runs a `threading.Event`-driven loop that captures the screen, calls the Anthropic SDK, runs pure-functional dedup logic, and sends Telegram messages. State lives only in the alert manager. All design decisions are documented in `docs/superpowers/specs/2026-05-17-screen-coach-design.md`.

**Tech Stack:** Python 3.11+, `anthropic` SDK, `mss`, `Pillow`, `pystray`, `requests`, `pyyaml`, `pytest`, `pyinstaller`.

---

## File Structure

```
C:\Users\alexc\Desktop\Claudecode\copilot\
  .gitignore
  README.md                     # written in Phase 7
  requirements.txt
  config.example.yaml
  config.yaml                   # gitignored, created by user from example
  assets/
    icon.png                    # 64x64 neutral icon (Phase 6)
    icon.ico                    # for PyInstaller (Phase 7)
  src/
    __init__.py
    main.py                     # entry point, owns tray + worker loop wiring
    tray.py                     # pystray icon + menu + status updates
    capture.py                  # mss + Pillow + JPEG + base64
    analyser.py                 # Anthropic client, system prompt, JSON parse, usage
    alerts.py                   # pure functions: decide + age_absent_issues + normalize_fingerprint
    notifier.py                 # Telegram sendMessage with parse_mode=Markdown
    config.py                   # pyyaml load + validation
    cost.py                     # CostMeter — Opus 4.7 rate table + per-session accumulation
    logging_setup.py            # RotatingFileHandler to %LOCALAPPDATA%
  tests/
    __init__.py
    test_alerts.py              # 7 unit tests
    test_analyser.py            # 5 JSON parsing tests
    test_config.py              # 4 config validation tests
    test_cost.py                # 2 rate calculation tests
  docs/
    superpowers/
      specs/
        2026-05-17-screen-coach-design.md
      plans/
        2026-05-17-screen-coach.md  # this file
  Spec.txt                      # original brief (preserved)
  SampleScreen.png              # layout reference (preserved)
```

**Module responsibilities (one each):**
- `config.py` — parse YAML, validate required fields, return a frozen `Config` dataclass.
- `logging_setup.py` — install a `RotatingFileHandler` once at startup; no other module imports `logging` setup code.
- `capture.py` — pure I/O: read screen, return bytes + base64 string. No knowledge of analyser.
- `analyser.py` — pure I/O around the Anthropic API. `_parse_response` is the only testable inner function.
- `alerts.py` — entirely pure functions. No I/O, no clock, no globals.
- `notifier.py` — pure I/O around the Telegram API.
- `cost.py` — pure: takes usage dicts, returns dollars.
- `tray.py` — owns the `pystray.Icon` and menu callbacks. Talks to the worker via shared `threading.Event` + `last_status` dict.
- `main.py` — wires the worker thread, the cycle() function, the loop, and the tray.

---

## Phase 0 — Scaffold

### Task 0: Initialize git repo and first commit

**Files:**
- Create: `.gitignore`

- [ ] **Step 1: Initialize git repo**

```powershell
git init
git config user.email "alexcsaky@gmail.com"
git config user.name "Alex Csaky"
```

Expected: `Initialized empty Git repository in C:/Users/alexc/Desktop/Claudecode/copilot/.git/`

- [ ] **Step 2: Create `.gitignore`**

```
# Python
__pycache__/
*.py[cod]
*$py.class
*.egg-info/
.pytest_cache/
.venv/
venv/
env/

# PyInstaller
build/
dist/
*.spec

# Secrets and local config
config.yaml
.env
.env.*

# OS
Thumbs.db
desktop.ini

# Logs (local only)
*.log

# Editor
.vscode/
.idea/
```

- [ ] **Step 3: Stage everything that already exists and commit**

```powershell
git add Spec.txt SampleScreen.png docs/superpowers/specs/2026-05-17-screen-coach-design.md docs/superpowers/plans/2026-05-17-screen-coach.md .gitignore
git commit -m "chore: import brief, design, and plan; initial gitignore"
```

Expected: a commit landing those four files.

---

### Task 1: Create Python package skeleton

**Files:**
- Create: `src/__init__.py`
- Create: `tests/__init__.py`
- Create: `assets/.gitkeep`

- [ ] **Step 1: Create empty package files**

```powershell
New-Item -ItemType Directory -Force -Path "src","tests","assets" | Out-Null
New-Item -ItemType File -Force -Path "src\__init__.py","tests\__init__.py","assets\.gitkeep" | Out-Null
```

- [ ] **Step 2: Commit**

```powershell
git add src/__init__.py tests/__init__.py assets/.gitkeep
git commit -m "chore: add package and asset directory skeleton"
```

---

### Task 2: Create `requirements.txt`

**Files:**
- Create: `requirements.txt`

- [ ] **Step 1: Write requirements**

```
anthropic>=0.40.0
mss>=9.0.1
Pillow>=10.0.0
pystray>=0.19.5
requests>=2.31.0
PyYAML>=6.0.1
pytest>=8.0.0
pyinstaller>=6.5.0
```

- [ ] **Step 2: Create and activate a virtualenv, install deps**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Expected: all packages install without errors.

- [ ] **Step 3: Commit**

```powershell
git add requirements.txt
git commit -m "chore: add Python dependencies"
```

---

### Task 3: Create `config.example.yaml`

**Files:**
- Create: `config.example.yaml`

- [ ] **Step 1: Write the example config**

```yaml
# Screen Coach configuration.
# Copy this file to config.yaml and fill in your secrets.
# config.yaml is gitignored — never commit real keys.

provider: anthropic
model: claude-opus-4-7

# Anthropic API key from https://console.anthropic.com/
api_key: sk-ant-REPLACE-ME

# Telegram bot — see README.md for how to create one
telegram_bot_token: 123456:REPLACE-ME
telegram_chat_id: 0

# Capture cadence and dedup behaviour (defaults match the design)
interval_seconds: 90
repeat_after_seconds: 360
resolve_after_absent_cycles: 1

# Screenshot processing
capture_downscale_max_px: 1600
jpeg_quality: 80
```

- [ ] **Step 2: Commit**

```powershell
git add config.example.yaml
git commit -m "chore: add example config"
```

---

### Task 4: Write failing tests for `config.py`

**Files:**
- Create: `tests/test_config.py`

- [ ] **Step 1: Write the test file**

```python
# tests/test_config.py
import pytest
from pathlib import Path

from src.config import load_config, ConfigError, Config


VALID_YAML = """
provider: anthropic
model: claude-opus-4-7
api_key: sk-ant-test
telegram_bot_token: 123:abc
telegram_chat_id: 42
interval_seconds: 90
repeat_after_seconds: 360
resolve_after_absent_cycles: 1
capture_downscale_max_px: 1600
jpeg_quality: 80
"""


def test_load_valid_config(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text(VALID_YAML)
    cfg = load_config(p)
    assert isinstance(cfg, Config)
    assert cfg.api_key == "sk-ant-test"
    assert cfg.telegram_chat_id == 42
    assert cfg.interval_seconds == 90


def test_missing_required_field_raises(tmp_path: Path):
    bad = VALID_YAML.replace("api_key: sk-ant-test\n", "")
    p = tmp_path / "config.yaml"
    p.write_text(bad)
    with pytest.raises(ConfigError) as exc:
        load_config(p)
    assert "api_key" in str(exc.value)


def test_interval_too_low_raises(tmp_path: Path):
    bad = VALID_YAML.replace("interval_seconds: 90", "interval_seconds: 5")
    p = tmp_path / "config.yaml"
    p.write_text(bad)
    with pytest.raises(ConfigError) as exc:
        load_config(p)
    assert "interval_seconds" in str(exc.value)


def test_invalid_yaml_raises(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text("this: is: not: valid: yaml: [")
    with pytest.raises(ConfigError):
        load_config(p)
```

- [ ] **Step 2: Run and confirm all four fail**

Run: `pytest tests/test_config.py -v`
Expected: 4 failures with `ImportError` (module doesn't exist yet).

---

### Task 5: Implement `config.py` to pass the tests

**Files:**
- Create: `src/config.py`

- [ ] **Step 1: Write the module**

```python
# src/config.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Raised when the config file is missing, malformed, or fails validation."""


@dataclass(frozen=True)
class Config:
    provider: str
    model: str
    api_key: str
    telegram_bot_token: str
    telegram_chat_id: int
    interval_seconds: int
    repeat_after_seconds: int
    resolve_after_absent_cycles: int
    capture_downscale_max_px: int
    jpeg_quality: int


REQUIRED_STRING_FIELDS = ("provider", "model", "api_key", "telegram_bot_token")
REQUIRED_INT_FIELDS = (
    "telegram_chat_id",
    "interval_seconds",
    "repeat_after_seconds",
    "resolve_after_absent_cycles",
    "capture_downscale_max_px",
    "jpeg_quality",
)
MIN_INTERVAL_SECONDS = 30


def load_config(path: Path) -> Config:
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")

    try:
        raw: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in {path}: {e}") from e

    if not isinstance(raw, dict):
        raise ConfigError(f"Config must be a YAML mapping, got {type(raw).__name__}")

    for field in REQUIRED_STRING_FIELDS:
        if field not in raw or not isinstance(raw[field], str) or not raw[field].strip():
            raise ConfigError(f"Missing or empty required string field: {field}")

    for field in REQUIRED_INT_FIELDS:
        if field not in raw or not isinstance(raw[field], int):
            raise ConfigError(f"Missing or non-integer required field: {field}")

    if raw["interval_seconds"] < MIN_INTERVAL_SECONDS:
        raise ConfigError(
            f"interval_seconds too low ({raw['interval_seconds']}); "
            f"minimum is {MIN_INTERVAL_SECONDS} to avoid rate limits"
        )

    return Config(
        provider=raw["provider"],
        model=raw["model"],
        api_key=raw["api_key"],
        telegram_bot_token=raw["telegram_bot_token"],
        telegram_chat_id=raw["telegram_chat_id"],
        interval_seconds=raw["interval_seconds"],
        repeat_after_seconds=raw["repeat_after_seconds"],
        resolve_after_absent_cycles=raw["resolve_after_absent_cycles"],
        capture_downscale_max_px=raw["capture_downscale_max_px"],
        jpeg_quality=raw["jpeg_quality"],
    )
```

- [ ] **Step 2: Run tests, confirm all pass**

Run: `pytest tests/test_config.py -v`
Expected: 4 passed.

- [ ] **Step 3: Commit**

```powershell
git add src/config.py tests/test_config.py
git commit -m "feat(config): YAML loader with validation"
```

---

### Task 6: Implement `logging_setup.py`

**Files:**
- Create: `src/logging_setup.py`

- [ ] **Step 1: Write the module**

```python
# src/logging_setup.py
from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


def get_log_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    return Path(base) / "ScreenCoach" / "logs"


def install_logging(level: int = logging.INFO) -> Path:
    """Install a RotatingFileHandler. Returns the log file path."""
    log_dir = get_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "screen-coach.log"

    handler = RotatingFileHandler(
        log_path,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )

    root = logging.getLogger()
    root.setLevel(level)
    # Remove any pre-existing handlers (pythonw launches don't get a stream handler anyway)
    for h in list(root.handlers):
        root.removeHandler(h)
    root.addHandler(handler)

    return log_path
```

- [ ] **Step 2: Smoke test by importing and calling**

```powershell
python -c "from src.logging_setup import install_logging; import logging; p = install_logging(); logging.info('smoke'); print(p)"
```

Expected: Prints the log path. The file exists and contains a line ending with `smoke`.

- [ ] **Step 3: Commit**

```powershell
git add src/logging_setup.py
git commit -m "feat(logging): RotatingFileHandler to %LOCALAPPDATA%\\ScreenCoach\\logs"
```

---

## Phase 1 — Capture

### Task 7: Implement `capture.py`

**Files:**
- Create: `src/capture.py`

- [ ] **Step 1: Write the module**

```python
# src/capture.py
from __future__ import annotations

import base64
import io
from dataclasses import dataclass

import mss
from PIL import Image

from src.config import Config


@dataclass(frozen=True)
class Capture:
    jpeg_bytes: bytes
    b64: str


def grab(cfg: Config) -> Capture:
    """Grab the primary monitor, downscale, JPEG-encode, return bytes + base64."""
    with mss.mss() as sct:
        # monitors[1] is the primary monitor; monitors[0] is the virtual desktop spanning all
        mon = sct.monitors[1]
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.rgb)

    longest = max(img.size)
    if longest > cfg.capture_downscale_max_px:
        scale = cfg.capture_downscale_max_px / longest
        new_size = (int(img.size[0] * scale), int(img.size[1] * scale))
        img = img.resize(new_size, Image.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=cfg.jpeg_quality, optimize=True)
    jpeg_bytes = buf.getvalue()
    return Capture(jpeg_bytes=jpeg_bytes, b64=base64.b64encode(jpeg_bytes).decode("ascii"))
```

- [ ] **Step 2: Manual legibility smoke test**

Create a one-off script (no commit needed — for inspection only):

```powershell
python -c @"
from pathlib import Path
from src.config import load_config
from src.capture import grab

# Use the example config (we just need the image params, not real keys)
cfg = load_config(Path('config.example.yaml'))
cap = grab(cfg)
out = Path('tmp_capture.jpg')
out.write_bytes(cap.jpeg_bytes)
print(f'Saved {out} ({len(cap.jpeg_bytes)} bytes)')
"@
```

Note: `load_config` will reject `config.example.yaml` because `telegram_chat_id` is `0` (it's a valid int — that should pass). If it errors on the placeholder `api_key`, temporarily comment out the relevant validation for this smoke test only. Better: create a minimal `config.smoke.yaml` with stub strings just for capture testing.

If validation blocks the smoke test, do this instead:

```powershell
Copy-Item config.example.yaml config.smoke.yaml
# Then in PowerShell, replace placeholder strings to satisfy validation:
(Get-Content config.smoke.yaml) -replace 'sk-ant-REPLACE-ME','sk-ant-stub' -replace 'REPLACE-ME','abc123' | Set-Content config.smoke.yaml
python -c @"
from pathlib import Path
from src.config import load_config
from src.capture import grab
cfg = load_config(Path('config.smoke.yaml'))
cap = grab(cfg)
Path('tmp_capture.jpg').write_bytes(cap.jpeg_bytes)
print(f'Saved tmp_capture.jpg ({len(cap.jpeg_bytes)} bytes)')
"@
Remove-Item config.smoke.yaml
```

Open `tmp_capture.jpg` and verify code text on screen is clearly legible at the downscaled size. If not, raise `capture_downscale_max_px` in config and retry.

- [ ] **Step 3: Add `tmp_capture.jpg` to gitignore and commit**

```powershell
Add-Content .gitignore "`ntmp_capture.jpg`nconfig.smoke.yaml"
git add .gitignore src/capture.py
git commit -m "feat(capture): mss + Pillow grab with downscale and JPEG encode"
```

---

## Phase 2 — Analyser

### Task 8: Write the system prompt as a module constant

**Files:**
- Create: `src/analyser.py`

- [ ] **Step 1: Create `analyser.py` with just the `SYSTEM_PROMPT` constant**

```python
# src/analyser.py
from __future__ import annotations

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
  "message": "one short line, ~20 words max, plain text; for both types you may include ONE short code fragment in backticks; never a multi-line code block",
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
"""
```

- [ ] **Step 2: Commit**

```powershell
git add src/analyser.py
git commit -m "feat(analyser): add v1 system prompt"
```

---

### Task 9: Write failing tests for `_parse_response`

**Files:**
- Create: `tests/test_analyser.py`

- [ ] **Step 1: Write the test file**

```python
# tests/test_analyser.py
import pytest

from src.analyser import _parse_response, Analysis, Usage


DUMMY_USAGE = Usage(input_tokens=0, cached_input_tokens=0, output_tokens=0)


def test_clean_json_parses():
    raw = '{"issue_present": true, "type": "error", "message": "Add a colon.", "fingerprint": "missing-colon"}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.issue_present is True
    assert a.type == "error"
    assert a.message == "Add a colon."
    assert a.fingerprint == "missing-colon"


def test_fenced_json_is_stripped_and_parsed():
    raw = '```json\n{"issue_present": false, "type": null, "message": null, "fingerprint": null}\n```'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.issue_present is False
    assert a.type is None


def test_missing_fields_returns_no_issue():
    raw = '{"issue_present": true}'  # missing type/message/fingerprint
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.issue_present is False


def test_wrong_type_returns_no_issue():
    raw = '{"issue_present": "yes", "type": "error", "message": "x", "fingerprint": "y"}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.issue_present is False


def test_empty_string_returns_no_issue():
    a = _parse_response("", DUMMY_USAGE)
    assert a.issue_present is False
```

- [ ] **Step 2: Run and confirm all five fail**

Run: `pytest tests/test_analyser.py -v`
Expected: 5 failures (`Analysis` and `_parse_response` don't exist yet).

---

### Task 10: Add `Analysis`, `Usage`, and `_parse_response` to `analyser.py`

**Files:**
- Modify: `src/analyser.py` (append to existing file)

- [ ] **Step 1: Append dataclasses and parsing function**

Add this to the end of `src/analyser.py`:

```python
import json
import logging
import re
from dataclasses import dataclass

log = logging.getLogger(__name__)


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


_NO_ISSUE = lambda usage: Analysis(
    issue_present=False, type=None, message=None, fingerprint=None, usage=usage
)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _parse_response(raw: str, usage: Usage) -> Analysis:
    """Defensive JSON parse. Any failure returns no-issue and logs."""
    if not raw or not raw.strip():
        return _NO_ISSUE(usage)

    cleaned = _FENCE_RE.sub("", raw).strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        log.warning("analyser response not valid JSON", extra={"err": str(e), "raw": raw[:200]})
        return _NO_ISSUE(usage)

    if not isinstance(data, dict):
        log.warning("analyser response is not a JSON object")
        return _NO_ISSUE(usage)

    issue_present = data.get("issue_present")
    if not isinstance(issue_present, bool):
        log.warning("issue_present missing or wrong type")
        return _NO_ISSUE(usage)

    if not issue_present:
        return _NO_ISSUE(usage)

    type_ = data.get("type")
    message = data.get("message")
    fingerprint = data.get("fingerprint")

    if type_ not in ("error", "next_step"):
        log.warning("type missing or invalid")
        return _NO_ISSUE(usage)
    if not isinstance(message, str) or not message.strip():
        log.warning("message missing or empty")
        return _NO_ISSUE(usage)
    if not isinstance(fingerprint, str) or not fingerprint.strip():
        log.warning("fingerprint missing or empty")
        return _NO_ISSUE(usage)

    return Analysis(
        issue_present=True,
        type=type_,
        message=message.strip(),
        fingerprint=fingerprint.strip(),
        usage=usage,
    )
```

- [ ] **Step 2: Run tests, confirm all pass**

Run: `pytest tests/test_analyser.py -v`
Expected: 5 passed.

- [ ] **Step 3: Commit**

```powershell
git add src/analyser.py tests/test_analyser.py
git commit -m "feat(analyser): JSON parser with defensive fallback to no-issue"
```

---

### Task 11: Implement `analyse()` using the Anthropic SDK

**Files:**
- Modify: `src/analyser.py` (append the `analyse` function and exception class)

- [ ] **Step 1: Append `analyse()` and `AnalyserAPIError`**

Add to `src/analyser.py`:

```python
import anthropic

from src.config import Config


class AnalyserAPIError(Exception):
    """Raised when the Anthropic API call fails (network, timeout, auth, etc.)."""


_client: anthropic.Anthropic | None = None


def _get_client(cfg: Config) -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=cfg.api_key, timeout=30.0)
    return _client


def analyse(image_b64: str, cfg: Config) -> Analysis:
    """Send one screenshot to Claude Opus 4.7. Returns Analysis or raises AnalyserAPIError."""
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

    # Extract text from the first text block of the response
    text_parts = [block.text for block in resp.content if getattr(block, "type", "") == "text"]
    raw = "\n".join(text_parts)
    return _parse_response(raw, usage)
```

Note on caching usage: Anthropic returns separate counts for cache writes (`cache_creation_input_tokens`) and cache reads (`cache_read_input_tokens`). We sum both into `cached_input_tokens` and apply differentiated pricing in `cost.py` later.

- [ ] **Step 2: Commit**

```powershell
git add src/analyser.py
git commit -m "feat(analyser): Anthropic SDK call with cached system prompt"
```

---

### Task 12: Capture three test screenshots for prompt tuning

**Files:**
- Create: `tests/fixtures/screen_clean.png`
- Create: `tests/fixtures/screen_error.png`
- Create: `tests/fixtures/screen_next_step.png`

Manual task. Use the teacher's actual CodeSignal setup.

- [ ] **Step 1: Set up CodeSignal at the level used in lessons**

Open the CodeSignal practice question typical of lessons. Position the windows to the standard lesson layout (Requirements left, editor right, terminal bottom).

- [ ] **Step 2: Capture three states**

For each state, manually take a screenshot (Win+Shift+S or Snipping Tool) of the whole desktop and save as PNG:

1. **`screen_clean.png`** — partially-written code that is correct so far. No errors, no clearly-skipped step.
2. **`screen_error.png`** — Python code with a deliberate error visible. Pick one of: missing colon on a `for`/`if`/`def`, undefined variable in use, missing `import`, `IndentationError`-causing line.
3. **`screen_next_step.png`** — A clean editor with a Requirements panel showing a clear Level that has no corresponding code yet (e.g. Level 1 lists a method to implement and no `def` for it exists).

```powershell
New-Item -ItemType Directory -Force -Path "tests\fixtures" | Out-Null
# Save the three screenshots here, then:
git add tests/fixtures/*.png
git commit -m "test: add CodeSignal fixture screenshots for analyser tuning"
```

---

### Task 13: Tune the prompt against the three fixtures

**Files:**
- Create: `scripts/tune_analyser.py`
- Modify: `src/analyser.py` (SYSTEM_PROMPT) iteratively as needed

- [ ] **Step 1: Write the tuning harness**

```python
# scripts/tune_analyser.py
"""Run the analyser against the three fixture screenshots and print results.
Use this to tune SYSTEM_PROMPT until each fixture produces the expected output.
"""
from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path

from src.analyser import analyse
from src.config import load_config

EXPECTED = {
    "screen_clean.png": "issue_present=False",
    "screen_error.png": "issue_present=True, type=error",
    "screen_next_step.png": "issue_present=True, type=next_step",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()

    cfg = load_config(Path(args.config))
    fixtures = Path("tests/fixtures")
    failed = False
    for name, expected in EXPECTED.items():
        p = fixtures / name
        if not p.exists():
            print(f"MISSING: {p}")
            failed = True
            continue
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        a = analyse(b64, cfg)
        print(f"\n--- {name} (expected: {expected}) ---")
        print(f"  issue_present: {a.issue_present}")
        print(f"  type:          {a.type}")
        print(f"  message:       {a.message}")
        print(f"  fingerprint:   {a.fingerprint}")
        print(f"  usage:         in={a.usage.input_tokens} cached={a.usage.cached_input_tokens} out={a.usage.output_tokens}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Create a real `config.yaml`**

Copy `config.example.yaml` to `config.yaml` and fill in the real Anthropic `api_key`. (Telegram fields can stay as placeholders for now — they're not used in this script, but validation requires them to be non-empty, so put any stub strings like `"stub"` and `chat_id: 1`.)

- [ ] **Step 3: Run the harness**

```powershell
python scripts/tune_analyser.py
```

Expected behaviour for each fixture:
- `screen_clean.png` → `issue_present: False`
- `screen_error.png` → `issue_present: True`, `type: error`, `message` proposes a fix (not just restating the symptom)
- `screen_next_step.png` → `issue_present: True`, `type: next_step`, `message` includes a code fragment in backticks

If any fixture fails its expectation:
- **False positive on clean screen:** tighten the "BE CONSERVATIVE about firing" language for `error`, or add an explicit "if no error and no clearly-unstarted step, stay silent" reminder near the end of the prompt.
- **Missed error:** check if the error in the fixture is genuinely visible. If yes, add an example of that error type to the "Examples of good messages" block.
- **Restated symptom for an error:** strengthen the "actionable instruction, not symptom restatement" language and add a NOT-acceptable example matching the failure.
- **next_step missing snippet:** add an explicit "include a code fragment in backticks whenever possible" in the next_step section.

Repeat until all three fixtures pass. Each iteration is a `pytest`-free manual loop: edit `SYSTEM_PROMPT`, rerun `python scripts/tune_analyser.py`, inspect.

- [ ] **Step 4: Commit final prompt and the tuning harness**

```powershell
git add src/analyser.py scripts/tune_analyser.py
git commit -m "feat(analyser): tune prompt against CodeSignal fixtures"
```

---

## Phase 3 — Notifier

### Task 14: Implement `notifier.py`

**Files:**
- Create: `src/notifier.py`

- [ ] **Step 1: Write the module**

```python
# src/notifier.py
from __future__ import annotations

import logging
import time

import requests

from src.config import Config

log = logging.getLogger(__name__)

_TEST_MESSAGE = (
    "Screen Coach test alert — your phone is connected. "
    "Code fragments will look like `def insert(self, n):`"
)


class NotifierError(Exception):
    pass


def _send(text: str, cfg: Config) -> None:
    url = f"https://api.telegram.org/bot{cfg.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": cfg.telegram_chat_id,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True,
    }
    resp = requests.post(url, json=payload, timeout=10)
    if resp.status_code != 200:
        raise NotifierError(f"telegram {resp.status_code}: {resp.text[:200]}")


def send(text: str, cfg: Config) -> None:
    """Send a Telegram message. One retry on transient failure."""
    try:
        _send(text, cfg)
        return
    except (requests.RequestException, NotifierError) as e:
        log.warning("telegram send failed, retrying once", extra={"err": str(e)})
        time.sleep(1.0)
    try:
        _send(text, cfg)
    except (requests.RequestException, NotifierError) as e:
        raise NotifierError(str(e)) from e


def send_test_message(cfg: Config) -> None:
    """Used by the tray 'Send test alert' menu item. No model call."""
    send(_TEST_MESSAGE, cfg)
```

- [ ] **Step 2: Telegram setup walkthrough (one-off)**

The teacher does this once, then puts the values in `config.yaml`:

1. On Telegram (phone or desktop), open `@BotFather`. Send `/newbot` and follow prompts. Copy the bot token.
2. Search for your new bot, open a chat with it, send any message (e.g. "hi").
3. In a browser, visit `https://api.telegram.org/bot<TOKEN>/getUpdates` (replace `<TOKEN>`). Find `"chat":{"id": NNNN, ...}`. Copy that number.
4. Put both into `config.yaml`: `telegram_bot_token` and `telegram_chat_id`.

- [ ] **Step 3: Smoke test**

Make sure `config.yaml` has real values for both Telegram fields, then:

```powershell
python -c "from pathlib import Path; from src.config import load_config; from src.notifier import send_test_message; send_test_message(load_config(Path('config.yaml'))); print('sent')"
```

Expected: A test message arrives on the phone with the code fragment rendered in monospace.

- [ ] **Step 4: Commit**

```powershell
git add src/notifier.py
git commit -m "feat(notifier): Telegram sender with Markdown parse_mode and one retry"
```

---

## Phase 4 — Alert manager

### Task 15: Write failing test for `normalize_fingerprint`

**Files:**
- Create: `tests/test_alerts.py`

- [ ] **Step 1: Write the first test**

```python
# tests/test_alerts.py
import pytest

from src.alerts import (
    OpenIssue,
    Decision,
    normalize_fingerprint,
    decide,
    age_absent_issues,
)
from src.analyser import Analysis, Usage


U = Usage(0, 0, 0)


def issue(fp: str = "missing-colon", msg: str = "Add a colon.") -> Analysis:
    return Analysis(issue_present=True, type="error", message=msg, fingerprint=fp, usage=U)


def no_issue() -> Analysis:
    return Analysis(issue_present=False, type=None, message=None, fingerprint=None, usage=U)


def test_normalize_fingerprint_collides_variants():
    a = normalize_fingerprint("Missing-Colon-For-Loop.")
    b = normalize_fingerprint("missing colon for loop")
    c = normalize_fingerprint("  MISSING-COLON-FOR-LOOP  ")
    assert a == b == c
```

- [ ] **Step 2: Run and confirm it fails**

Run: `pytest tests/test_alerts.py::test_normalize_fingerprint_collides_variants -v`
Expected: `ImportError` from `src.alerts`.

---

### Task 16: Create `alerts.py` with `normalize_fingerprint` and dataclasses

**Files:**
- Create: `src/alerts.py`

- [ ] **Step 1: Write the module skeleton**

```python
# src/alerts.py
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

from src.analyser import Analysis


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
    """Lowercase, strip leading/trailing punctuation, collapse whitespace, replace dashes."""
    cleaned = fp.lower().strip(" .,;:!?-_")
    # Treat dashes and underscores like spaces so "missing-colon" == "missing colon"
    cleaned = cleaned.replace("-", " ").replace("_", " ")
    return " ".join(cleaned.split())


def decide(*args, **kwargs) -> Decision:
    raise NotImplementedError


def age_absent_issues(*args, **kwargs) -> dict:
    raise NotImplementedError
```

- [ ] **Step 2: Run the normalize test, confirm it passes**

Run: `pytest tests/test_alerts.py::test_normalize_fingerprint_collides_variants -v`
Expected: 1 passed.

- [ ] **Step 3: Commit**

```powershell
git add src/alerts.py tests/test_alerts.py
git commit -m "feat(alerts): module skeleton with normalize_fingerprint"
```

---

### Task 17: Write failing test for `decide` — new issue

**Files:**
- Modify: `tests/test_alerts.py` (append)

- [ ] **Step 1: Append test**

```python
def test_new_issue_returns_send_message_and_update_fn():
    state: dict = {}
    a = issue()
    d = decide(a, state, now=100.0, repeat_after_seconds=360)
    assert d.send_message == "Add a colon."
    assert d.update_fn is not None
    new_state = d.update_fn(state)
    assert "missing colon" in new_state  # normalized key
    oi = new_state["missing colon"]
    assert oi.message == "Add a colon."
    assert oi.last_alerted_at == 100.0
    assert oi.cycles_absent == 0
```

- [ ] **Step 2: Run, confirm it fails with `NotImplementedError`**

Run: `pytest tests/test_alerts.py::test_new_issue_returns_send_message_and_update_fn -v`
Expected: 1 failure with `NotImplementedError`.

---

### Task 18: Implement `decide` for the new-issue case

**Files:**
- Modify: `src/alerts.py`

- [ ] **Step 1: Replace the `decide` stub**

```python
def decide(
    analysis: Analysis,
    state: dict,
    now: float,
    repeat_after_seconds: float,
) -> Decision:
    if not analysis.issue_present:
        return Decision(send_message=None, update_fn=None)

    key = normalize_fingerprint(analysis.fingerprint or "")
    if not key:
        return Decision(send_message=None, update_fn=None)

    existing = state.get(key)
    if existing is None:
        # NEW
        def _apply_new(s: dict) -> dict:
            new = dict(s)
            new[key] = OpenIssue(
                message=analysis.message,
                type=analysis.type,
                last_alerted_at=now,
                cycles_absent=0,
            )
            return new
        return Decision(send_message=analysis.message, update_fn=_apply_new)

    # placeholder for the persistent-issue case — added in Task 19
    return Decision(send_message=None, update_fn=None)
```

- [ ] **Step 2: Run, confirm it passes**

Run: `pytest tests/test_alerts.py -v`
Expected: 2 passed (`normalize` + `new_issue`).

---

### Task 19: Tests for within-window silence and after-window reminder

**Files:**
- Modify: `tests/test_alerts.py` (append)

- [ ] **Step 1: Append tests**

```python
def test_persistent_issue_within_window_stays_silent():
    state = {}
    first = decide(issue(), state, now=100.0, repeat_after_seconds=360)
    state = first.update_fn(state)
    second = decide(issue(), state, now=200.0, repeat_after_seconds=360)
    assert second.send_message is None
    # state should still mutate to reset cycles_absent
    state = second.update_fn(state) if second.update_fn else state
    assert state["missing colon"].cycles_absent == 0


def test_persistent_issue_after_window_resurfaces_with_still_prefix():
    state = {}
    first = decide(issue(), state, now=100.0, repeat_after_seconds=360)
    state = first.update_fn(state)
    second = decide(issue(), state, now=500.0, repeat_after_seconds=360)
    assert second.send_message == "Still: Add a colon."
    state = second.update_fn(state)
    assert state["missing colon"].last_alerted_at == 500.0
```

- [ ] **Step 2: Run, confirm both fail**

Run: `pytest tests/test_alerts.py -v`
Expected: 2 failures (the persistent cases — silent and reminder).

---

### Task 20: Implement persistent-issue branches in `decide`

**Files:**
- Modify: `src/alerts.py` (replace the placeholder return)

- [ ] **Step 1: Replace the `decide` function body**

```python
def decide(
    analysis: Analysis,
    state: dict,
    now: float,
    repeat_after_seconds: float,
) -> Decision:
    if not analysis.issue_present:
        return Decision(send_message=None, update_fn=None)

    key = normalize_fingerprint(analysis.fingerprint or "")
    if not key:
        return Decision(send_message=None, update_fn=None)

    existing = state.get(key)
    if existing is None:
        def _apply_new(s: dict) -> dict:
            new = dict(s)
            new[key] = OpenIssue(
                message=analysis.message,
                type=analysis.type,
                last_alerted_at=now,
                cycles_absent=0,
            )
            return new
        return Decision(send_message=analysis.message, update_fn=_apply_new)

    elapsed = now - existing.last_alerted_at
    if elapsed >= repeat_after_seconds:
        def _apply_reminder(s: dict) -> dict:
            new = dict(s)
            new[key] = replace(existing, last_alerted_at=now, cycles_absent=0)
            return new
        return Decision(send_message=f"Still: {existing.message}", update_fn=_apply_reminder)

    # Within window: silent, but still reset cycles_absent
    def _apply_silent(s: dict) -> dict:
        new = dict(s)
        new[key] = replace(existing, cycles_absent=0)
        return new
    return Decision(send_message=None, update_fn=_apply_silent)
```

- [ ] **Step 2: Run, confirm all pass**

Run: `pytest tests/test_alerts.py -v`
Expected: 4 passed.

- [ ] **Step 3: Commit**

```powershell
git add src/alerts.py tests/test_alerts.py
git commit -m "feat(alerts): decide() handles new, within-window-silent, and reminder cases"
```

---

### Task 21: Tests and impl for `age_absent_issues` (ages out, recurring as new)

**Files:**
- Modify: `tests/test_alerts.py` (append)
- Modify: `src/alerts.py`

- [ ] **Step 1: Append tests**

```python
def test_issue_ages_out_after_threshold():
    state = {}
    first = decide(issue(), state, now=100.0, repeat_after_seconds=360)
    state = first.update_fn(state)
    # No issue reported this cycle → age it
    state = age_absent_issues(state, reported_fingerprint=None, resolve_after_absent_cycles=1)
    assert "missing colon" not in state


def test_recurring_issue_treated_as_new():
    state = {}
    state = decide(issue(), state, now=100.0, repeat_after_seconds=360).update_fn(state)
    # Issue absent for one cycle, ages out
    state = age_absent_issues(state, reported_fingerprint=None, resolve_after_absent_cycles=1)
    assert state == {}
    # Same issue reappears
    third = decide(issue(), state, now=500.0, repeat_after_seconds=360)
    assert third.send_message == "Add a colon."  # not "Still:"


def test_age_resets_for_reported_issue():
    state = {}
    state = decide(issue(), state, now=100.0, repeat_after_seconds=360).update_fn(state)
    # Same issue still present
    state = age_absent_issues(state, reported_fingerprint="missing-colon", resolve_after_absent_cycles=1)
    assert "missing colon" in state
    assert state["missing colon"].cycles_absent == 0
```

- [ ] **Step 2: Run, confirm all three fail**

Run: `pytest tests/test_alerts.py -v`
Expected: 3 failures with `NotImplementedError`.

- [ ] **Step 3: Implement `age_absent_issues`**

Replace the stub in `src/alerts.py`:

```python
def age_absent_issues(
    state: dict,
    reported_fingerprint: str | None,
    resolve_after_absent_cycles: int,
) -> dict:
    """Increment cycles_absent for non-reported issues; drop any at threshold."""
    reported_key = normalize_fingerprint(reported_fingerprint) if reported_fingerprint else None
    new: dict = {}
    for key, oi in state.items():
        if key == reported_key:
            # The reporting issue's cycles_absent should already be 0 from decide's update_fn.
            new[key] = oi
            continue
        next_absent = oi.cycles_absent + 1
        if next_absent >= resolve_after_absent_cycles:
            continue  # drop
        new[key] = replace(oi, cycles_absent=next_absent)
    return new
```

- [ ] **Step 4: Run, confirm all pass**

Run: `pytest tests/test_alerts.py -v`
Expected: 7 passed.

- [ ] **Step 5: Commit**

```powershell
git add src/alerts.py tests/test_alerts.py
git commit -m "feat(alerts): age_absent_issues plus recurring-as-new behaviour"
```

---

### Task 22: Test for commit-after-send (explicit `update_fn` discipline)

**Files:**
- Modify: `tests/test_alerts.py` (append)

- [ ] **Step 1: Append the final test**

```python
def test_state_unchanged_if_update_fn_not_called():
    """Simulates: decide() returns a decision; notifier fails; we DO NOT call update_fn."""
    state = {}
    d = decide(issue(), state, now=100.0, repeat_after_seconds=360)
    assert d.send_message == "Add a colon."
    # We intentionally do NOT call d.update_fn
    # If we re-decide on the next cycle, the issue should still be considered NEW
    d2 = decide(issue(), state, now=200.0, repeat_after_seconds=360)
    assert d2.send_message == "Add a colon."  # not "Still:" — proves state never mutated
```

- [ ] **Step 2: Run, confirm pass**

Run: `pytest tests/test_alerts.py -v`
Expected: 8 passed.

- [ ] **Step 3: Commit**

```powershell
git add tests/test_alerts.py
git commit -m "test(alerts): verify commit-after-send discipline (state unchanged if update_fn not called)"
```

---

## Phase 4.5 — Cost tracking (small module, fits before Phase 5)

### Task 23: Tests and impl for `cost.py`

**Files:**
- Create: `tests/test_cost.py`
- Create: `src/cost.py`

- [ ] **Step 1: Write the test file**

```python
# tests/test_cost.py
from src.cost import CostMeter, OPUS_47_RATES
from src.analyser import Usage


def test_cost_meter_accumulates_input_and_output():
    m = CostMeter(rates=OPUS_47_RATES)
    m.add(Usage(input_tokens=1000, cached_input_tokens=0, output_tokens=200))
    m.add(Usage(input_tokens=1000, cached_input_tokens=0, output_tokens=200))
    total = m.total()
    # 2000 input tokens * $15/M = $0.03; 400 output * $75/M = $0.03 → $0.06
    assert abs(total - 0.06) < 0.001


def test_cost_meter_applies_cached_rate():
    m = CostMeter(rates=OPUS_47_RATES)
    m.add(Usage(input_tokens=0, cached_input_tokens=1000, output_tokens=0))
    # cached input at $1.50/M = $0.0015
    assert abs(m.total() - 0.0015) < 0.0001
```

- [ ] **Step 2: Run, confirm both fail**

Run: `pytest tests/test_cost.py -v`
Expected: 2 failures with `ImportError`.

- [ ] **Step 3: Implement `cost.py`**

```python
# src/cost.py
from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock

from src.analyser import Usage


@dataclass(frozen=True)
class Rates:
    input_per_mtok: float
    cached_per_mtok: float
    output_per_mtok: float


# Claude Opus 4.7 rate card (per million tokens, USD).
# Cached input is the average of cache write ($18.75) and cache read ($1.50);
# in practice we'll skew heavily toward cache reads after the first call.
OPUS_47_RATES = Rates(
    input_per_mtok=15.00,
    cached_per_mtok=1.50,
    output_per_mtok=75.00,
)


@dataclass
class CostMeter:
    rates: Rates
    _input: int = 0
    _cached: int = 0
    _output: int = 0
    _lock: Lock = field(default_factory=Lock)

    def add(self, u: Usage) -> None:
        with self._lock:
            self._input += u.input_tokens
            self._cached += u.cached_input_tokens
            self._output += u.output_tokens

    def total(self) -> float:
        with self._lock:
            return (
                self._input * self.rates.input_per_mtok / 1_000_000
                + self._cached * self.rates.cached_per_mtok / 1_000_000
                + self._output * self.rates.output_per_mtok / 1_000_000
            )

    def reset(self) -> None:
        with self._lock:
            self._input = 0
            self._cached = 0
            self._output = 0
```

- [ ] **Step 4: Run, confirm pass**

Run: `pytest tests/test_cost.py -v`
Expected: 2 passed.

- [ ] **Step 5: Run the full test suite**

Run: `pytest -v`
Expected: 18 passed (4 config + 5 analyser + 7 alerts + 2 cost).

- [ ] **Step 6: Commit**

```powershell
git add src/cost.py tests/test_cost.py
git commit -m "feat(cost): per-session CostMeter for Opus 4.7 rates"
```

---

## Phase 5 — Main loop

### Task 24: Implement `cycle()` in `main.py`

**Files:**
- Create: `src/main.py`

- [ ] **Step 1: Write the cycle function and shared state**

```python
# src/main.py
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Optional
from uuid import uuid4

from src import capture, analyser, alerts, notifier
from src.config import Config
from src.cost import CostMeter, OPUS_47_RATES

log = logging.getLogger(__name__)


@dataclass
class SessionState:
    running: bool = False
    cycles: int = 0
    last_alert_at: Optional[float] = None
    last_error: Optional[str] = None
    cost: float = 0.0


_status_lock = threading.Lock()
_status = SessionState()


def get_status() -> SessionState:
    with _status_lock:
        return SessionState(
            running=_status.running,
            cycles=_status.cycles,
            last_alert_at=_status.last_alert_at,
            last_error=_status.last_error,
            cost=_status.cost,
        )


def _update_status(**kwargs) -> None:
    with _status_lock:
        for k, v in kwargs.items():
            setattr(_status, k, v)


def cycle(state: dict, cost_meter: CostMeter, cfg: Config) -> dict:
    cycle_id = uuid4().hex[:6]
    try:
        cap = capture.grab(cfg)
    except Exception as e:
        log.warning("capture failed", extra={"cycle": cycle_id, "err": str(e)})
        _update_status(last_error=f"capture: {e}")
        return state

    try:
        analysis = analyser.analyse(cap.b64, cfg)
    except analyser.AnalyserAPIError as e:
        log.warning("analyser API error", extra={"cycle": cycle_id, "err": str(e)})
        _update_status(last_error=f"analyser: {e}")
        return state

    cost_meter.add(analysis.usage)
    _update_status(cycles=get_status().cycles + 1, cost=cost_meter.total(), last_error=None)

    decision = alerts.decide(analysis, state, time.time(), cfg.repeat_after_seconds)
    if decision.send_message is not None:
        try:
            notifier.send(decision.send_message, cfg)
        except notifier.NotifierError as e:
            log.error("telegram send failed", extra={"cycle": cycle_id, "err": str(e)})
            _update_status(last_error=f"telegram: {e}")
            return state  # state NOT updated → retry next cycle
        state = decision.update_fn(state)
        _update_status(last_alert_at=time.time())
    elif decision.update_fn is not None:
        # silent-but-update case: reset cycles_absent without sending
        state = decision.update_fn(state)

    state = alerts.age_absent_issues(
        state,
        analysis.fingerprint if analysis.issue_present else None,
        cfg.resolve_after_absent_cycles,
    )
    return state
```

- [ ] **Step 2: Commit**

```powershell
git add src/main.py
git commit -m "feat(main): cycle() with per-stage error fences and commit-after-send"
```

---

### Task 25: Add the worker loop with `threading.Event` and start/stop functions

**Files:**
- Modify: `src/main.py` (append)

- [ ] **Step 1: Append loop machinery**

```python
_stop_event = threading.Event()
_worker_thread: Optional[threading.Thread] = None


def _loop(cfg: Config) -> None:
    state: dict = {}
    cost_meter = CostMeter(rates=OPUS_47_RATES)
    log.info("session started")
    _update_status(running=True, cycles=0, last_alert_at=None, last_error=None, cost=0.0)
    try:
        while not _stop_event.is_set():
            try:
                state = cycle(state, cost_meter, cfg)
            except Exception:
                log.exception("unexpected error in cycle — continuing")
            if _stop_event.wait(timeout=cfg.interval_seconds):
                break
    finally:
        _update_status(running=False)
        log.info("session stopped")


def start_session(cfg: Config) -> None:
    global _worker_thread
    if _worker_thread is not None and _worker_thread.is_alive():
        log.warning("start_session called but worker already running")
        return
    _stop_event.clear()
    _worker_thread = threading.Thread(target=_loop, args=(cfg,), daemon=True, name="screen-coach-loop")
    _worker_thread.start()


def stop_session() -> None:
    global _worker_thread
    _stop_event.set()
    if _worker_thread is not None:
        _worker_thread.join(timeout=5.0)
        _worker_thread = None
```

- [ ] **Step 2: Manual integration smoke test (10 minutes, 6 cycles)**

This validates the full loop end-to-end. Prerequisites: `config.yaml` has a real Anthropic key and real Telegram credentials.

Lower `interval_seconds` to 30 in `config.yaml` temporarily so you can see multiple cycles within a few minutes.

Create a scratch script `scripts/smoke_loop.py`:

```python
# scripts/smoke_loop.py
import time
from pathlib import Path
from src.config import load_config
from src.logging_setup import install_logging
from src.main import start_session, stop_session, get_status

install_logging()
cfg = load_config(Path("config.yaml"))
start_session(cfg)
try:
    for _ in range(20):  # up to 10 minutes at 30s cadence
        time.sleep(15)
        s = get_status()
        print(f"running={s.running} cycles={s.cycles} cost=${s.cost:.4f} last_alert={s.last_alert_at} err={s.last_error}")
finally:
    stop_session()
```

Run, and during the run:
- Open CodeSignal at the practice question.
- Within the first cycle, leave the editor in its clean placeholder state. Expect no alert.
- Around minute 1, deliberately introduce an obvious error (delete a colon, undefined name). Expect ONE Telegram alert within the next cycle.
- Around minute 3, fix the error. Within `resolve_after_absent_cycles` cycles, the issue should clear (you won't see an alert for that — only logs).
- Around minute 4, re-introduce the same error. Expect a fresh alert (not "Still:").
- Around minute 6, introduce a clearly-skipped Requirements step. Expect a `next_step` alert with a code fragment.

If anything is off, check the log at `%LOCALAPPDATA%\ScreenCoach\logs\screen-coach.log`.

```powershell
python scripts/smoke_loop.py
```

Restore `interval_seconds: 90` in `config.yaml` after the test.

- [ ] **Step 3: Commit**

```powershell
git add src/main.py scripts/smoke_loop.py
git commit -m "feat(main): worker loop with Event-based interruptible wait"
```

---

## Phase 6 — Tray

### Task 26: Create a placeholder tray icon

**Files:**
- Create: `assets/icon.png`

- [ ] **Step 1: Generate a small neutral icon**

A 64×64 dark grey filled circle is fine for v1 — deliberately indistinct. Generate it with Pillow:

```powershell
python -c @"
from PIL import Image, ImageDraw
img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.ellipse((8, 8, 56, 56), fill=(60, 60, 60, 255))
img.save('assets/icon.png')
print('icon.png generated')
"@
```

- [ ] **Step 2: Commit**

```powershell
git add assets/icon.png
git commit -m "chore(assets): placeholder neutral icon"
```

---

### Task 27: Implement `tray.py` and wire it from a new `__main__` block in `main.py`

**Files:**
- Create: `src/tray.py`
- Modify: `src/main.py` (add `__main__` entry)

- [ ] **Step 1: Write `tray.py`**

```python
# src/tray.py
from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path
from typing import Callable

import pystray
from PIL import Image

from src.config import Config
from src import main as session
from src import notifier

log = logging.getLogger(__name__)

ICON_PATH = Path(__file__).resolve().parent.parent / "assets" / "icon.png"


def _status_text(cfg: Config) -> str:
    s = session.get_status()
    state_str = "Running" if s.running else "Idle"
    last_alert = (
        time.strftime("%H:%M:%S", time.localtime(s.last_alert_at))
        if s.last_alert_at
        else "none this session"
    )
    err = f" · err: {s.last_error}" if s.last_error else ""
    return (
        f"{state_str} · cycles: {s.cycles} · "
        f"cost: ${s.cost:.3f} · last alert: {last_alert}{err}"
    )


def build_icon(cfg: Config) -> pystray.Icon:
    image = Image.open(ICON_PATH)

    def on_start(icon: pystray.Icon, item) -> None:
        try:
            session.start_session(cfg)
        except Exception as e:
            log.exception("start_session failed")

    def on_stop(icon: pystray.Icon, item) -> None:
        try:
            session.stop_session()
        except Exception:
            log.exception("stop_session failed")

    def on_test(icon: pystray.Icon, item) -> None:
        try:
            notifier.send_test_message(cfg)
        except Exception:
            log.exception("send_test_message failed")

    def on_status(icon: pystray.Icon, item) -> None:
        # pystray on Windows doesn't render text panels — show the status as the
        # icon's tooltip by updating the icon title. The teacher hovers to read.
        icon.title = _status_text(cfg)

    def on_quit(icon: pystray.Icon, item) -> None:
        try:
            session.stop_session()
        finally:
            icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Start session", on_start),
        pystray.MenuItem("Stop session", on_stop),
        pystray.MenuItem("Send test alert", on_test),
        pystray.MenuItem("Status (hover for details)", on_status),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", on_quit),
    )

    icon = pystray.Icon(
        name="ScreenCoach",
        icon=image,
        title="Screen Coach · Idle",
        menu=menu,
    )

    # Background thread to refresh the tooltip (icon.title) once per second so hover is current.
    def _tooltip_refresh() -> None:
        while True:
            try:
                icon.title = _status_text(cfg)
            except Exception:
                pass
            time.sleep(1.0)

    threading.Thread(target=_tooltip_refresh, daemon=True, name="tooltip-refresh").start()

    return icon


def run(cfg: Config) -> None:
    icon = build_icon(cfg)
    icon.run()
```

- [ ] **Step 2: Add the `__main__` entry to `src/main.py`**

Append to `src/main.py`:

```python
def _main() -> int:
    from pathlib import Path
    from src.logging_setup import install_logging
    from src.config import load_config, ConfigError
    from src.tray import run

    install_logging()
    try:
        cfg = load_config(Path("config.yaml"))
    except ConfigError as e:
        log.error("config invalid: %s", e)
        # Show a minimal tray that exposes the error in its tooltip
        # (deferred — for v1, just exit so the teacher sees the log)
        return 2

    run(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
```

- [ ] **Step 3: Smoke test the tray**

```powershell
python -m src.main
```

Expected: A small grey-dot icon appears in the system tray. Right-click it; you see the five menu items.

Test each:
- `Send test alert` → message arrives on phone.
- `Start session` → after 90s, log shows cycles incrementing; if you introduce an error on screen, you receive an alert.
- Hover the tray icon → tooltip shows "Running · cycles: N · cost: $X.XXX · ...".
- `Stop session` → tooltip flips to "Idle".
- `Quit` → tray icon disappears, process exits.

- [ ] **Step 4: Drag the icon into the overflow tray**

In Windows 11: right-click the taskbar → Taskbar settings → System tray icons → Other system tray icons → set `ScreenCoach` (or `python.exe` if not yet packaged) to **Off**. Confirm the icon now lives in the small `^` overflow popup, not the always-visible row.

Then start a fake Google Meet "share entire screen" to a second device or another window, and verify the tray icon is invisible in the shared stream.

- [ ] **Step 5: Commit**

```powershell
git add src/tray.py src/main.py
git commit -m "feat(tray): pystray icon, menu, hover-tooltip status"
```

---

## Phase 7 — Packaging and acceptance

### Task 28: Convert `icon.png` to `icon.ico` for PyInstaller

**Files:**
- Create: `assets/icon.ico`

- [ ] **Step 1: Generate the .ico**

```powershell
python -c @"
from PIL import Image
img = Image.open('assets/icon.png')
img.save('assets/icon.ico', sizes=[(16,16),(32,32),(48,48),(64,64)])
print('icon.ico generated')
"@
```

- [ ] **Step 2: Commit**

```powershell
git add assets/icon.ico
git commit -m "chore(assets): generate icon.ico for PyInstaller"
```

---

### Task 29: PyInstaller build

**Files:**
- Create: `screen-coach.spec` (generated by PyInstaller)

- [ ] **Step 1: Build a one-file noconsole executable**

```powershell
pyinstaller --noconsole --onefile --icon=assets/icon.ico --add-data "assets/icon.png;assets" --name ScreenCoach src/main.py
```

Expected: `dist/ScreenCoach.exe` is produced (~30–60 MB).

Note: PyInstaller's `--add-data` syntax uses `;` on Windows. The `ICON_PATH` in `tray.py` finds the asset relative to the script's parent dir; when frozen, this becomes `sys._MEIPASS`. Adjust the icon-loading code if the bundled exe can't find the asset:

If the icon fails to load in the bundled exe, update `src/tray.py`:

```python
def _icon_path() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "assets" / "icon.png"
    return Path(__file__).resolve().parent.parent / "assets" / "icon.png"

ICON_PATH = _icon_path()
```

- [ ] **Step 2: Smoke test the built exe**

Run `dist\ScreenCoach.exe` from File Explorer (double-click) and from a fresh PowerShell window. Both should:
- Show the tray icon.
- Show no console window.
- Show no taskbar entry.

Right-click the tray icon, send a test alert — message arrives on phone.

- [ ] **Step 3: Commit (excluding `dist/` and `build/`)**

```powershell
git add screen-coach.spec
git commit -m "build: PyInstaller spec for noconsole onefile build"
```

---

### Task 30: Write the README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Write the README**

```markdown
# Screen Coach

A stealth Windows tray tool that watches your live Python lesson on CodeSignal and pings your phone via Telegram when there's an error or a clear next step.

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

### 1. Install the executable

Either run `dist\ScreenCoach.exe` directly or, for development, `python -m src.main` from this folder.

### 2. Create a Telegram bot

1. On Telegram, open `@BotFather` and send `/newbot`. Follow the prompts. Copy the bot token (looks like `123456789:ABCdef…`).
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
2. Scroll to "System tray icons" → "Other system tray icons".
3. Find `ScreenCoach` and toggle it **Off**.

The icon now lives in the small `^` overflow tray. Students sharing your desktop won't see it.

## Using it during a lesson

1. Open `Screen Coach.exe` (or run `python -m src.main`).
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

Tests:
```powershell
.venv\Scripts\Activate.ps1
pytest -v
```

Prompt tuning:
```powershell
python scripts/tune_analyser.py
```

Smoke test the full loop:
```powershell
python scripts/smoke_loop.py
```
```

- [ ] **Step 2: Commit**

```powershell
git add README.md
git commit -m "docs: README with setup, usage, troubleshooting"
```

---

### Task 31: Final acceptance test — full mock lesson

This is the formal sign-off. Run all 12 acceptance criteria from §10 of the design doc.

- [ ] **Step 1: Reset to clean state**

```powershell
# Make sure config has interval_seconds: 90
notepad config.yaml
```

Start fresh: kill any running Screen Coach process. Open the built `dist\ScreenCoach.exe`.

- [ ] **Step 2: Run the 12 acceptance criteria**

| # | Criterion | How to verify | Pass? |
|---|---|---|---|
| 1 | No console window, no taskbar entry | Look at the running app. Only tray icon visible. | |
| 2 | Captures every interval_seconds | Wait 3 minutes. Status tooltip shows cycles increasing. | |
| 3 | At most one Telegram message per cycle | Check phone history. No double-sends. | |
| 4 | New issue → alert within one cycle | Introduce an obvious error. Within ≤105s, alert arrives. | |
| 5 | Persistent issue → no repeats until `repeat_after_seconds` | Leave the error in place. Confirm only one alert in the first 5 minutes. | |
| 6 | After `repeat_after_seconds`, resurfaces with "Still:" | Leave the error for 6+ minutes. A second message with "Still: ..." arrives. | |
| 7 | Resolved issue → no further alerts | Fix the error. No more messages about it. | |
| 8 | Style issues never alert | Add deliberately ugly but valid code (e.g. `x=1;y=2` on one line). No alert fires. | |
| 9 | API/network error → cycle skipped, loop continues | Disconnect from internet for 90s. Reconnect. Log shows "analyser API error" but app keeps running. | |
| 10 | Every fired alert is actionable | Sample 5 alerts from this lesson. Each contains a verb-led instruction or a code fragment. | |
| 11 | State only mutates after successful Telegram send | (Verified by unit test #7 — confirm `pytest -v` shows it passing) | |
| 12 | Cost estimate within ±10% of actual invoice | After the lesson, check the Anthropic console. Compare to the tray's final cost. | |
| 13 | Tray invisible during "share entire screen" | Start a Meet "share entire screen" to a second device. Confirm icon is in overflow tray and not visible in the stream. | |

- [ ] **Step 3: If any criterion fails, fix and re-run**

Open a new branch, fix, commit, re-test the failing criterion.

- [ ] **Step 4: Tag the v1 release**

```powershell
git tag -a v1.0.0 -m "Screen Coach v1.0.0 — acceptance criteria 1-13 passing"
```

---

## Self-Review

**1. Spec coverage check** — every section of the design doc maps to at least one task:

- §1 Purpose → covered by the system (no specific task).
- §2 Decisions → encoded across tasks (Opus 4.7 in Task 11; CodeSignal-tuned prompt in Task 8; tray + overflow in Task 27 + README; cadence default in Task 3; bifurcated alert tone in Task 8; code fragments in Task 8 + Task 14; alert manager pure-functional in Tasks 16–22).
- §3 Architecture / threading → Task 24 + 25 + 27.
- §4.1 Capture → Task 7.
- §4.2 Analyser → Tasks 8–13.
- §4.3 Alerts → Tasks 15–22.
- §4.4 Notifier → Task 14.
- §4.5 Tray → Tasks 26 + 27.
- §4.6 Config → Tasks 3, 4, 5.
- §5 System prompt → Task 8.
- §6 Per-cycle flow with error fences → Task 24.
- §7 Config validation → Task 5.
- §8 Build phases → maps 1:1 onto Tasks 0–31.
- §9 Tests → Tasks 4, 9, 15, 17, 19, 21, 22, 23.
- §10 Acceptance criteria → Task 31.
- §11 Known limits → README troubleshooting (Task 30).
- §12 Out of scope → not in plan (correctly).
- §13 Project layout → Tasks 1, 6, 7, 8, 14, 16, 23, 24, 27.
- §14 Dependencies → Task 2.

**2. Placeholder scan:** No "TBD", "TODO", or "fill in" appears in tasks. Every code step shows complete code.

**3. Type consistency:** `Analysis`, `Usage`, `OpenIssue`, `Decision`, `Config`, `Capture`, `SessionState` are defined once each and referred to with consistent signatures across tasks. `normalize_fingerprint`, `decide`, `age_absent_issues` are referenced with consistent argument lists.

**4. Scope:** This is one focused implementation plan for one app. No decomposition needed.
