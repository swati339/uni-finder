"""MCP server: the driving/inbound adapter. Exposes the application's use
cases as MCP tools and wires concrete outbound adapters behind the ports.
No business logic lives here - only translation between MCP tool calls and
the application services.
"""

from __future__ import annotations

from datetime import datetime

from fastmcp import FastMCP

from uni_finder.adapters.outbound.cv.document_cv_parser import DocumentCVParser
from uni_finder.adapters.outbound.email.smtp_email import SMTPEmailSender
from uni_finder.adapters.outbound.llm.gemini_llm import GeminiLLM
from uni_finder.adapters.outbound.repository.postgres_repository import PostgresEmailRepository
from uni_finder.adapters.outbound.scheduler.apscheduler_scheduler import APSchedulerAdapter
from uni_finder.adapters.outbound.search.openalex_search import OpenAlexProfessorSearch
from uni_finder.application.services.cv_service import CVService
from uni_finder.application.services.matching_service import MatchingService
from uni_finder.application.services.outreach_service import OutreachService

# --- composition root: wire adapters into ports, ports into services -------
_llm = GeminiLLM()
_search = OpenAlexProfessorSearch()
_sender = SMTPEmailSender()
_scheduler = APSchedulerAdapter()
_repository = PostgresEmailRepository()

_cv_service = CVService(cv_parser=DocumentCVParser(llm=_llm))
_matching_service = MatchingService(search=_search, llm=_llm)
_outreach_service = OutreachService(
    llm=_llm, sender=_sender, scheduler=_scheduler, repository=_repository
)

_scheduler.start()

mcp = FastMCP(
    name="uni-finder",
    instructions=(
        "Finds US professors matching a student's CV and research interests, "
        "then drafts and schedules TA/RA funded Master's outreach emails."
    ),
)


@mcp.tool()
async def parse_cv(file_path: str, contact_email: str) -> dict:
    """Parse a CV (PDF/DOCX/TXT) into a structured candidate profile.

    Args:
        file_path: Absolute path to the CV file.
        contact_email: Email address to use as the student's reply-to address.
    """
    profile = await _cv_service.parse_cv(file_path, contact_email)
    return {
        "full_name": profile.full_name,
        "email": profile.email,
        "degree_target": profile.degree_target,
        "research_interests": profile.research_interests,
        "skills": profile.skills,
        "publications": profile.publications,
        "education": profile.education,
        "experience": profile.experience,
    }


@mcp.tool()
async def find_matching_professors(
    full_name: str,
    email: str,
    degree_target: str,
    research_interests: list[str],
    skills: list[str],
    max_results: int = 15,
) -> list[dict]:
    """Search US universities for professors matching a candidate's research interests
    and rank them by fit, using OpenAlex publication data.
    """
    from uni_finder.domain.models import CandidateProfile

    candidate = CandidateProfile(
        full_name=full_name,
        email=email,
        degree_target=degree_target,
        research_interests=research_interests,
        skills=skills,
    )
    matches = await _matching_service.find_matches(candidate, max_results=max_results)
    return [
        {
            "professor_name": m.professor.name,
            "university": m.professor.university,
            "research_topics": m.professor.research_topics,
            "openalex_id": m.professor.openalex_id,
            "score": m.score,
            "rationale": m.rationale,
            "shared_topics": m.shared_topics,
        }
        for m in matches
    ]


@mcp.tool()
async def draft_outreach_email(
    full_name: str,
    email: str,
    degree_target: str,
    research_interests: list[str],
    skills: list[str],
    experience: list[str],
    professor_name: str,
    professor_university: str,
    professor_department: str,
    professor_research_topics: list[str],
    professor_email: str | None = None,
) -> dict:
    """Draft a personalized TA/RA outreach email to one professor. Returns a
    draft_id that can be passed to schedule_email.
    """
    from uni_finder.domain.models import CandidateProfile, Professor

    candidate = CandidateProfile(
        full_name=full_name,
        email=email,
        degree_target=degree_target,
        research_interests=research_interests,
        skills=skills,
        experience=experience,
    )
    professor = Professor(
        name=professor_name,
        university=professor_university,
        department=professor_department,
        research_topics=professor_research_topics,
        email=professor_email,
    )
    draft = await _outreach_service.create_draft(candidate, professor)
    return {
        "draft_id": draft.id,
        "subject": draft.subject,
        "body": draft.body,
        "status": draft.status.value,
    }


@mcp.tool()
def schedule_email(draft_id: str, run_at_iso: str) -> dict:
    """Schedule a previously drafted email to send at a future time.

    Args:
        draft_id: The id returned by draft_outreach_email.
        run_at_iso: ISO 8601 datetime (e.g. "2026-09-01T09:00:00") to send at.
    """
    run_at = datetime.fromisoformat(run_at_iso)
    _outreach_service.schedule(draft_id, run_at)
    return {"draft_id": draft_id, "status": "scheduled", "scheduled_for": run_at_iso}


@mcp.tool()
def cancel_scheduled_email(draft_id: str) -> dict:
    """Cancel a scheduled (not yet sent) email."""
    _outreach_service.cancel(draft_id)
    return {"draft_id": draft_id, "status": "cancelled"}


@mcp.tool()
def list_emails() -> list[dict]:
    """List all drafted/scheduled/sent emails and their current status."""
    return [
        {
            "draft_id": d.id,
            "professor": d.professor.name,
            "university": d.professor.university,
            "subject": d.subject,
            "status": d.status.value,
            "scheduled_for": d.scheduled_for.isoformat() if d.scheduled_for else None,
            "sent_at": d.sent_at.isoformat() if d.sent_at else None,
            "error": d.error,
        }
        for d in _outreach_service.list_all()
    ]


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
