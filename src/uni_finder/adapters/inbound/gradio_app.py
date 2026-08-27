"""Gradio UI: a second driving/inbound adapter. Calls the same application
services as the MCP server (wired once in composition.py) - no business
logic lives here, only translation between UI events and those services.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import gradio as gr

from uni_finder import composition
from uni_finder.domain.models import CandidateProfile, Professor, ProfessorMatch


def _split_csv(text: str) -> list[str]:
    return [item.strip() for item in text.split(",") if item.strip()]


def _split_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


async def parse_cv_ui(
    file_path: str | None, degree_target: str | None, contact_email_override: str | None
):
    degree_target = degree_target or ""
    contact_email_override = contact_email_override or ""
    if not file_path:
        raise gr.Error("Upload a CV file first.")
    if not degree_target.strip():
        raise gr.Error("Enter what you're currently applying for, e.g. 'MS in Computer Science'.")
    try:
        _, profile = await composition.candidate_service.register_from_cv(
            file_path, contact_email_override, degree_target
        )
    except ValueError as exc:
        if "contact email" in str(exc).lower():
            raise gr.Error(
                "No email was found in the CV. Add one under 'Optional overrides' below and try again."
            ) from exc
        raise gr.Error(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI, not swallowed
        raise gr.Error(f"Failed to parse CV: {exc}") from exc
    return (
        profile.full_name,
        profile.email,
        ", ".join(profile.research_interests),
        ", ".join(profile.skills),
        "\n".join(profile.experience),
        f"Parsed **{profile.full_name}** <{profile.email}> - "
        f"{len(profile.research_interests)} research interests, {len(profile.skills)} skills found. "
        "Review the fields below and correct anything the parser got wrong.",
    )


async def search_ui(
    full_name: str,
    email: str,
    degree_target: str,
    research_interests: str,
    skills: str,
    max_results: float,
):
    if not research_interests.strip():
        raise gr.Error("Enter at least one research interest (comma-separated).")
    candidate = CandidateProfile(
        full_name=full_name or "Candidate",
        email=email,
        degree_target=degree_target,
        research_interests=_split_csv(research_interests),
        skills=_split_csv(skills),
    )
    matches: list[ProfessorMatch] = await composition.matching_service.find_matches(
        candidate, max_results=int(max_results)
    )
    rows = [
        [i + 1, m.professor.name, m.professor.university, round(m.score, 2), m.rationale]
        for i, m in enumerate(matches)
    ]
    return rows, matches


async def draft_ui(
    full_name: str,
    email: str,
    degree_target: str,
    research_interests: str,
    skills: str,
    experience: str,
    matches: list[ProfessorMatch],
    row_number: float,
    professor_email: str,
):
    if not matches:
        raise gr.Error("Run a professor search first (tab 2).")
    index = int(row_number) - 1
    if index < 0 or index >= len(matches):
        raise gr.Error(f"Row # must be between 1 and {len(matches)}.")

    professor = matches[index].professor
    if professor_email.strip():
        professor = Professor(
            name=professor.name,
            university=professor.university,
            department=professor.department,
            research_topics=professor.research_topics,
            profile_url=professor.profile_url,
            email=professor_email.strip(),
            openalex_id=professor.openalex_id,
            works_count=professor.works_count,
        )

    candidate = CandidateProfile(
        full_name=full_name or "Candidate",
        email=email,
        degree_target=degree_target,
        research_interests=_split_csv(research_interests),
        skills=_split_csv(skills),
        experience=_split_lines(experience),
    )
    draft = await composition.outreach_service.create_draft(candidate, professor)
    return draft.subject, draft.body, draft.id


def schedule_ui(draft_id: str, run_at_iso: str) -> str:
    if not draft_id:
        raise gr.Error("Draft an email first (tab 3) before scheduling.")
    if run_at_iso.strip():
        try:
            run_at = datetime.fromisoformat(run_at_iso.strip())
        except ValueError as exc:
            raise gr.Error(
                'Invalid datetime - use ISO format, e.g. "2026-09-01T09:00:00"'
            ) from exc
    else:
        run_at = datetime.now(timezone.utc) + timedelta(minutes=1)
    composition.outreach_service.schedule(draft_id, run_at)
    return f"Scheduled draft `{draft_id}` for **{run_at.isoformat()}**."


def cancel_ui(draft_id: str) -> str:
    if not draft_id:
        raise gr.Error("Enter a draft ID to cancel.")
    composition.outreach_service.cancel(draft_id)
    return f"Cancelled `{draft_id}`."


def list_emails_ui():
    drafts = composition.outreach_service.list_all()
    return [
        [
            d.id,
            d.professor.name,
            d.professor.university,
            d.status.value,
            d.scheduled_for.isoformat() if d.scheduled_for else "",
            d.sent_at.isoformat() if d.sent_at else "",
            d.error or "",
        ]
        for d in sorted(drafts, key=lambda d: d.created_at, reverse=True)
    ]


def build_app() -> gr.Blocks:
    with gr.Blocks(title="uni-finder") as demo:
        gr.Markdown(
            "# uni-finder\n"
            "Find US professors matching your CV, then draft and schedule "
            "TA/RA funded Master's outreach emails."
        )

        with gr.Group():
            gr.Markdown(
                "## 1. Candidate profile\n"
                "Just upload your CV and say what you're applying for - everything "
                "else (name, email, interests, skills, experience) is read from the CV."
            )
            with gr.Row():
                cv_file = gr.File(label="CV (PDF / DOCX / TXT)", type="filepath")
                degree_target = gr.Textbox(
                    label="What are you applying for?", placeholder="MS in Computer Science"
                )
            with gr.Accordion("Optional overrides", open=False):
                contact_email_override = gr.Textbox(
                    label="Reply-to email override (only needed if your CV has none, or has an outdated one)"
                )
            parse_btn = gr.Button("Parse CV", variant="primary")
            parse_status = gr.Markdown()

            with gr.Accordion("Parsed profile (auto-filled from your CV - edit if anything's wrong)", open=True):
                with gr.Row():
                    full_name = gr.Textbox(label="Full name")
                    contact_email = gr.Textbox(label="Email")
                research_interests = gr.Textbox(label="Research interests (comma-separated)")
                skills = gr.Textbox(label="Skills (comma-separated)")
                experience = gr.Textbox(label="Experience (one item per line)", lines=3)

            parse_btn.click(
                fn=parse_cv_ui,
                inputs=[cv_file, degree_target, contact_email_override],
                outputs=[
                    full_name,
                    contact_email,
                    research_interests,
                    skills,
                    experience,
                    parse_status,
                ],
            )

        matches_state = gr.State([])

        with gr.Tab("2. Find professors"):
            max_results = gr.Slider(1, 30, value=10, step=1, label="Max results")
            search_btn = gr.Button("Search OpenAlex", variant="primary")
            results_df = gr.Dataframe(
                headers=["#", "professor", "university", "score", "rationale"],
                interactive=False,
                wrap=True,
            )
            search_btn.click(
                fn=search_ui,
                inputs=[full_name, contact_email, degree_target, research_interests, skills, max_results],
                outputs=[results_df, matches_state],
            )

        with gr.Tab("3. Draft & schedule"):
            row_number = gr.Number(label="Row # from the search results table", precision=0, value=1)
            professor_email_input = gr.Textbox(
                label="Professor's email (OpenAlex has none - find it on their faculty page)"
            )
            draft_btn = gr.Button("Draft email with Gemini", variant="primary")
            subject_box = gr.Textbox(label="Subject")
            body_box = gr.Textbox(label="Body", lines=10)
            draft_id_box = gr.Textbox(label="Draft ID", interactive=False)

            draft_btn.click(
                fn=draft_ui,
                inputs=[
                    full_name,
                    contact_email,
                    degree_target,
                    research_interests,
                    skills,
                    experience,
                    matches_state,
                    row_number,
                    professor_email_input,
                ],
                outputs=[subject_box, body_box, draft_id_box],
            )

            gr.Markdown("---")
            schedule_time = gr.Textbox(
                label="Send at (ISO datetime, UTC) - leave blank to send in ~1 minute as a test",
                placeholder="2026-09-01T09:00:00",
            )
            schedule_btn = gr.Button("Schedule send")
            schedule_status = gr.Markdown()
            schedule_btn.click(
                fn=schedule_ui, inputs=[draft_id_box, schedule_time], outputs=[schedule_status]
            )

        with gr.Tab("4. Emails"):
            refresh_btn = gr.Button("Refresh")
            emails_df = gr.Dataframe(
                headers=[
                    "draft_id",
                    "professor",
                    "university",
                    "status",
                    "scheduled_for",
                    "sent_at",
                    "error",
                ],
                interactive=False,
                wrap=True,
            )
            refresh_btn.click(fn=list_emails_ui, outputs=[emails_df])
            demo.load(fn=list_emails_ui, outputs=[emails_df])

            gr.Markdown("---")
            cancel_id = gr.Textbox(label="Draft ID to cancel")
            cancel_btn = gr.Button("Cancel scheduled email")
            cancel_status = gr.Markdown()
            cancel_btn.click(fn=cancel_ui, inputs=[cancel_id], outputs=[cancel_status])

    return demo


def main() -> None:
    build_app().launch()


if __name__ == "__main__":
    main()
