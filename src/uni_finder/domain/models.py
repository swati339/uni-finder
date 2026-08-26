"""Core domain models. No framework or I/O dependencies live here."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class FundingType(str, Enum):
    TA = "teaching_assistantship"
    RA = "research_assistantship"
    UNKNOWN = "unknown"


class EmailStatus(str, Enum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    SENT = "sent"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class CandidateProfile:
    """Extracted from the student's CV."""

    full_name: str
    email: str
    degree_target: str  # e.g. "MS in Computer Science"
    research_interests: list[str]
    skills: list[str]
    publications: list[str] = field(default_factory=list)
    education: list[str] = field(default_factory=list)
    experience: list[str] = field(default_factory=list)
    raw_text: str = ""


@dataclass(frozen=True)
class Professor:
    """A faculty member discovered at a US university."""

    name: str
    university: str
    department: str
    research_topics: list[str]
    profile_url: str | None = None
    email: str | None = None
    openalex_id: str | None = None
    works_count: int | None = None
    offers_funding: FundingType = FundingType.UNKNOWN


@dataclass(frozen=True)
class ProfessorMatch:
    """A professor ranked against a candidate's research interests."""

    professor: Professor
    score: float  # 0.0 - 1.0
    rationale: str
    shared_topics: list[str]


@dataclass
class EmailDraft:
    """A personalized outreach email, before or after scheduling."""

    id: str
    candidate: CandidateProfile
    professor: Professor
    subject: str
    body: str
    status: EmailStatus = EmailStatus.DRAFT
    scheduled_for: datetime | None = None
    sent_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    error: str | None = None
