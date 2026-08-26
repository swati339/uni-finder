from typing import Protocol

from uni_finder.domain.models import CandidateProfile, Professor


class LLMPort(Protocol):
    """LLM-backed reasoning: CV extraction, matching rationale, email drafting."""

    async def extract_candidate_profile(
        self, cv_text: str, contact_email: str
    ) -> CandidateProfile: ...

    async def score_match(
        self, candidate: CandidateProfile, professor: Professor
    ) -> tuple[float, str]:
        """Returns (score 0..1, one-line rationale)."""
        ...

    async def draft_email(
        self, candidate: CandidateProfile, professor: Professor
    ) -> tuple[str, str]:
        """Returns (subject, body)."""
        ...
