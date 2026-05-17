from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path

import pystray
from PIL import Image

from src.config import Config
from src import main as session
from src import notifier

log = logging.getLogger(__name__)


def _icon_path() -> Path:
    # PyInstaller bundles assets into sys._MEIPASS at runtime
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "assets" / "icon.png"
    return Path(__file__).resolve().parent.parent / "assets" / "icon.png"


def _status_text() -> str:
    s = session.get_status()
    state_str = "Running" if s.running else "Idle"
    last_alert = (
        time.strftime("%H:%M:%S", time.localtime(s.last_alert_at))
        if s.last_alert_at
        else "none this session"
    )
    err = f" · err: {s.last_error}" if s.last_error else ""
    return (
        f"Screen Coach · {state_str} · cycles: {s.cycles} · "
        f"cost: ${s.cost:.3f} · last alert: {last_alert}{err}"
    )


def build_icon(cfg: Config) -> pystray.Icon:
    image = Image.open(_icon_path())

    def on_start(icon: pystray.Icon, item) -> None:
        try:
            session.start_session(cfg)
        except Exception:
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
        icon.title = _status_text()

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

    def _tooltip_refresh() -> None:
        while True:
            try:
                icon.title = _status_text()
            except Exception:
                pass
            time.sleep(1.0)

    threading.Thread(target=_tooltip_refresh, daemon=True, name="tooltip-refresh").start()

    return icon


def run(cfg: Config) -> None:
    icon = build_icon(cfg)
    icon.run()
