"""Registers a candidate from a real CV (or manually-supplied fields) and
persists it, so downstream steps (matching, drafting) reference an id
instead of accepting free-typed fields a caller could fabricate."""

import dataclasses
import uuid

from uni_finder.application.ports.candidate_repository import CandidateRepositoryPort
from uni_finder.application.ports.cv_parser import CVParserPort
from uni_finder.domain.models import CandidateProfile


class CandidateService:
    def __init__(self, cv_parser: CVParserPort, repository: CandidateRepositoryPort) -> None:
        self._cv_parser = cv_parser
        self._repository = repository

    async def register_from_cv(
        self,
        file_path: str,
        contact_email: str = "",
        degree_target: str = "",
    ) -> tuple[str, CandidateProfile]:
        """Parses the real CV at file_path. Everything except degree_target
        (what the student is applying for right now, which may differ from
        whatever an older CV states) is read from the CV itself - never
        typed in separately."""
        contact_email = (contact_email or "").strip()
        degree_target = (degree_target or "").strip()
        profile = await self._cv_parser.parse(file_path, contact_email)
        if not profile.email:
            raise ValueError(
                "Could not determine a contact email - none was found in the CV and "
                "none was supplied. Provide contact_email explicitly."
            )
        if degree_target:
            profile = dataclasses.replace(profile, degree_target=degree_target)
        candidate_id = str(uuid.uuid4())
        self._repository.save(candidate_id, profile)
        return candidate_id, profile

    def get(self, candidate_id: str) -> CandidateProfile:
        profile = self._repository.get(candidate_id)
        if profile is None:
            raise ValueError(
                f"No candidate with id {candidate_id!r}. Call register_candidate first "
                "with a real CV file supplied by the user."
            )
        return profile
