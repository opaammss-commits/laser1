"""Cooperative job registry supporting progress notifications and cancellation."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class JobHandle:
    job_id: str
    cancel_event: threading.Event = field(default_factory=threading.Event)
    accept_event: threading.Event = field(default_factory=threading.Event)
    acceptance_window: threading.Event = field(default_factory=threading.Event)
    accepted_snapshot_sequence: int | None = None
    _acceptance_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def cancel(self) -> None:
        self.cancel_event.set()

    def is_cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def enable_acceptance(self) -> None:
        with self._acceptance_lock:
            self.acceptance_window.set()

    def disable_acceptance(self) -> None:
        with self._acceptance_lock:
            self.acceptance_window.clear()

    def close_acceptance_and_get_sequence(self) -> int | None:
        """Atomically close the acceptance window and return any accepted snapshot."""
        with self._acceptance_lock:
            self.acceptance_window.clear()
            return self.accepted_snapshot_sequence if self.accept_event.is_set() else None

    def accept(self, snapshot_sequence: int) -> bool:
        with self._acceptance_lock:
            if not self.acceptance_window.is_set() or self.accept_event.is_set():
                return False
            self.accepted_snapshot_sequence = snapshot_sequence
            self.accept_event.set()
            return True

    def is_accepted(self) -> bool:
        return self.accept_event.is_set()

    def get_accepted_snapshot_sequence(self) -> int | None:
        return self.accepted_snapshot_sequence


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

    def accept(self, job_id: str, snapshot_sequence: int) -> bool:
        with self._lock:
            handle = self._jobs.get(job_id)
        if handle is None:
            return False
        return handle.accept(snapshot_sequence)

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
