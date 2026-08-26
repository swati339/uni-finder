from datetime import datetime
from typing import Awaitable, Callable, Protocol


class SchedulerPort(Protocol):
    """Schedules jobs to run at a future time, surviving process restarts.

    The work callback is process-wide and must be wired via
    `register_callback` once at startup (before `start()`) - a persisted job
    only carries a job_id and a run time, not a closure.
    """

    def register_callback(self, callback: Callable[[str], Awaitable[None]]) -> None: ...

    def schedule(self, job_id: str, run_at: datetime) -> None: ...

    def cancel(self, job_id: str) -> None: ...

    def start(self) -> None: ...

    def shutdown(self) -> None: ...
