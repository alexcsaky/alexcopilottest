from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable, Optional

from src.analyser import Analysis


@dataclass(frozen=True)
class OpenIssue:
    message: str
    type: str
    last_alerted_at: float
    cycles_absent: int


@dataclass(frozen=True)
class Decision:
    send_message: Optional[str]
    update_fn: Optional[Callable[[dict], dict]]


def normalize_fingerprint(fp: str) -> str:
    """Lowercase, strip leading/trailing punctuation, collapse whitespace.

    Dashes and underscores are treated like spaces so 'missing-colon' and
    'missing colon' collide.
    """
    cleaned = fp.lower().strip(" .,;:!?-_")
    cleaned = cleaned.replace("-", " ").replace("_", " ")
    return " ".join(cleaned.split())


def decide(
    analysis: Analysis,
    state: dict,
    now: float,
    repeat_after_seconds: float,
) -> Decision:
    """Pure. Return what to send and how state should mutate on send success."""
    if not analysis.issue_present:
        return Decision(send_message=None, update_fn=None)

    key = normalize_fingerprint(analysis.fingerprint or "")
    if not key:
        return Decision(send_message=None, update_fn=None)

    existing = state.get(key)
    if existing is None:
        message = analysis.message
        type_ = analysis.type

        def _apply_new(s: dict) -> dict:
            new = dict(s)
            new[key] = OpenIssue(
                message=message,
                type=type_,
                last_alerted_at=now,
                cycles_absent=0,
            )
            return new

        return Decision(send_message=message, update_fn=_apply_new)

    elapsed = now - existing.last_alerted_at
    if elapsed >= repeat_after_seconds:
        def _apply_reminder(s: dict) -> dict:
            new = dict(s)
            new[key] = replace(existing, last_alerted_at=now, cycles_absent=0)
            return new

        return Decision(
            send_message=f"Still: {existing.message}", update_fn=_apply_reminder
        )

    # Within window: silent, but still reset cycles_absent
    def _apply_silent(s: dict) -> dict:
        new = dict(s)
        new[key] = replace(existing, cycles_absent=0)
        return new

    return Decision(send_message=None, update_fn=_apply_silent)


def age_absent_issues(
    state: dict,
    reported_fingerprint: Optional[str],
    resolve_after_absent_cycles: int,
) -> dict:
    """Increment cycles_absent for non-reported issues; drop any at threshold."""
    reported_key = normalize_fingerprint(reported_fingerprint) if reported_fingerprint else None
    new: dict = {}
    for key, oi in state.items():
        if key == reported_key:
            new[key] = oi
            continue
        next_absent = oi.cycles_absent + 1
        if next_absent >= resolve_after_absent_cycles:
            continue
        new[key] = replace(oi, cycles_absent=next_absent)
    return new
