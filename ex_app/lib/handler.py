# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Process one Task Processing task: description in, .docx or .pdf file out."""
import asyncio

from ex_app.lib.generator import DOCX_MIME, PDF_MIME, build_docx, docx_to_pdf
from ex_app.lib.llm import DocgenError, write_markdown


async def handle_task(task: dict, nc) -> None:
    task_id = task["id"]
    api = nc.providers.task_processing
    try:
        if task.get("userId"):
            await nc.set_user(task["userId"])
        description = task["input"]["text"]
        target_format = task["input"].get("target_format") or "docx"
        if target_format not in ("docx", "pdf"):
            raise DocgenError(f'The format "{target_format}" is not supported yet. Supported: "docx" and "pdf".')
        markdown = await write_markdown(nc, description)
        data = build_docx(markdown)
        if target_format == "pdf":
            # LibreOffice takes seconds: keep it off the event loop so the app stays responsive.
            pdf = await asyncio.to_thread(docx_to_pdf, data)
            result_file = ("document.pdf", pdf, PDF_MIME)
        else:
            result_file = ("document.docx", data, DOCX_MIME)
        file_id = await api.upload_result_file(task_id, result_file)
        await api.report_result(task_id, output={"file": file_id})
    except Exception as e:  # noqa: BLE001 - every failure must reach the task, or it hangs
        message = str(e) if isinstance(e, DocgenError) else None
        await api.report_result(
            task_id,
            error_message=f"{type(e).__name__}: {e}",
            user_facing_error_message=message,
        )
