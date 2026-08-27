"""Composition root: wires concrete outbound adapters into ports, and ports
into application services. Both inbound adapters (the MCP server and the
Gradio UI) import their services from here so there is exactly one wiring
point and no duplicated business logic.
"""

from __future__ import annotations

from uni_finder.adapters.outbound.cv.document_cv_parser import DocumentCVParser
from uni_finder.adapters.outbound.email.smtp_email import SMTPEmailSender
from uni_finder.adapters.outbound.llm.gemini_llm import GeminiLLM
from uni_finder.adapters.outbound.repository.postgres_candidate_repository import (
    PostgresCandidateRepository,
)
from uni_finder.adapters.outbound.repository.postgres_repository import PostgresEmailRepository
from uni_finder.adapters.outbound.scheduler.apscheduler_scheduler import APSchedulerAdapter
from uni_finder.adapters.outbound.search.openalex_search import OpenAlexProfessorSearch
from uni_finder.application.services.candidate_service import CandidateService
from uni_finder.application.services.matching_service import MatchingService
from uni_finder.application.services.outreach_service import OutreachService

llm = GeminiLLM()
search = OpenAlexProfessorSearch()
sender = SMTPEmailSender()
scheduler = APSchedulerAdapter()
email_repository = PostgresEmailRepository()
candidate_repository = PostgresCandidateRepository()

candidate_service = CandidateService(
    cv_parser=DocumentCVParser(llm=llm), repository=candidate_repository
)
matching_service = MatchingService(search=search, llm=llm)
outreach_service = OutreachService(
    llm=llm, sender=sender, scheduler=scheduler, repository=email_repository
)

scheduler.start()
