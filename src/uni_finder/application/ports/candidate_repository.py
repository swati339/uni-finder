from typing import Protocol

from uni_finder.domain.models import CandidateProfile


class CandidateRepositoryPort(Protocol):
    """Persists a candidate profile once registered, so later tool calls
    (matching, drafting) can reference it by id instead of accepting
    free-typed fields that a caller could fabricate."""

    def save(self, candidate_id: str, profile: CandidateProfile) -> None: ...

    def get(self, candidate_id: str) -> CandidateProfile | None: ...
