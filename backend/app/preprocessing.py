"""Causal 1 Hz water-level preprocessing shared by monitoring and future inference."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from math import isnan
from statistics import median

MAX_GAP = 2
WINDOW = 3
# The preceding median used by the rate can depend on a forward-filled slot.
LOOKBACK_SECONDS = WINDOW + MAX_GAP + 1


@dataclass(frozen=True)
class FilteredLevel:
    filled: float | None
    filtered: float | None
    imputed: bool = False
    rate: float | None = None
    reset: bool = False


class CausalMedian:
    """Replicate ffill(limit=2), followed by a segmented rolling median."""

    def __init__(self):
        self.window = deque(maxlen=WINDOW)
        self.last_raw = None
        self.missing = 0

    def push(self, raw: float | None) -> FilteredLevel:
        if raw is not None and isnan(raw):
            raw = None
        if raw is None:
            self.missing += 1
            filled = self.last_raw if self.missing <= MAX_GAP else None
        else:
            self.last_raw = filled = raw
            self.missing = 0
        if filled is None:
            self.window.clear()
            return FilteredLevel(None, None)
        self.window.append(filled)
        return FilteredLevel(filled, median(self.window), imputed=raw is None)


class AcquisitionFilter:
    """Accept chronological acquisitions, using the first one per UTC second."""

    def __init__(self):
        self.filter = CausalMedian()
        self.second: int | None = None
        self.boot: str | None = None
        self.previous: float | None = None

    def push(self, timestamp: datetime, raw: float | None, boot: str | None = None) -> FilteredLevel:
        second = int(timestamp.replace(microsecond=0).timestamp())
        if self.second is not None and second < self.second:
            raise ValueError("Acquisitions must be processed in timestamp order")
        reboot = bool(self.boot and boot and self.boot != boot)
        gap = 0 if self.second is None else second - self.second - 1
        reset = reboot or gap > MAX_GAP
        if reset:
            self.filter = CausalMedian()
            self.previous = None
        elif self.second == second:
            self.boot = boot
            return FilteredLevel(None, None)
        else:
            for _ in range(gap):
                self.previous = self.filter.push(None).filtered
        self.boot = boot
        result = self.filter.push(raw)
        rate = None
        # Imputed slots can warm the filter, but cannot publish a physical rate.
        if result.filtered is not None and not result.imputed and self.previous is not None:
            rate = round(60 * (result.filtered - self.previous), 2) or 0.0
        self.previous = result.filtered
        self.second = second
        return FilteredLevel(result.filled, result.filtered, result.imputed, rate, reset)
