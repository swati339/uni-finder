"""Postgres-backed EmailRepositoryPort. Stores each draft as a JSONB blob
keyed by id - simplest thing that survives a restart; no ORM models needed
at this scale, just SQLAlchemy Core for the connection/pool.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import Column, MetaData, String, Table, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert

from uni_finder.config.settings import settings
from uni_finder.domain.models import CandidateProfile, EmailDraft, EmailStatus, Professor

_metadata = MetaData()
_email_drafts = Table(
    "email_drafts",
    _metadata,
    Column("id", String, primary_key=True),
    Column("data", JSONB, nullable=False),
)


def _serialize(draft: EmailDraft) -> dict:
    payload = asdict(draft)
    payload["status"] = draft.status.value
    payload["scheduled_for"] = draft.scheduled_for.isoformat() if draft.scheduled_for else None
    payload["sent_at"] = draft.sent_at.isoformat() if draft.sent_at else None
    payload["created_at"] = draft.created_at.isoformat()
    return payload


def _deserialize(payload: dict) -> EmailDraft:
    candidate = CandidateProfile(**payload["candidate"])
    professor_data = dict(payload["professor"])
    professor_data["offers_funding"] = professor_data.get("offers_funding", "unknown")
    professor = Professor(**professor_data)
    return EmailDraft(
        id=payload["id"],
        candidate=candidate,
        professor=professor,
        subject=payload["subject"],
        body=payload["body"],
        status=EmailStatus(payload["status"]),
        scheduled_for=datetime.fromisoformat(payload["scheduled_for"])
        if payload["scheduled_for"]
        else None,
        sent_at=datetime.fromisoformat(payload["sent_at"]) if payload["sent_at"] else None,
        created_at=datetime.fromisoformat(payload["created_at"]),
        error=payload.get("error"),
    )


class PostgresEmailRepository:
    def __init__(self, database_url: str | None = None) -> None:
        self._engine = create_engine(database_url or settings.database_url, future=True)
        _metadata.create_all(self._engine)

    def save(self, draft: EmailDraft) -> None:
        payload = _serialize(draft)
        stmt = pg_insert(_email_drafts).values(id=draft.id, data=payload)
        stmt = stmt.on_conflict_do_update(index_elements=["id"], set_={"data": payload})
        with self._engine.begin() as conn:
            conn.execute(stmt)

    def get(self, draft_id: str) -> EmailDraft | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                select(_email_drafts.c.data).where(_email_drafts.c.id == draft_id)
            ).fetchone()
        return _deserialize(row[0]) if row else None

    def list_all(self) -> list[EmailDraft]:
        with self._engine.connect() as conn:
            rows = conn.execute(select(_email_drafts.c.data)).fetchall()
        return [_deserialize(row[0]) for row in rows]

    def update_status(self, draft_id: str, **fields) -> None:
        draft = self.get(draft_id)
        if draft is None:
            raise ValueError(f"No draft with id {draft_id}")
        for key, value in fields.items():
            setattr(draft, key, value)
        self.save(draft)
