# uni-finder

An MCP server (plus a small Gradio UI) that reads a student's CV, finds US
professors whose research matches their interests, and drafts + schedules
TA/RA funded Master's outreach emails.

## Architecture

Hexagonal (ports & adapters). The domain and application layers have zero
framework dependencies; everything else plugs in behind a `Protocol`:

```
src/uni_finder/
  domain/            entities: CandidateProfile, Professor, EmailDraft, ...
  application/
    ports/           Protocols: LLMPort, ProfessorSearchPort, EmailSenderPort,
                      SchedulerPort, EmailRepositoryPort, CVParserPort
    services/        use cases: CVService, MatchingService, OutreachService
  composition.py     wires adapters into ports, ports into services (once)
  adapters/
    inbound/
      mcp_server.py  FastMCP tool definitions
      gradio_app.py  small browser UI - same services, different front door
    outbound/
      llm/           GeminiLLM (Gemini API)
      search/        OpenAlexProfessorSearch (free, no key)
      email/         SMTPEmailSender (Gmail SMTP + App Password)
      scheduler/      APSchedulerAdapter (Postgres-backed jobstore)
      repository/    PostgresEmailRepository
      cv/            DocumentCVParser (PDF/DOCX/TXT -> LLM extraction)
```

Swapping any adapter (e.g. Gemini -> another LLM, Postgres -> SQLite) means
writing one new class that satisfies the relevant port - no changes to
`domain/` or `application/`.

## Setup

1. Install [uv](https://docs.astral.sh/uv/) (already done if you're reading
   this after running the scaffold).
2. Start Postgres, e.g. with Docker:
   ```
   docker run --name uni-finder-db -e POSTGRES_USER=uni_finder \
     -e POSTGRES_PASSWORD=uni_finder -e POSTGRES_DB=uni_finder \
     -p 5432:5432 -d postgres
   ```
3. Copy `.env.example` to `.env` and fill in:
   - `GEMINI_API_KEY` - free at https://aistudio.google.com/apikey
   - `SMTP_USERNAME` / `SMTP_PASSWORD` - a Gmail address + an
     [App Password](https://myaccount.google.com/apppasswords) (requires 2FA)
   - `OPENALEX_MAILTO` - any email, puts you in OpenAlex's faster "polite pool"
   - `DATABASE_URL` - if different from the Docker command above
4. Install dependencies: `uv sync`
5. Run either front door:
   - MCP server: `uv run uni-finder` (stdio transport - point your MCP
     client, e.g. Claude Code's `mcp` config, at this command)
   - Browser UI: `uv run uni-finder-ui` - opens a local Gradio app with
     tabs for parsing a CV, searching professors, drafting/scheduling an
     email, and viewing send status. Both front doors share the same
     Postgres data and application services.

## Tools exposed

- `parse_cv(file_path, contact_email)` - PDF/DOCX/TXT -> structured profile
- `find_matching_professors(...)` - OpenAlex search + Gemini-scored ranking
- `draft_outreach_email(...)` - personalized email, returns a `draft_id`
- `schedule_email(draft_id, run_at_iso)` - queues a send at a future time
- `cancel_scheduled_email(draft_id)`
- `list_emails()` - status of every draft/scheduled/sent email

## Notes

- Professor discovery uses [OpenAlex](https://openalex.org) (free, no API
  key), filtered to US institutions of type `education`. It has no faculty
  email field - `professor_email` must be supplied manually (e.g. found on
  the department's faculty page) before an email can actually send.
- Gemini is used only for small, bounded calls (CV extraction, match
  scoring, email drafting) - not for open-ended web search - to keep this
  free-tier friendly.
- Scheduled sends are stored in Postgres via APScheduler's SQLAlchemy
  jobstore, so they survive a server restart.
