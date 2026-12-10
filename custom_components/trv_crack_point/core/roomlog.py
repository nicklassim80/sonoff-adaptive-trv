"""Rolling 4-hour room log: one line per regulation cycle plus event lines (pure)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

WINDOW_S = 4 * 3600


@dataclass
class RoomLog:
    window_s: float = WINDOW_S
    lines: list[dict[str, Any]] = field(default_factory=list)

    def cycle(self, now: float, data: dict[str, Any]) -> None:
        self._add({"t": now, "kind": "cycle", **data}, now)

    def event(self, now: float, message: str, source: str | None = None) -> None:
        line: dict[str, Any] = {"t": now, "kind": "event", "message": message}
        if source:
            line["source"] = source
        self._add(line, now)

    def _add(self, line: dict[str, Any], now: float) -> None:
        self.lines.append(line)
        self.trim(now)

    def trim(self, now: float) -> None:
        cutoff = now - self.window_s
        while self.lines and self.lines[0]["t"] < cutoff:
            self.lines.pop(0)

    @property
    def last(self) -> dict[str, Any] | None:
        return self.lines[-1] if self.lines else None

    def last_cycle(self) -> dict[str, Any] | None:
        for line in reversed(self.lines):
            if line["kind"] == "cycle":
                return line
        return None

    def to_dict(self) -> dict[str, Any]:
        return {"lines": list(self.lines)}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "RoomLog":
        return cls(lines=list((data or {}).get("lines", [])))
