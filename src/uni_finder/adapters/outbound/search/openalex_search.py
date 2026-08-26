"""Professor discovery via the OpenAlex API (free, no API key required).

Strategy: resolve each research interest to an OpenAlex concept, pull the
most-cited recent works tagged with those concepts at US institutions, then
aggregate authors into Professor records. OpenAlex has no faculty email field,
so `Professor.email` is left unset here - a later adapter/tool can resolve it
from the university's own directory page if needed.
"""

from __future__ import annotations

import httpx

from uni_finder.config.settings import settings
from uni_finder.domain.models import Professor


class OpenAlexProfessorSearch:
    def __init__(self, base_url: str | None = None, mailto: str | None = None) -> None:
        self._base_url = base_url or settings.openalex_base_url
        self._mailto = mailto or settings.openalex_mailto

    def _params(self, **extra: str) -> dict:
        params = dict(extra)
        if self._mailto:
            params["mailto"] = self._mailto
        return params

    async def _resolve_concept_id(self, client: httpx.AsyncClient, topic: str) -> str | None:
        resp = await client.get(
            f"{self._base_url}/concepts",
            params=self._params(search=topic, per_page="1"),
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        return results[0]["id"] if results else None

    async def search(
        self,
        research_interests: list[str],
        max_results: int = 25,
    ) -> list[Professor]:
        async with httpx.AsyncClient(timeout=20.0) as client:
            concept_ids = []
            for topic in research_interests[:5]:
                concept_id = await self._resolve_concept_id(client, topic)
                if concept_id:
                    concept_ids.append(concept_id.rsplit("/", 1)[-1])

            if not concept_ids:
                return []

            concept_filter = "|".join(concept_ids)
            resp = await client.get(
                f"{self._base_url}/works",
                params=self._params(
                    filter=(
                        f"concepts.id:{concept_filter},"
                        "institutions.country_code:US,"
                        "institutions.type:education"
                    ),
                    sort="cited_by_count:desc",
                    per_page="50",
                ),
            )
            resp.raise_for_status()
            works = resp.json().get("results", [])

        professors: dict[str, Professor] = {}
        for work in works:
            topics = [c["display_name"] for c in work.get("concepts", [])[:6]]
            for authorship in work.get("authorships", []):
                author = authorship.get("author") or {}
                author_id = author.get("id")
                if not author_id:
                    continue
                institutions = authorship.get("institutions", [])
                us_institution = next(
                    (
                        i
                        for i in institutions
                        if i.get("country_code") == "US" and i.get("type") == "education"
                    ),
                    None,
                )
                if us_institution is None:
                    continue

                if author_id in professors:
                    existing = professors[author_id]
                    merged_topics = list(dict.fromkeys(existing.research_topics + topics))
                    professors[author_id] = Professor(
                        name=existing.name,
                        university=existing.university,
                        department=existing.department,
                        research_topics=merged_topics,
                        profile_url=existing.profile_url,
                        openalex_id=existing.openalex_id,
                        works_count=existing.works_count,
                    )
                else:
                    professors[author_id] = Professor(
                        name=author.get("display_name", "Unknown"),
                        university=us_institution.get("display_name", "Unknown"),
                        department="",
                        research_topics=topics,
                        profile_url=author_id,
                        openalex_id=author_id,
                        works_count=None,
                    )

                if len(professors) >= max_results:
                    return list(professors.values())

        return list(professors.values())
