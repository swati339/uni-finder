"""MCP server: the driving/inbound adapter. Exposes the application's use
cases as MCP tools. No business logic lives here - only translation between
MCP tool calls and the application services wired in composition.py.

Human-in-the-loop design:
- Nothing about the candidate is accepted as free-typed fields. A real CV
  file must be registered first via `register_candidate`; every later tool
  takes a `candidate_id` and looks the profile up from storage. This keeps
  a calling agent from fabricating a candidate's details instead of asking
  the human for a real CV.
- Drafting is capped at OutreachService.MAX_BATCH_SIZE (10) emails per call.
- Nothing sends automatically. `confirm_and_schedule_emails` uses MCP
  elicitation to pause the tool call and show the connected human every
  draft's subject/body before asking for an explicit yes/no - only "yes"
  schedules anything.
"""

from __future__ import annotations

from datetime import datetime

from fastmcp import Context, FastMCP

from uni_finder import composition
from uni_finder.domain.models import Professor

mcp = FastMCP(
    name="uni-finder",
    instructions=(
        "Finds US professors matching a student's CV and research interests, "
        "then drafts and schedules TA/RA funded Master's outreach emails. "
        "IMPORTANT: never invent a candidate's CV, interests, skills, or "
        "experience - always obtain a real CV file path from the human user "
        "and register it via register_candidate before doing anything else. "
        "Never call confirm_and_schedule_emails without first showing the "
        "user the drafted emails and getting their explicit go-ahead."
    ),
)


@mcp.tool()
async def register_candidate(
    cv_file_path: str, degree_target: str, ctx: Context, contact_email: str = ""
) -> dict:
    """Register a candidate from their REAL CV file. This must be called
    before find_matching_professors or draft_outreach_emails - both require
    a candidate_id returned here.

    Only two things need to come from the user: the CV file and what they're
    currently applying for (degree_target may differ from whatever an older
    CV states). Everything else - name, email, interests, skills, experience -
    is read directly from the CV. Never fabricate the file path or degree
    target - ask the human user for these before calling this tool.

    Args:
        cv_file_path: Absolute path to the user's real CV file (PDF/DOCX/TXT).
        degree_target: What the student is currently applying for, e.g.
            "MS in Computer Science".
        contact_email: Optional override reply-to address. Leave empty to use
            whatever email is found in the CV - if none is found, this tool
            will ask the user directly.
    """
    try:
        candidate_id, profile = await composition.candidate_service.register_from_cv(
            cv_file_path, contact_email, degree_target
        )
    except ValueError as exc:
        if "contact email" not in str(exc).lower():
            raise
        result = await ctx.elicit(
            message="No email was found in the CV. What email should be used as the reply-to address?",
            response_type=str,
        )
        if result.action != "accept" or not result.data.strip():
            raise ValueError("Registration cancelled - a contact email is required.") from exc
        candidate_id, profile = await composition.candidate_service.register_from_cv(
            cv_file_path, result.data.strip(), degree_target
        )

    return {
        "candidate_id": candidate_id,
        "full_name": profile.full_name,
        "email": profile.email,
        "degree_target": profile.degree_target,
        "research_interests": profile.research_interests,
        "skills": profile.skills,
        "publications": profile.publications,
        "education": profile.education,
        "experience": profile.experience,
        "note": "Show this parsed profile to the user and confirm it's accurate before proceeding.",
    }


@mcp.tool()
async def find_matching_professors(candidate_id: str, max_results: int = 10) -> list[dict]:
    """Search US universities for professors matching a registered candidate's
    research interests, using OpenAlex publication data. Requires a
    candidate_id from register_candidate - never invent one.
    """
    candidate = composition.candidate_service.get(candidate_id)
    matches = await composition.matching_service.find_matches(candidate, max_results=max_results)
    return [
        {
            "professor_name": m.professor.name,
            "university": m.professor.university,
            "department": m.professor.department,
            "research_topics": m.professor.research_topics,
            "openalex_id": m.professor.openalex_id,
            "score": m.score,
            "rationale": m.rationale,
            "shared_topics": m.shared_topics,
        }
        for m in matches
    ]


@mcp.tool()
async def draft_outreach_emails(candidate_id: str, professors: list[dict]) -> list[dict]:
    """Draft personalized TA/RA outreach emails for up to 10 professors at once,
    using the registered candidate's real profile. Returns draft_ids - nothing
    is sent yet. Always show every drafted subject/body to the user and get
    their explicit approval before calling confirm_and_schedule_emails.

    Args:
        candidate_id: id returned by register_candidate.
        professors: list of dicts (max 10), each with keys name, university,
            department, research_topics (list), and optionally email (OpenAlex
            has no faculty email field - find it on the department's faculty
            page and include it here, or leave it out and add it later).
    """
    candidate = composition.candidate_service.get(candidate_id)
    professor_objs = [
        Professor(
            name=p["name"],
            university=p["university"],
            department=p.get("department", ""),
            research_topics=p.get("research_topics", []),
            email=p.get("email"),
        )
        for p in professors
    ]
    drafts = await composition.outreach_service.create_drafts(candidate, professor_objs)
    return [
        {
            "draft_id": d.id,
            "professor": d.professor.name,
            "university": d.professor.university,
            "professor_email": d.professor.email,
            "subject": d.subject,
            "body": d.body,
            "status": d.status.value,
        }
        for d in drafts
    ]


@mcp.tool()
async def confirm_and_schedule_emails(
    draft_ids: list[str], run_at_iso: str, ctx: Context
) -> dict:
    """Ask the human user to confirm sending, then schedule up to 10 drafted
    emails to send at a future time. This pauses to show every draft and
    requires an explicit "yes" - it will NOT schedule anything on "no" or if
    the user cancels/doesn't respond.

    Args:
        draft_ids: ids returned by draft_outreach_emails.
        run_at_iso: ISO 8601 UTC datetime (e.g. "2026-09-01T09:00:00") to send at.
    """
    if len(draft_ids) > composition.outreach_service.MAX_BATCH_SIZE:
        raise ValueError(
            f"Cannot schedule more than {composition.outreach_service.MAX_BATCH_SIZE} "
            f"emails at once (got {len(draft_ids)})."
        )

    drafts = []
    for draft_id in draft_ids:
        draft = composition.outreach_service.get_draft(draft_id)
        if draft is None:
            raise ValueError(f"No draft with id {draft_id}")
        drafts.append(draft)

    summary_lines = [f"Send {len(drafts)} email(s) at {run_at_iso}?\n"]
    for d in drafts:
        summary_lines.append(f"- To: {d.professor.name} <{d.professor.email or 'MISSING EMAIL'}>")
        summary_lines.append(f"  Subject: {d.subject}")
    summary = "\n".join(summary_lines)

    result = await ctx.elicit(message=summary, response_type=["yes", "no"])

    if result.action != "accept" or result.data != "yes":
        return {"status": "cancelled", "reason": "User did not confirm sending.", "draft_ids": draft_ids}

    run_at = datetime.fromisoformat(run_at_iso)
    composition.outreach_service.schedule_many(draft_ids, run_at)
    return {"status": "scheduled", "scheduled_for": run_at_iso, "draft_ids": draft_ids}


@mcp.tool()
def cancel_scheduled_email(draft_id: str) -> dict:
    """Cancel a scheduled (not yet sent) email."""
    composition.outreach_service.cancel(draft_id)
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
        for d in composition.outreach_service.list_all()
    ]


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
