from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable


DEFAULT_MAX_OBSERVATIONS = 20

_PREAMBLE = (
    "Context from earlier in this lesson (use as background, but trust "
    "the current screenshot if it contradicts these):"
)


@dataclass
class SessionContext:
    """Per-session running notebook of observations the model has made.

    Pure container with dedup + FIFO eviction. No I/O, no clock. The worker
    thread is the only writer; nothing else needs to read it concurrently in
    v1, so no lock is used.
    """

    observations: list[str] = field(default_factory=list)
    max_observations: int = DEFAULT_MAX_OBSERVATIONS

    def add(self, new_obs: Iterable[str]) -> None:
        """Add new observations. Skips empty/whitespace and exact duplicates.

        Order-preserving: appended in arrival order. When the cap is exceeded,
        oldest entries are dropped first (FIFO).
        """
        for obs in new_obs:
            if not isinstance(obs, str):
                continue
            cleaned = obs.strip()
            if not cleaned:
                continue
            if cleaned in self.observations:
                continue
            self.observations.append(cleaned)
        if len(self.observations) > self.max_observations:
            # Keep the most recent N
            self.observations = self.observations[-self.max_observations :]

    def to_prompt_text(self) -> str:
        """Render the context as a text block to inject before the screenshot.

        Returns an empty string if no observations are stored yet, so the
        caller can skip the text block entirely for the first cycle.
        """
        if not self.observations:
            return ""
        lines = [_PREAMBLE]
        for o in self.observations:
            lines.append(f"- {o}")
        return "\n".join(lines)

    def __len__(self) -> int:
        return len(self.observations)
