from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Optional
from uuid import uuid4

from src import capture, analyser, alerts, notifier
from src.config import Config
from src.context import SessionContext
from src.cost import CostMeter, OPUS_47_RATES

log = logging.getLogger(__name__)


@dataclass
class SessionStatus:
    running: bool = False
    cycles: int = 0
    last_alert_at: Optional[float] = None
    last_error: Optional[str] = None
    cost: float = 0.0


_status_lock = threading.Lock()
_status = SessionStatus()
_stop_event = threading.Event()
_worker_thread: Optional[threading.Thread] = None


def get_status() -> SessionStatus:
    with _status_lock:
        return SessionStatus(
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


def cycle(
    state: dict,
    cost_meter: CostMeter,
    cfg: Config,
    session_ctx: SessionContext,
) -> dict:
    """Run one capture -> analyse -> decide -> send sequence.

    Each stage has its own error fence; no exception escapes this function.
    State is mutated only AFTER a successful Telegram send. The
    session_ctx accumulates context_observations from the model and
    re-injects them on the next call.
    """
    cycle_id = uuid4().hex[:6]

    try:
        cap = capture.grab(cfg)
    except Exception as e:
        log.warning("capture failed (cycle=%s): %s", cycle_id, e)
        _update_status(last_error=f"capture: {e}")
        return state

    try:
        analysis = analyser.analyse(cap.b64, cfg, context=session_ctx.to_prompt_text())
    except analyser.AnalyserAPIError as e:
        log.warning("analyser API error (cycle=%s): %s", cycle_id, e)
        _update_status(last_error=f"analyser: {e}")
        return state

    cost_meter.add(analysis.usage)
    # Single lock acquisition: read + write atomically so cycles cannot be
    # lost if a future change widens the threading model.
    with _status_lock:
        _status.cycles += 1
        _status.cost = cost_meter.total()
        _status.last_error = None

    # Accumulate context observations BEFORE acting on the alert decision.
    # SessionContext handles dedup, whitespace filtering, and FIFO eviction.
    if analysis.context_observations:
        before = len(session_ctx)
        session_ctx.add(analysis.context_observations)
        added = len(session_ctx) - before
        if added > 0:
            log.info(
                "cycle=%s added %d context observation(s), total=%d",
                cycle_id, added, len(session_ctx),
            )

    decision = alerts.decide(analysis, state, time.time(), cfg.repeat_after_seconds)

    if decision.send_message is not None:
        try:
            notifier.send(decision.send_message, cfg)
            state = decision.update_fn(state)
            _update_status(last_alert_at=time.time())
        except notifier.NotifierError as e:
            log.error("telegram send failed (cycle=%s): %s", cycle_id, e)
            _update_status(last_error=f"telegram: {e}")
            # State NOT updated on send failure -> retry next cycle
            # (commit-after-send discipline). Fall through so absent issues
            # still age normally even on failed-send cycles.
    elif decision.update_fn is not None:
        # Silent-but-update case (within-window reset of cycles_absent)
        state = decision.update_fn(state)

    state = alerts.age_absent_issues(
        state,
        analysis.fingerprint if analysis.issue_present else None,
        cfg.resolve_after_absent_cycles,
    )
    return state


def _loop(cfg: Config) -> None:
    state: dict = {}
    cost_meter = CostMeter(rates=OPUS_47_RATES)
    session_ctx = SessionContext()
    log.info("session started")
    _update_status(running=True, cycles=0, last_alert_at=None, last_error=None, cost=0.0)
    try:
        while not _stop_event.is_set():
            try:
                state = cycle(state, cost_meter, cfg, session_ctx)
            except Exception:
                log.exception("unexpected error in cycle - continuing")
            if _stop_event.wait(timeout=cfg.interval_seconds):
                break
    finally:
        _update_status(running=False)
        log.info("session stopped (final context observations: %d)", len(session_ctx))


def start_session(cfg: Config) -> None:
    global _worker_thread
    if _worker_thread is not None and _worker_thread.is_alive():
        log.warning("start_session called but worker already running")
        return
    _stop_event.clear()
    _worker_thread = threading.Thread(
        target=_loop, args=(cfg,), daemon=True, name="screen-coach-loop"
    )
    _worker_thread.start()


def stop_session() -> None:
    global _worker_thread
    _stop_event.set()
    if _worker_thread is not None:
        _worker_thread.join(timeout=5.0)
        _worker_thread = None


def _find_config() -> "Path | None":
    """Look for config.yaml in standard locations.

    Search order:
      1. ./config.yaml (cwd) - dev convenience
      2. <exe_dir>/config.yaml - portable bundle alongside ScreenCoach.exe
      3. %LOCALAPPDATA%/ScreenCoach/config.yaml - Windows-standard user config
    Returns the first match, or None if nothing is found.
    """
    import os
    import sys
    from pathlib import Path

    candidates: list[Path] = []
    candidates.append(Path.cwd() / "config.yaml")
    if getattr(sys, "frozen", False):
        # Bundled by PyInstaller; sys.executable points at the exe itself
        candidates.append(Path(sys.executable).resolve().parent / "config.yaml")
    else:
        # Dev: look in the project root (parent of the src/ package)
        candidates.append(Path(__file__).resolve().parent.parent / "config.yaml")
    appdata = os.environ.get("LOCALAPPDATA")
    if appdata:
        candidates.append(Path(appdata) / "ScreenCoach" / "config.yaml")

    for p in candidates:
        if p.exists():
            return p
    return None


def _main() -> int:
    from pathlib import Path
    from src.logging_setup import install_logging
    from src.config import load_config, ConfigError
    from src.tray import run

    install_logging()
    cfg_path = _find_config()
    if cfg_path is None:
        log.error(
            "config.yaml not found. Looked in: cwd, exe directory, "
            "and %%LOCALAPPDATA%%/ScreenCoach/. Copy config.example.yaml to "
            "one of these locations and fill in your secrets."
        )
        return 2
    try:
        cfg = load_config(cfg_path)
    except ConfigError as e:
        log.error("config invalid (%s): %s", cfg_path, e)
        return 2
    log.info("loaded config from %s", cfg_path)

    run(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
