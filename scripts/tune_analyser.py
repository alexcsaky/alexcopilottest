"""Run the analyser against three fixture screenshots and print results.

Use this to tune SYSTEM_PROMPT until each fixture produces the expected output.
You provide the fixtures by capturing real CodeSignal screens:
  tests/fixtures/screen_clean.png       - correct partially-written code, no errors
  tests/fixtures/screen_error.png       - code with a deliberate Python error visible
  tests/fixtures/screen_next_step.png   - clean editor, Requirements panel shows an
                                          unstarted step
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
    "screen_error.png": "issue_present=True, type=error, with actionable fix",
    "screen_next_step.png": "issue_present=True, type=next_step, with code fragment",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()

    cfg = load_config(Path(args.config))
    fixtures = Path("tests/fixtures")
    missing = []
    for name, expected in EXPECTED.items():
        p = fixtures / name
        if not p.exists():
            missing.append(p)
            continue
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        a = analyse(b64, cfg)
        print(f"\n--- {name} (expected: {expected}) ---")
        print(f"  issue_present: {a.issue_present}")
        print(f"  type:          {a.type}")
        print(f"  message:       {a.message}")
        print(f"  fingerprint:   {a.fingerprint}")
        print(
            f"  usage:         in={a.usage.input_tokens} "
            f"cached={a.usage.cached_input_tokens} "
            f"out={a.usage.output_tokens}"
        )

    if missing:
        print("\nMissing fixtures (create these with real CodeSignal screenshots):")
        for p in missing:
            print(f"  - {p}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
