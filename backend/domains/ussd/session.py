"""USSD session store.

In-memory, one process only. Sessions are lost when the server restarts and are not shared between workers.
When that happens the caller is told the session expired and starts again. For several workers or zero-downtime
restarts, replace this class with one backed by Redis or DynamoDB (same four methods).
No phone number or answer text is kept here, only the position in the menu.
"""
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field


@dataclass
class UssdSession:
    id: str
    owner: str  # a hash of the phone number, so another caller cannot take over this session id
    stack: list = field(default_factory=lambda: ["main"])
    page: int = 0
    pages: list = field(default_factory=list)  # pages of the answer being read (at most a few hundred characters)
    steps: int = 0  # how many inputs have been handled. Used to spot repeated and out-of-order callbacks
    last: str = ""  # the last reply, resent if the gateway repeats a request
    touched: float = 0.0


class SessionStore:
    def __init__(self, ttl: float = 300, max_sessions: int = 20000, clock=time.monotonic):
        self.ttl, self.max_sessions, self.clock = ttl, max_sessions, clock
        self._items: OrderedDict[str, UssdSession] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, session_id: str) -> UssdSession | None:
        with self._lock:
            session = self._items.get(session_id)
            if session is None:
                return None
            if self.clock() - session.touched > self.ttl:
                del self._items[session_id]
                return None
            return session

    def put(self, session: UssdSession) -> None:
        with self._lock:
            session.touched = self.clock()
            self._items[session.id] = session
            self._items.move_to_end(session.id)
            if len(self._items) > self.max_sessions:
                self._purge_locked()
                while len(self._items) > self.max_sessions:
                    self._items.popitem(last=False)  # the least recently used

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._items.pop(session_id, None)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def _purge_locked(self) -> None:
        now = self.clock()
        for key in [k for k, s in self._items.items() if now - s.touched > self.ttl]:
            del self._items[key]
