"""Postgres-backed CandidateRepositoryPort. Same JSONB-blob-by-id pattern as
PostgresEmailRepository - simplest thing that survives a restart."""

from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import Column, MetaData, String, Table, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert

from uni_finder.config.settings import settings
from uni_finder.domain.models import CandidateProfile

_metadata = MetaData()
_candidates = Table(
    "candidates",
    _metadata,
    Column("id", String, primary_key=True),
    Column("data", JSONB, nullable=False),
)


class PostgresCandidateRepository:
    def __init__(self, database_url: str | None = None) -> None:
        self._engine = create_engine(database_url or settings.database_url, future=True)
        _metadata.create_all(self._engine)

    def save(self, candidate_id: str, profile: CandidateProfile) -> None:
        payload = asdict(profile)
        stmt = pg_insert(_candidates).values(id=candidate_id, data=payload)
        stmt = stmt.on_conflict_do_update(index_elements=["id"], set_={"data": payload})
        with self._engine.begin() as conn:
            conn.execute(stmt)

    def get(self, candidate_id: str) -> CandidateProfile | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                select(_candidates.c.data).where(_candidates.c.id == candidate_id)
            ).fetchone()
        return CandidateProfile(**row[0]) if row else None
