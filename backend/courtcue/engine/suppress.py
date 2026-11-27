"""Duplicate suppression: a term the interpreter has just seen stays quiet.

Speakers repeat key terms constantly ("the anticoagulant… stop the
anticoagulant before surgery"). Re-flashing the same card every time is the
fastest way to make the lens a distraction, so each term gets a cooldown.
The interpreter can always pull it back explicitly (voice or swipe).
"""

from __future__ import annotations


class DuplicateSuppressor:
    def __init__(self, cooldown_s: float = 45.0):
        self.cooldown_s = cooldown_s
        self._last_shown: dict[str, float] = {}
        self.repeat_counts: dict[str, int] = {}

    def allow(self, key: str, now_s: float) -> bool:
        last = self._last_shown.get(key)
        if last is not None and now_s - last < self.cooldown_s:
            self.repeat_counts[key] = self.repeat_counts.get(key, 0) + 1
            return False
        self._last_shown[key] = now_s
        return True

    def forget(self, key: str) -> None:
        self._last_shown.pop(key, None)

    def reset(self) -> None:
        self._last_shown.clear()
        self.repeat_counts.clear()
