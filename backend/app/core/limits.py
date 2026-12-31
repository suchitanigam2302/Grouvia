"""Simple limits, so one person cannot guess passwords, send spam or use up the Gemini quota.

The counts live in memory. That is enough because the app is exactly one process. A restart
clears them.
"""

import time
from collections import deque
from threading import Lock


class TooManyRequestsError(Exception):
    pass


class Limit:
    """Allows a number of actions per key in a sliding time window."""

    def __init__(self, count: int, minutes: int, message: str):
        self.count, self.seconds, self.message = count, minutes * 60, message
        self._times: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(self, key: object) -> None:
        """Fail if the limit is reached, without counting."""
        with self._lock:
            if len(self._recent(str(key))) >= self.count:
                raise TooManyRequestsError(self.message)

    def add(self, key: object) -> None:
        with self._lock:
            self._recent(str(key)).append(time.monotonic())

    def use(self, key: object) -> None:
        """Check and count in one step, so parallel requests cannot pass together."""
        with self._lock:
            times = self._recent(str(key))
            if len(times) >= self.count:
                raise TooManyRequestsError(self.message)
            times.append(time.monotonic())

    def clear(self) -> None:
        with self._lock:
            self._times.clear()

    def _recent(self, key: str) -> deque[float]:
        start = time.monotonic() - self.seconds
        if len(self._times) > 10_000:  # forget old keys, so the memory cannot fill up
            self._times = {k: t for k, t in self._times.items() if t and t[-1] > start}
        times = self._times.setdefault(key, deque())
        while times and times[0] <= start:
            times.popleft()
        return times


FAILED_LOGINS = Limit(10, 15, "Too many wrong passwords. Wait 15 minutes, or reset your password.")
# For the whole site: the server cannot see a trustworthy address of the visitor.
REGISTRATIONS = Limit(60, 60, "Too many new accounts right now. Try again in an hour.")
INVITATIONS = Limit(20, 24 * 60, "You can send 20 invitations per day. Try again tomorrow.")
AI_REQUESTS = Limit(40, 60, "You used the AI a lot. Try again in an hour.")
ALL = (FAILED_LOGINS, REGISTRATIONS, INVITATIONS, AI_REQUESTS)
