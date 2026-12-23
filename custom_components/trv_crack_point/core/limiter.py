"""Onboard temperature limit: a slow ratchet on the valve opening (pure).

applied = min(mapped, cap). At or above the limit the cap drops by one step (1 %, more for a wide valve range) per interval (the
first drop is immediate), never below the closed position. At or below limit - margin the cap
rises by one step per interval (the first rise one interval after entering that zone) until it no
longer limits. In between, and when the raw temperature is unknown, the cap is frozen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Limiter:
    cap: int | None = None
    last_step_at: float | None = None
    release_since: float | None = None

    def update(
        self,
        now: float,
        raw: float | None,
        limit: float,
        margin: float,
        step_interval_s: float,
        mapped: int,
        closed: int,
        step: int = 1,
    ) -> int | None:
        """Advance the ratchet for the current time and temperature; return the cap."""
        if raw is None:
            self.release_since = None
            return self.cap

        if raw >= limit:
            self.release_since = None
            current = mapped if self.cap is None else min(self.cap, mapped)
            if current <= closed:
                # Already at the floor: pin the cap there so later demand can't reopen.
                self.cap = closed
                return self.cap
            if self.last_step_at is None or now - self.last_step_at >= step_interval_s:
                self.cap = max(closed, current - step)
                self.last_step_at = now
            return self.cap

        if raw <= limit - margin:
            if self.cap is None:
                self.release_since = None
                return None
            if self.release_since is None:
                self.release_since = now
            since = self.release_since
            if self.last_step_at is not None:
                since = max(since, self.last_step_at)
            if now - since >= step_interval_s:
                new_cap = self.cap + step
                self.last_step_at = now
                self.cap = None if new_cap >= mapped else new_cap
            return self.cap

        # Between release and limit: hold.
        self.release_since = None
        return self.cap

    def is_limiting(self, mapped: int) -> bool:
        return self.cap is not None and self.cap < mapped

    def reset(self) -> None:
        self.cap = None
        self.last_step_at = None
        self.release_since = None

    def to_dict(self) -> dict[str, Any]:
        return {"cap": self.cap, "last_step_at": self.last_step_at}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Limiter":
        data = data or {}
        return cls(cap=data.get("cap"), last_step_at=data.get("last_step_at"))
