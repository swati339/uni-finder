from uni_finder.application.ports.cv_parser import CVParserPort
from uni_finder.domain.models import CandidateProfile


class CVService:
    def __init__(self, cv_parser: CVParserPort) -> None:
        self._cv_parser = cv_parser

    async def parse_cv(self, file_path: str, contact_email: str = "") -> CandidateProfile:
        return await self._cv_parser.parse(file_path, contact_email)
