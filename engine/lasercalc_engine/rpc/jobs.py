"""Cooperative job registry supporting progress notifications and cancellation."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class JobHandle:
    job_id: str
    cancel_event: threading.Event = field(default_factory=threading.Event)
    _snapshot_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    latest_snapshot_sequence: int | None = None
    latest_snapshot_strategy: str | None = None
    latest_snapshot_complete: bool = False
    accepted_snapshot_strategy: str | None = None
    acceptance_open: bool = True
    published_snapshots: dict[int, tuple[str, bool]] = field(default_factory=dict, repr=False)

    def publish_snapshot(self, sequence: int, strategy: str, complete: bool) -> None:
        with self._snapshot_lock:
            self.latest_snapshot_sequence = sequence
            self.latest_snapshot_strategy = strategy
            self.latest_snapshot_complete = complete
            self.published_snapshots[sequence] = (strategy, complete)

    def accept_snapshot(self, sequence: int) -> tuple[bool, str | None]:
        with self._snapshot_lock:
            if not self.acceptance_open:
                return False, self.accepted_snapshot_strategy
            if self.accepted_snapshot_strategy is not None:
                return False, self.accepted_snapshot_strategy
            published = self.published_snapshots.get(sequence)
            if published is None or not published[1]:
                return False, None
            self.accepted_snapshot_strategy = published[0]
            return True, self.accepted_snapshot_strategy

    def accepted_strategy(self) -> str | None:
        with self._snapshot_lock:
            return self.accepted_snapshot_strategy

    def finalize_acceptance(self) -> str | None:
        """Atomically close the approval window and return the accepted strategy."""
        with self._snapshot_lock:
            self.acceptance_open = False
            return self.accepted_snapshot_strategy

    def cancel(self) -> None:
        self.cancel_event.set()

    def is_cancelled(self) -> bool:
        return self.cancel_event.is_set()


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

    def accept_snapshot(self, job_id: str, sequence: int) -> tuple[bool, str | None]:
        with self._lock:
            handle = self._jobs.get(job_id)
        if handle is None:
            return False, None
        return handle.accept_snapshot(sequence)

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
