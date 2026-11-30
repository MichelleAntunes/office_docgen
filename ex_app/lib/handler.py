# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Process one Task Processing task: description in, office file out (.docx/.pdf or .xlsx/.ods)."""
import asyncio

from ex_app.lib.config import SPREADSHEET_TASK_TYPE_ID
from ex_app.lib.generator import DOCX_MIME, PDF_MIME, build_docx, convert_with_libreoffice, docx_to_pdf
from ex_app.lib.llm import DocgenError, write_markdown
from ex_app.lib.spreadsheet import ODS_MIME, XLSX_MIME, SpreadsheetError, build_xlsx

DOCUMENT_FORMATS = ("docx", "pdf")
SPREADSHEET_FORMATS = ("xlsx", "ods")


def _make_document(markdown: str, target_format: str):
    data = build_docx(markdown)
    if target_format == "pdf":
        return "document.pdf", docx_to_pdf(data), PDF_MIME
    return "document.docx", data, DOCX_MIME


def _make_spreadsheet(markdown: str, target_format: str):
    try:
        data = build_xlsx(markdown)
    except SpreadsheetError as e:
        raise DocgenError(str(e)) from e
    if target_format == "ods":
        return "spreadsheet.ods", convert_with_libreoffice(data, "xlsx", "ods"), ODS_MIME
    return "spreadsheet.xlsx", data, XLSX_MIME


async def handle_task(task: dict, nc) -> None:
    task_id = task["id"]
    api = nc.providers.task_processing
    try:
        if task.get("userId"):
            await nc.set_user(task["userId"])
        spreadsheet = task.get("type") == SPREADSHEET_TASK_TYPE_ID
        formats = SPREADSHEET_FORMATS if spreadsheet else DOCUMENT_FORMATS
        description = task["input"]["text"]
        target_format = task["input"].get("target_format") or formats[0]
        if target_format not in formats:
            supported = " and ".join(f'"{f}"' for f in formats)
            raise DocgenError(f'The format "{target_format}" is not supported yet. Supported: {supported}.')
        markdown = await write_markdown(nc, description, kind="spreadsheet" if spreadsheet else "document")
        make = _make_spreadsheet if spreadsheet else _make_document
        # LibreOffice takes seconds: keep the conversion off the event loop so the app stays responsive.
        result_file = await asyncio.to_thread(make, markdown, target_format)
        file_id = await api.upload_result_file(task_id, result_file)
        await api.report_result(task_id, output={"file": file_id})
    except Exception as e:  # noqa: BLE001 - every failure must reach the task, or it hangs
        message = str(e) if isinstance(e, DocgenError) else None
        await api.report_result(
            task_id,
            error_message=f"{type(e).__name__}: {e}",
            user_facing_error_message=message,
        )
