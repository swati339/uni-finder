"""Gemini-backed implementation of LLMPort.

Uses the free-tier Gemini Flash model by default, since this adapter runs
many small, well-scoped extraction/scoring/drafting calls rather than
open-ended agentic reasoning.
"""

from __future__ import annotations

import json
import re

from google import genai
from google.genai import types

from uni_finder.config.settings import settings
from uni_finder.domain.models import CandidateProfile, Professor


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON object found in LLM response: {text!r}")
    return json.loads(match.group(0))


class GeminiLLM:
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self._client = genai.Client(api_key=api_key or settings.gemini_api_key)
        self._model = model or settings.gemini_model

    async def _complete(self, system: str, user: str) -> str:
        response = await self._client.aio.models.generate_content(
            model=self._model,
            contents=user,
            config=types.GenerateContentConfig(system_instruction=system),
        )
        return response.text or ""

    async def extract_candidate_profile(
        self, cv_text: str, contact_email: str
    ) -> CandidateProfile:
        system = (
            "You extract structured data from a student's CV. "
            "Respond with ONLY a JSON object with keys: "
            "full_name, degree_target, research_interests (list of short topic strings), "
            "skills (list), publications (list), education (list), experience (list). "
            "No prose, no markdown fences."
        )
        raw = await self._complete(system, cv_text)
        data = _extract_json(raw)
        return CandidateProfile(
            full_name=data.get("full_name", ""),
            email=contact_email,
            degree_target=data.get("degree_target", ""),
            research_interests=data.get("research_interests", []),
            skills=data.get("skills", []),
            publications=data.get("publications", []),
            education=data.get("education", []),
            experience=data.get("experience", []),
            raw_text=cv_text,
        )

    async def score_match(
        self, candidate: CandidateProfile, professor: Professor
    ) -> tuple[float, str]:
        system = (
            "You judge how well a professor's research fits a prospective grad "
            "student's interests. Respond with ONLY a JSON object: "
            '{"score": <float 0..1>, "rationale": "<one sentence>"}.'
        )
        user = (
            f"Student interests: {', '.join(candidate.research_interests)}\n"
            f"Student skills: {', '.join(candidate.skills)}\n"
            f"Professor: {professor.name} ({professor.department}, {professor.university})\n"
            f"Professor research topics: {', '.join(professor.research_topics)}"
        )
        raw = await self._complete(system, user)
        data = _extract_json(raw)
        return float(data.get("score", 0.0)), str(data.get("rationale", ""))

    async def draft_email(
        self, candidate: CandidateProfile, professor: Professor
    ) -> tuple[str, str]:
        system = (
            "You write concise, specific, respectful cold outreach emails from a "
            "prospective grad student to a professor, expressing interest in TA/RA "
            "funded Master's opportunities. Ground claims only in the provided facts - "
            "never invent publications, experience, or funding details. "
            'Respond with ONLY a JSON object: {"subject": "...", "body": "..."}. '
            "Body should be under 200 words, plain text, no markdown."
        )
        user = (
            f"Student: {candidate.full_name}, targeting {candidate.degree_target}.\n"
            f"Student interests: {', '.join(candidate.research_interests)}\n"
            f"Student skills: {', '.join(candidate.skills)}\n"
            f"Relevant experience: {', '.join(candidate.experience) or 'none listed'}\n"
            f"Professor: {professor.name}, {professor.department}, {professor.university}\n"
            f"Professor research topics: {', '.join(professor.research_topics)}"
        )
        raw = await self._complete(system, user)
        data = _extract_json(raw)
        return str(data.get("subject", "")), str(data.get("body", ""))
