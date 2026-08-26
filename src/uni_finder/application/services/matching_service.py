import asyncio

from uni_finder.application.ports.llm import LLMPort
from uni_finder.application.ports.professor_search import ProfessorSearchPort
from uni_finder.domain.models import CandidateProfile, ProfessorMatch


class MatchingService:
    def __init__(self, search: ProfessorSearchPort, llm: LLMPort) -> None:
        self._search = search
        self._llm = llm

    async def find_matches(
        self, candidate: CandidateProfile, max_results: int = 15
    ) -> list[ProfessorMatch]:
        professors = await self._search.search(
            candidate.research_interests, max_results=max_results
        )

        async def score_one(professor):
            score, rationale = await self._llm.score_match(candidate, professor)
            shared = [
                t
                for t in professor.research_topics
                if any(t.lower() in i.lower() or i.lower() in t.lower() for i in candidate.research_interests)
            ]
            return ProfessorMatch(
                professor=professor, score=score, rationale=rationale, shared_topics=shared
            )

        matches = await asyncio.gather(*(score_one(p) for p in professors))
        return sorted(matches, key=lambda m: m.score, reverse=True)
