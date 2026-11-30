"""Multi-format document ingestion for PDF, CSV, TXT, and Markdown corpora."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import pdfplumber
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".csv", ".txt", ".md", ".markdown"}
DEFAULT_MAX_FILE_BYTES = 25 * 1024 * 1024


@dataclass
class DocumentRecord:
    """Metadata and extracted content for one source document."""

    doc_id: str
    source_path: str
    file_name: str
    file_type: str
    status: str
    page_count: int = 0
    row_count: int = 0
    columns: dict[str, str] = field(default_factory=dict)
    chunk_count: int = 0
    extracted_text: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass
class DocumentChunk:
    """A retrieval-sized piece of a source document."""

    chunk_id: str
    doc_id: str
    source_path: str
    text: str
    chunk_index: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionResult:
    """Full result of processing a document folder."""

    documents: list[DocumentRecord] = field(default_factory=list)
    chunks: list[DocumentChunk] = field(default_factory=list)
    skipped_files: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def file_count(self) -> int:
        return len(self.documents)

    @property
    def chunk_count(self) -> int:
        return len(self.chunks)

    @property
    def extracted_file_count(self) -> int:
        return sum(document.status == "extracted" for document in self.documents)

    def manifest(self) -> dict[str, Any]:
        """Return a JSON-serializable summary without copying extracted text."""

        return {
            "file_count": self.file_count,
            "extracted_file_count": self.extracted_file_count,
            "chunk_count": self.chunk_count,
            "documents": [
                {
                    **asdict(document),
                    "extracted_text": None,
                }
                for document in self.documents
            ],
            "skipped_files": self.skipped_files,
            "warnings": self.warnings,
        }


def chunk_text(
    text: str,
    chunk_size: int = 512,
    overlap: int = 76,
) -> list[str]:
    """Split text by whitespace-delimited tokens while preserving overlap."""

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size")

    tokens = re.findall(r"\S+", text)
    if not tokens:
        return []

    step = chunk_size - overlap
    return [" ".join(tokens[start : start + chunk_size]) for start in range(0, len(tokens), step)]


def ingest_folder(
    folder: str | Path,
    *,
    chunk_size: int = 512,
    overlap: int = 76,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> IngestionResult:
    """Ingest supported files from a folder recursively in deterministic order.

    Empty or image-only/scanned PDFs are retained in document metadata with an
    explicit warning, but no empty retrieval chunk is created. Unsupported files
    and files exceeding the configured limit are recorded under skipped_files.
    """

    root = Path(folder).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"Document folder does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Expected a document folder: {root}")

    result = IngestionResult()
    candidates = sorted(
        (path for path in root.rglob("*") if path.is_file() and not path.name.startswith(".")),
        key=lambda path: path.as_posix().casefold(),
    )

    for path in candidates:
        suffix = path.suffix.lower()
        relative_path = path.relative_to(root).as_posix()
        if suffix not in SUPPORTED_EXTENSIONS:
            result.skipped_files.append(
                {
                    "source_path": relative_path,
                    "reason": f"Unsupported file type: {suffix or 'unknown'}",
                }
            )
            continue

        try:
            size = path.stat().st_size
            if size > max_file_bytes:
                raise ValueError(
                    f"File is {size} bytes; configured limit is {max_file_bytes} bytes"
                )
            record, chunks = _ingest_one(
                path,
                relative_path,
                chunk_size=chunk_size,
                overlap=overlap,
            )
        except Exception as exc:
            result.skipped_files.append(
                {"source_path": relative_path, "reason": f"{type(exc).__name__}: {exc}"}
            )
            result.warnings.append(f"{relative_path}: ingestion failed ({type(exc).__name__})")
            continue

        result.documents.append(record)
        result.chunks.extend(chunks)
        result.warnings.extend(f"{relative_path}: {warning}" for warning in record.warnings)

    return result


def _ingest_one(
    path: Path,
    relative_path: str,
    *,
    chunk_size: int,
    overlap: int,
) -> tuple[DocumentRecord, list[DocumentChunk]]:
    content_hash = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    doc_id = f"{content_hash}-{path.stem[:40]}"
    suffix = path.suffix.lower()
    warnings: list[str] = []
    chunks: list[DocumentChunk] = []
    columns: dict[str, str] = {}
    page_count = 0
    row_count = 0

    if suffix == ".csv":
        frame = pd.read_csv(path)
        columns = {str(column): str(dtype) for column, dtype in frame.dtypes.items()}
        row_count = len(frame.index)
        for row_index, (_, row) in enumerate(frame.iterrows()):
            pairs = [f"{column}: {_format_cell(row[column])}" for column in frame.columns]
            row_text = " | ".join(pairs)
            for part_index, part in enumerate(chunk_text(row_text, chunk_size, overlap)):
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{doc_id}-row-{row_index}-part-{part_index}",
                        doc_id=doc_id,
                        source_path=relative_path,
                        text=part,
                        chunk_index=len(chunks),
                        metadata={
                            "row_index": row_index,
                            "columns": list(columns),
                            "file_type": "csv",
                        },
                    )
                )
        extracted_text = "\n".join(chunk.text for chunk in chunks)
        if row_count == 0:
            warnings.append("CSV contains a header but no data rows")
    elif suffix == ".pdf":
        page_texts, page_count, row_count, pdf_warnings = _extract_pdf(path)
        warnings.extend(pdf_warnings)
        extracted_text = "\n\n".join(text for _, text in page_texts if text.strip())
        for page_number, page_text in page_texts:
            page_heading = _first_pdf_heading(page_text)
            for part_index, part in enumerate(chunk_text(page_text, chunk_size, overlap)):
                metadata: dict[str, Any] = {"page": page_number, "file_type": "pdf"}
                if page_heading:
                    metadata["page_heading"] = page_heading
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{doc_id}-page-{page_number}-part-{part_index}",
                        doc_id=doc_id,
                        source_path=relative_path,
                        text=part,
                        chunk_index=len(chunks),
                        metadata=metadata,
                    )
                )
    else:
        extracted_text = _read_text(path)
        if extracted_text.strip():
            sections = _markdown_sections(extracted_text) if suffix in {".md", ".markdown"} else []
            parts = chunk_text(extracted_text, chunk_size, overlap)
            for index, part in enumerate(parts):
                metadata: dict[str, Any] = {"file_type": suffix.lstrip(".")}
                if sections:
                    metadata["section"] = _section_for_chunk(
                        extracted_text, index, chunk_size, overlap
                    )
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{doc_id}-chunk-{index}",
                        doc_id=doc_id,
                        source_path=relative_path,
                        text=part,
                        chunk_index=index,
                        metadata=metadata,
                    )
                )
        else:
            warnings.append("File contains no extractable text")

    status = "extracted" if chunks else "empty"
    if suffix == ".pdf" and not chunks:
        warnings.append(
            "PDF has no extractable text or tables; it may be scanned/image-only. "
            "OCR was not attempted."
        )
    record = DocumentRecord(
        doc_id=doc_id,
        source_path=relative_path,
        file_name=path.name,
        file_type=suffix.lstrip("."),
        status=status,
        page_count=page_count,
        row_count=row_count,
        columns=columns,
        chunk_count=len(chunks),
        extracted_text=extracted_text,
        warnings=warnings,
    )
    return record, chunks


def _first_pdf_heading(page_text: str) -> str | None:
    """Return a short, heading-like first PDF line for evaluation metadata."""

    lines = [re.sub(r"\\s+", " ", line).strip() for line in page_text.splitlines()]
    first = next((line for line in lines if line), "")
    if not first or len(first.split()) > 10 or re.search(r"[.!?]\\s*$", first):
        return None
    if not any(character.isalpha() for character in first):
        return None
    return first


def _extract_pdf(path: Path) -> tuple[list[tuple[int, str]], int, int, list[str]]:
    page_texts: list[tuple[int, str]] = []
    row_count = 0
    warnings: list[str] = []
    page_count = 0

    try:
        with pdfplumber.open(path) as pdf:
            page_count = len(pdf.pages)
            for page_number, page in enumerate(pdf.pages, start=1):
                pieces = [page.extract_text() or ""]
                tables = page.extract_tables() or []
                for table in tables:
                    if not table:
                        continue
                    row_count += len(table)
                    rendered = [" | ".join(_format_cell(cell) for cell in row) for row in table]
                    pieces.append("\n".join(rendered))
                page_texts.append((page_number, "\n".join(piece for piece in pieces if piece)))
    except Exception as exc:
        warnings.append(
            f"pdfplumber extraction failed ({type(exc).__name__}); trying pypdf fallback"
        )
        page_texts = []

    if not page_texts:
        try:
            reader = PdfReader(str(path), strict=False)
            page_count = len(reader.pages)
            page_texts = [
                (page_number, page.extract_text() or "")
                for page_number, page in enumerate(reader.pages, start=1)
            ]
        except Exception as exc:
            raise ValueError(
                f"PDF could not be read by pdfplumber or pypdf ({type(exc).__name__})"
            ) from exc

    if not any(text.strip() for _, text in page_texts):
        warnings.append("No text was extracted from the PDF")
    return page_texts, page_count, row_count, warnings


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return path.read_text(encoding="cp1252", errors="replace")


def _format_cell(value: Any) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def _markdown_sections(text: str) -> list[tuple[int, str]]:
    sections: list[tuple[int, str]] = []
    cursor = 0
    for line in text.splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if match:
            sections.append((cursor, match.group(1)))
        cursor += len(re.findall(r"\S+", line)) + 1
    return sections


def _section_for_chunk(
    text: str,
    chunk_index: int,
    chunk_size: int,
    overlap: int,
) -> str | None:
    start_token = chunk_index * (chunk_size - overlap)
    section: str | None = None
    for token_index, heading in _markdown_sections(text):
        if token_index <= start_token:
            section = heading
        else:
            break
    return section
