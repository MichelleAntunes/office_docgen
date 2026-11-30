# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Markdown (one pipe table per sheet) -> .xlsx."""
import io
import re

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ODS_MIME = "application/vnd.oasis.opendocument.spreadsheet"

_HEADING = re.compile(r"^#{1,6}\s+(.*\S)\s*$")
_SEPARATOR = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_INT = re.compile(r"^-?\d+$")
_DECIMAL = re.compile(r"^-?\d+[.,]\d+$")
_PERCENT = re.compile(r"^(-?\d+(?:[.,]\d+)?)\s?%$")
# A formula is kept only if it is plain arithmetic/functions on cell references. Anything with
# quotes, brackets, sheet or file references, or links stays text: the content comes from a model.
_SAFE_FORMULA = re.compile(r"^=[A-Za-z0-9_+\-*/^(),.:;$% <>=]+$")
_INLINE = re.compile(r"\*\*([^*]+)\*\*|\*([^*]+)\*|`([^`]+)`")
_BAD_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")


# Formulas inside an .xlsx file are always stored with English function names and "," between arguments,
# whatever language the user's Excel shows. The model often writes them the German/Portuguese way
# (=SUMME(D2:D4), =SOMA(D2:D4)), which Excel then rejects as #NAME?.
_FUNCTION_NAMES = {
    "SUMME": "SUM", "SOMA": "SUM", "SOMME": "SUM",
    "MITTELWERT": "AVERAGE", "MEDIA": "AVERAGE", "MOYENNE": "AVERAGE",
    "ANZAHL": "COUNT", "ANZAHL2": "COUNTA",
    "WENN": "IF", "SE": "IF", "SI": "IF",
    "RUNDEN": "ROUND", "AUFRUNDEN": "ROUNDUP", "ABRUNDEN": "ROUNDDOWN",
    "PRODUKT": "PRODUCT", "SUMMEWENN": "SUMIF", "ZAEHLENWENN": "COUNTIF",
    "UND": "AND", "ODER": "OR", "NICHT": "NOT",
    "WURZEL": "SQRT", "POTENZ": "POWER", "HEUTE": "TODAY", "JETZT": "NOW",
}
_FUNCTION_CALL = re.compile(r"([A-Za-z0-9_]+)\(")


def _english_formula(formula: str) -> str:
    def rename(match: re.Match) -> str:
        name = match.group(1)
        return _FUNCTION_NAMES.get(name.upper(), name) + "("

    return _FUNCTION_CALL.sub(rename, formula).replace(";", ",")


class SpreadsheetError(ValueError):
    """The text has no table to build a sheet from."""


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [cell.strip() for cell in line.split("|")]


def _plain(text: str) -> str:
    return _INLINE.sub(lambda m: m.group(1) or m.group(2) or m.group(3), text)


def _number(text: str) -> float | int:
    return float(text.replace(",", ".")) if re.search(r"[.,]", text) else int(text)


def _cell_value(raw: str):
    """Return (value, number_format or None, is_text_forced)."""
    text = _plain(raw).strip()
    if not text:
        return None, None, False
    if text.startswith("="):
        if _SAFE_FORMULA.match(text):
            return _english_formula(text), None, False
        return text, None, True
    percent = _PERCENT.match(text)
    if percent:
        return _number(percent.group(1)) / 100, "0.0%", False
    if _INT.match(text):
        return int(text), None, False
    if _DECIMAL.match(text):
        return _number(text), None, False
    return text, None, False


def _sheet_name(name: str, used: set[str]) -> str:
    base = _BAD_SHEET_CHARS.sub(" ", name).strip().strip("'")[:28] or "Sheet"
    candidate, n = base, 2
    while candidate.lower() in used:
        candidate = f"{base} {n}"
        n += 1
    used.add(candidate.lower())
    return candidate


def parse_tables(markdown: str) -> list[tuple[str, list[list[str]]]]:
    """(sheet name, rows) for every pipe table; the name is the heading right above the table."""
    tables: list[tuple[str, list[list[str]]]] = []
    heading, current = "", None
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            if current is None:
                current = []
                tables.append((heading, current))
            if not _SEPARATOR.match(stripped):
                current.append(_split_row(stripped))
            continue
        current = None
        match = _HEADING.match(stripped)
        if match:
            heading = _plain(match.group(1))
    return [(name, rows) for name, rows in tables if rows]


def build_xlsx(markdown: str) -> bytes:
    tables = parse_tables(markdown)
    if not tables:
        raise SpreadsheetError("The generated text contains no table, so there is nothing to put in a spreadsheet.")
    workbook = Workbook()
    workbook.remove(workbook.active)
    used: set[str] = set()
    for index, (name, rows) in enumerate(tables, start=1):
        sheet = workbook.create_sheet(_sheet_name(name or f"Sheet{index}", used))
        widest = max(len(row) for row in rows)
        widths = [8] * widest
        for r, row in enumerate(rows, start=1):
            for c in range(1, widest + 1):
                raw = row[c - 1] if c <= len(row) else ""
                value, number_format, force_text = _cell_value(raw)
                cell = sheet.cell(row=r, column=c, value=value)
                if force_text:
                    cell.data_type = "s"
                if number_format:
                    cell.number_format = number_format
                if r == 1:
                    cell.font = Font(bold=True)
                    cell.fill = PatternFill("solid", fgColor="DDE6F0")
                shown = len(str(value)) if value is not None else 0
                widths[c - 1] = min(max(widths[c - 1], shown + 2), 60)
        for c, width in enumerate(widths, start=1):
            sheet.column_dimensions[get_column_letter(c)].width = width
        sheet.freeze_panes = "A2"
        if len(rows) > 1:
            sheet.auto_filter.ref = f"A1:{get_column_letter(widest)}{len(rows)}"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
