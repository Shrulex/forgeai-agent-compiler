"""Tests for multi-format ingestion and empty/scanned PDF handling."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

from src.ingest import _first_pdf_heading, chunk_text, ingest_folder


def _make_pdf(path: Path, pages: list[list[list[str]]]) -> None:
    document = SimpleDocTemplate(str(path), pagesize=letter)
    story = []
    for page_index, rows in enumerate(pages):
        if page_index:
            from reportlab.platypus import PageBreak

            story.append(PageBreak())
        table = Table(rows, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(table)
    document.build(story)


def test_pdf_heading_detector_ignores_sentence_lines() -> None:
    assert (
        _first_pdf_heading(
            "Security and Access Policy\\nEmployees must use multi-factor authentication."
        )
        == "Security and Access Policy"
    )
    assert _first_pdf_heading("Employees must use multi-factor authentication.") is None


def test_chunk_text_validates_overlap_and_preserves_context() -> None:
    tokens = [f"word{i}" for i in range(11)]
    chunks = chunk_text(" ".join(tokens), chunk_size=5, overlap=2)

    assert len(chunks) == 4
    assert chunks[0].split()[-2:] == chunks[1].split()[:2]
    assert chunks[1].split()[-2:] == chunks[2].split()[:2]
    assert chunks[2].split()[-2:] == chunks[3].split()[:2]


def test_ingests_csv_text_markdown_and_multipage_pdf(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("A plain text policy note.", encoding="utf-8")
    (tmp_path / "readme.md").write_text(
        "# Leave policy\nAnnual leave is 24 days.\n\n## Carry forward\n"
        "Unused days may be carried forward subject to approval.",
        encoding="utf-8",
    )
    (tmp_path / "parts.csv").write_text(
        "part_id,quantity,unit_price\nP-100,12,19.5\nP-200,3,125.0\n",
        encoding="utf-8",
    )
    _make_pdf(
        tmp_path / "policy.pdf",
        [
            [["Policy", "Value"], ["Annual leave", "24 days"]],
            [["Rule", "Details"], ["Carry forward", "Manager approval required"]],
        ],
    )

    result = ingest_folder(tmp_path, chunk_size=80, overlap=8)

    assert result.file_count == 4
    assert result.extracted_file_count == 4
    assert result.chunk_count >= 6

    csv_doc = next(document for document in result.documents if document.file_type == "csv")
    assert csv_doc.row_count == 2
    assert csv_doc.columns == {
        "part_id": "str",
        "quantity": "int64",
        "unit_price": "float64",
    }

    pdf_doc = next(document for document in result.documents if document.file_type == "pdf")
    assert pdf_doc.page_count == 2
    assert pdf_doc.row_count >= 4
    assert "24 days" in pdf_doc.extracted_text
    assert "Manager approval required" in pdf_doc.extracted_text

    md_chunks = [chunk for chunk in result.chunks if chunk.source_path == "readme.md"]
    assert md_chunks
    assert any("Leave policy" in str(chunk.metadata.get("section", "")) for chunk in md_chunks)


def test_empty_pdf_is_flagged_and_does_not_create_empty_chunks(tmp_path: Path) -> None:
    from reportlab.pdfgen import canvas

    pdf_path = tmp_path / "scanned_or_blank.pdf"
    canvas_doc = canvas.Canvas(str(pdf_path))
    canvas_doc.showPage()
    canvas_doc.save()

    result = ingest_folder(tmp_path)

    assert result.file_count == 1
    assert result.chunk_count == 0
    assert result.documents[0].status == "empty"
    assert any("OCR was not attempted" in warning for warning in result.documents[0].warnings)


def test_unsupported_and_oversized_files_are_recorded(tmp_path: Path) -> None:
    (tmp_path / "archive.bin").write_bytes(b"not a supported document")
    (tmp_path / "large.txt").write_text("0123456789", encoding="utf-8")

    result = ingest_folder(tmp_path, max_file_bytes=5)

    assert result.file_count == 0
    assert len(result.skipped_files) == 2
    assert any("Unsupported file type" in item["reason"] for item in result.skipped_files)
    assert any("configured limit" in item["reason"] for item in result.skipped_files)
