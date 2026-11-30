# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Turn a small subset of Markdown into a DOCX file.

Supported: headings (#..######), paragraphs, bullet and numbered lists
(two levels of nesting by indentation), **bold**, *italic*, `code`, fenced code
blocks and pipe tables. Everything else is written as plain text.
"""
import io
import os
import re
import shutil
import subprocess
import tempfile

from docx import Document

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF_MIME = "application/pdf"

_INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)")
_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_NUMBERED = re.compile(r"^(\s*)\d+[.)]\s+(.*)$")
_TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def strip_code_fence(text: str) -> str:
    """Models often wrap their whole answer in a ```markdown fence; remove it."""
    stripped = text.strip()
    match = re.match(r"^```[a-zA-Z]*\n(.*)\n```$", stripped, re.DOTALL)
    return match.group(1) if match else stripped


def _add_inline(paragraph, text: str) -> None:
    for part in _INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            paragraph.add_run(part[1:-1]).italic = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            paragraph.add_run(part[1:-1]).font.name = "Courier New"
        else:
            paragraph.add_run(part)


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _add_table(doc, lines: list[str]) -> None:
    rows = [_split_row(line) for line in lines if not _TABLE_SEPARATOR.match(line.strip())]
    if not rows:
        return
    width = max(len(row) for row in rows)
    table = doc.add_table(rows=len(rows), cols=width)
    table.style = "Table Grid"
    for r, row in enumerate(rows):
        for c in range(width):
            cell = table.cell(r, c)
            cell.text = ""
            _add_inline(cell.paragraphs[0], row[c] if c < len(row) else "")
            if r == 0:
                for run in cell.paragraphs[0].runs:
                    run.bold = True


def _list_style(kind: str, indent: str) -> str:
    base = "List Bullet" if kind == "bullet" else "List Number"
    return base + " 2" if len(indent.replace("\t", "  ")) >= 2 else base


def build_docx(markdown: str) -> bytes:
    """Render Markdown text into the bytes of a .docx file."""
    doc = Document()
    lines = strip_code_fence(markdown).splitlines()
    paragraph_lines: list[str] = []
    first_heading_done = False
    i = 0

    def flush_paragraph():
        if paragraph_lines:
            _add_inline(doc.add_paragraph(), " ".join(s.strip() for s in paragraph_lines))
            paragraph_lines.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            flush_paragraph()
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            paragraph = doc.add_paragraph()
            paragraph.add_run("\n".join(code)).font.name = "Courier New"
            i += 1
            continue

        if stripped.startswith("|"):
            flush_paragraph()
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            _add_table(doc, table_lines)
            continue

        if not stripped:
            flush_paragraph()
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            flush_paragraph()
            i += 1
            continue

        heading = _HEADING.match(stripped)
        if heading:
            flush_paragraph()
            level = len(heading.group(1))
            if level == 1 and not first_heading_done:
                doc.add_heading(heading.group(2), level=0)  # the document title
            else:
                doc.add_heading(heading.group(2), level=level)
            first_heading_done = True
            i += 1
            continue

        bullet = _BULLET.match(line)
        numbered = _NUMBERED.match(line)
        if bullet or numbered:
            flush_paragraph()
            match, kind = (bullet, "bullet") if bullet else (numbered, "numbered")
            _add_inline(doc.add_paragraph(style=_list_style(kind, match.group(1))), match.group(2))
            i += 1
            continue

        paragraph_lines.append(line)
        i += 1

    flush_paragraph()
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def convert_with_libreoffice(data: bytes, source_ext: str, target_ext: str, timeout: int = 120) -> bytes:
    """Convert a file with headless LibreOffice, so the result looks like the original."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError(
            f"LibreOffice is not installed in this container, {target_ext.upper()} output is not available"
        )
    with tempfile.TemporaryDirectory(prefix="docgen_") as work:
        source = os.path.join(work, f"document.{source_ext}")
        with open(source, "wb") as f:
            f.write(data)
        # A private profile directory: parallel conversions must not share (and lock) one profile.
        profile = "file://" + os.path.join(work, "profile")
        result = subprocess.run(
            [soffice, f"-env:UserInstallation={profile}", "--headless", "--convert-to", target_ext,
             "--outdir", work, source],
            capture_output=True, timeout=timeout, check=False,
        )
        target = os.path.join(work, f"document.{target_ext}")
        if result.returncode != 0 or not os.path.exists(target):
            raise RuntimeError(f"{target_ext.upper()} conversion failed: {result.stderr.decode(errors='replace')[-300:]}")
        with open(target, "rb") as f:
            return f.read()


def docx_to_pdf(data: bytes, timeout: int = 120) -> bytes:
    return convert_with_libreoffice(data, "docx", "pdf", timeout)
