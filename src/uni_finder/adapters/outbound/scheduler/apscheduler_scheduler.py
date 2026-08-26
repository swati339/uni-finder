"""APScheduler-backed scheduler with a Postgres jobstore so scheduled sends
survive process restarts. APScheduler persists jobs as a reference to a
module-level callable plus args - not a closure - so the actual work
callback must be re-registered every time the process starts, via
`register_callback`, *before* `start()`. Otherwise a job persisted from a
previous run would fire into an empty callback and crash.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Awaitable, Callable

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.background import BackgroundScheduler

from uni_finder.config.settings import settings

_registered_callback: Callable[[str], Awaitable[None]] | None = None


def _run_callback(job_id: str) -> None:
    if _registered_callback is None:
        raise RuntimeError(
            "No callback registered with the scheduler - call register_callback() "
            "before start()"
        )
    asyncio.run(_registered_callback(job_id))


class APSchedulerAdapter:
    def __init__(self, database_url: str | None = None) -> None:
        url = database_url or settings.database_url
        self._scheduler = BackgroundScheduler(
            jobstores={"default": SQLAlchemyJobStore(url=url, tablename="scheduled_jobs")},
            timezone="UTC",
        )

    def register_callback(self, callback: Callable[[str], Awaitable[None]]) -> None:
        """Must be called once per process, before start(), so jobs persisted
        from a prior run have something to fire into on restart."""
        global _registered_callback
        _registered_callback = callback

    def schedule(self, job_id: str, run_at: datetime) -> None:
        self._scheduler.add_job(
            _run_callback,
            "date",
            run_date=run_at,
            args=[job_id],
            id=job_id,
            replace_existing=True,
        )

    def cancel(self, job_id: str) -> None:
        try:
            self._scheduler.remove_job(job_id)
        except Exception:  # noqa: BLE001 - job may already have fired or not exist
            pass

    def start(self) -> None:
        self._scheduler.start()

    def shutdown(self) -> None:
        self._scheduler.shutdown()
