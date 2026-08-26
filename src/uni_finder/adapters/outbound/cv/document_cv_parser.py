"""Extracts raw text from PDF/DOCX/TXT CVs, then delegates structuring to an LLMPort."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from pypdf import PdfReader

from uni_finder.application.ports.llm import LLMPort
from uni_finder.domain.models import CandidateProfile


def _read_pdf(path: Path) -> str:
    reader = PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _read_docx(path: Path) -> str:
    document = Document(str(path))
    return "\n".join(p.text for p in document.paragraphs)


class DocumentCVParser:
    def __init__(self, llm: LLMPort) -> None:
        self._llm = llm

    def _extract_text(self, file_path: str) -> str:
        path = Path(file_path)
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return _read_pdf(path)
        if suffix == ".docx":
            return _read_docx(path)
        if suffix in {".txt", ".md"}:
            return path.read_text(encoding="utf-8")
        raise ValueError(f"Unsupported CV format: {suffix}")

    async def parse(self, file_path: str, contact_email: str = "") -> CandidateProfile:
        text = self._extract_text(file_path)
        return await self._llm.extract_candidate_profile(text, contact_email)
