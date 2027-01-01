"""Cooperative job registry supporting progress notifications and cancellation."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class JobHandle:
    job_id: str
    cancel_event: threading.Event = field(default_factory=threading.Event)
    accept_event: threading.Event = field(default_factory=threading.Event)

    def cancel(self) -> None:
        self.cancel_event.set()

    def is_cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def accept(self) -> None:
        self.accept_event.set()

    def is_accepted(self) -> bool:
        return self.accept_event.is_set()


class JobRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, JobHandle] = {}

    def register(self, job_id: str) -> JobHandle:
        handle = JobHandle(job_id=job_id)
        with self._lock:
            self._jobs[job_id] = handle
        return handle

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            handle = self._jobs.get(job_id)
        if handle is None:
            return False
        handle.cancel()
        return True

    def accept(self, job_id: str) -> bool:
        with self._lock:
            handle = self._jobs.get(job_id)
        if handle is None:
            return False
        handle.accept()
        return True

    def cancel_all(self) -> None:
        """Signal cancellation to every currently registered cooperative job."""
        with self._lock:
            handles = tuple(self._jobs.values())
        for handle in handles:
            handle.cancel()

    def active_count(self) -> int:
        with self._lock:
            return len(self._jobs)

    def finish(self, job_id: str) -> None:
        with self._lock:
            self._jobs.pop(job_id, None)
