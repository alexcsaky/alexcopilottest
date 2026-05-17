"""Run the full Screen Coach loop for a short test without the tray.

Requires real credentials in config.yaml. For fast iteration, temporarily
lower interval_seconds in config.yaml to 30 before running this.
"""
from __future__ import annotations

import time
from pathlib import Path

from src.config import load_config
from src.logging_setup import install_logging
from src.main import start_session, stop_session, get_status


def main() -> int:
    install_logging()
    cfg = load_config(Path("config.yaml"))
    start_session(cfg)
    try:
        for _ in range(20):  # up to ~10 minutes at 30s cadence
            time.sleep(15)
            s = get_status()
            print(
                f"running={s.running} cycles={s.cycles} "
                f"cost=${s.cost:.4f} "
                f"last_alert={s.last_alert_at} "
                f"err={s.last_error}"
            )
    finally:
        stop_session()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
