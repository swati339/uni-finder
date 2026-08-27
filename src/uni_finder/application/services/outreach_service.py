import uuid
from datetime import datetime, timezone

from uni_finder.application.ports.email_sender import EmailSenderPort
from uni_finder.application.ports.llm import LLMPort
from uni_finder.application.ports.repository import EmailRepositoryPort
from uni_finder.application.ports.scheduler import SchedulerPort
from uni_finder.domain.models import CandidateProfile, EmailDraft, EmailStatus, Professor


class OutreachService:
    MAX_BATCH_SIZE = 10

    def __init__(
        self,
        llm: LLMPort,
        sender: EmailSenderPort,
        scheduler: SchedulerPort,
        repository: EmailRepositoryPort,
    ) -> None:
        self._llm = llm
        self._sender = sender
        self._scheduler = scheduler
        self._repository = repository
        # Re-registered every process start so jobs persisted from a prior
        # run (still in the DB-backed jobstore) have a callback to fire into.
        self._scheduler.register_callback(self.process_scheduled_send)

    async def create_draft(
        self, candidate: CandidateProfile, professor: Professor
    ) -> EmailDraft:
        subject, body = await self._llm.draft_email(candidate, professor)
        draft = EmailDraft(
            id=str(uuid.uuid4()),
            candidate=candidate,
            professor=professor,
            subject=subject,
            body=body,
        )
        self._repository.save(draft)
        return draft

    async def create_drafts(
        self, candidate: CandidateProfile, professors: list[Professor]
    ) -> list[EmailDraft]:
        if len(professors) > self.MAX_BATCH_SIZE:
            raise ValueError(
                f"Cannot draft more than {self.MAX_BATCH_SIZE} emails at once "
                f"(got {len(professors)}). Split into smaller batches."
            )
        return [await self.create_draft(candidate, professor) for professor in professors]

    def schedule(self, draft_id: str, run_at: datetime) -> None:
        draft = self._repository.get(draft_id)
        if draft is None:
            raise ValueError(f"No draft with id {draft_id}")
        self._repository.update_status(
            draft_id, status=EmailStatus.SCHEDULED, scheduled_for=run_at
        )
        self._scheduler.schedule(draft_id, run_at)

    def schedule_many(self, draft_ids: list[str], run_at: datetime) -> None:
        for draft_id in draft_ids:
            self.schedule(draft_id, run_at)

    def cancel(self, draft_id: str) -> None:
        self._scheduler.cancel(draft_id)
        self._repository.update_status(draft_id, status=EmailStatus.CANCELLED)

    async def process_scheduled_send(self, draft_id: str) -> None:
        draft = self._repository.get(draft_id)
        if draft is None or draft.status == EmailStatus.CANCELLED:
            return
        try:
            await self._sender.send(draft)
            self._repository.update_status(
                draft_id, status=EmailStatus.SENT, sent_at=datetime.now(timezone.utc)
            )
        except Exception as exc:  # noqa: BLE001 - persisted for later inspection
            self._repository.update_status(draft_id, status=EmailStatus.FAILED, error=str(exc))

    def list_all(self) -> list[EmailDraft]:
        return self._repository.list_all()

    def get_draft(self, draft_id: str) -> EmailDraft | None:
        return self._repository.get(draft_id)
