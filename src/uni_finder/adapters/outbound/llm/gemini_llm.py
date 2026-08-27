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


def _stringify_list(items: object) -> list[str]:
    """Some models return list items as strings, others as small objects
    (e.g. {"role": ..., "detail": ...}) despite the prompt asking for plain
    strings - normalize either shape rather than trusting the model."""
    if not isinstance(items, list):
        return []
    result = []
    for item in items:
        if isinstance(item, str):
            result.append(item)
        elif isinstance(item, dict):
            result.append(" - ".join(str(v) for v in item.values() if v))
        elif item is not None:
            result.append(str(item))
    return result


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
        self, cv_text: str, contact_email: str = ""
    ) -> CandidateProfile:
        system = (
            "You extract structured data from a student's CV. Use ONLY information "
            "explicitly present in the CV text below - never infer, guess, or invent "
            "a plausible-sounding value for a field that isn't stated. If a field "
            "cannot be determined from the text, return an empty string or empty list "
            "for it rather than fabricating one. "
            "Respond with ONLY a JSON object with keys: "
            "full_name, email (the candidate's own email address as written in the CV, "
            "or empty string if none appears), degree_target, "
            "research_interests, skills, publications, education, and experience must "
            "each be a list of plain strings (one short sentence per item) - never a "
            "list of objects. "
            "No prose, no markdown fences."
        )
        raw = await self._complete(system, cv_text)
        data = _extract_json(raw)
        return CandidateProfile(
            full_name=data.get("full_name", ""),
            email=(contact_email or "").strip() or data.get("email", ""),
            degree_target=data.get("degree_target", ""),
            research_interests=_stringify_list(data.get("research_interests")),
            skills=_stringify_list(data.get("skills")),
            publications=_stringify_list(data.get("publications")),
            education=_stringify_list(data.get("education")),
            experience=_stringify_list(data.get("experience")),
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
            "funded Master's opportunities. Use ONLY the candidate and professor facts "
            "given below - never invent publications, experience, skills, personal "
            "details, or funding information that wasn't explicitly provided. If a "
            "detail is missing, simply omit it rather than making one up. "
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
