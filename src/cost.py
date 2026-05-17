from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock

from src.analyser import Usage


@dataclass(frozen=True)
class Rates:
    input_per_mtok: float
    cached_per_mtok: float
    output_per_mtok: float


# Claude Opus 4.7 rate card (USD per million tokens).
# cached_per_mtok is the effective average rate; in practice after the first
# cycle of a session we are almost entirely paying the read-cache rate ($1.50).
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
