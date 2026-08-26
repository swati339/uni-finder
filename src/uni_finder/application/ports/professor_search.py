from typing import Protocol

from uni_finder.domain.models import Professor


class ProfessorSearchPort(Protocol):
    """Discovers professors at US universities matching research topics."""

    async def search(
        self,
        research_interests: list[str],
        max_results: int = 25,
    ) -> list[Professor]: ...
