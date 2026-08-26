from typing import Protocol

from uni_finder.domain.models import EmailDraft


class EmailRepositoryPort(Protocol):
    """Persists email drafts/scheduled sends so they survive a restart."""

    def save(self, draft: EmailDraft) -> None: ...

    def get(self, draft_id: str) -> EmailDraft | None: ...

    def list_all(self) -> list[EmailDraft]: ...

    def update_status(self, draft_id: str, **fields) -> None: ...
