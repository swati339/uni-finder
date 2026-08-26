from typing import Protocol

from uni_finder.domain.models import CandidateProfile


class CVParserPort(Protocol):
    """Extracts a structured CandidateProfile from raw CV bytes/text."""

    async def parse(self, file_path: str, contact_email: str = "") -> CandidateProfile: ...
