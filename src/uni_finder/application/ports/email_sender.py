from typing import Protocol

from uni_finder.domain.models import EmailDraft


class EmailSenderPort(Protocol):
    """Sends a single email now. Timing is the scheduler's job, not this port's."""

    async def send(self, draft: EmailDraft) -> None: ...
