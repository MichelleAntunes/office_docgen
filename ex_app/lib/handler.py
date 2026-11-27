# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Process one Task Processing task: description in, .docx file out."""
from ex_app.lib.generator import DOCX_MIME, build_docx
from ex_app.lib.llm import DocgenError, write_markdown


async def handle_task(task: dict, nc) -> None:
    task_id = task["id"]
    api = nc.providers.task_processing
    try:
        if task.get("userId"):
            await nc.set_user(task["userId"])
        description = task["input"]["text"]
        target_format = task["input"].get("target_format") or "docx"
        if target_format != "docx":
            raise DocgenError(f'The format "{target_format}" is not supported yet. Only "docx" is.')
        markdown = await write_markdown(nc, description)
        data = build_docx(markdown)
        file_id = await api.upload_result_file(task_id, ("document.docx", data, DOCX_MIME))
        await api.report_result(task_id, output={"file": file_id})
    except Exception as e:  # noqa: BLE001 - every failure must reach the task, or it hangs
        message = str(e) if isinstance(e, DocgenError) else None
        await api.report_result(
            task_id,
            error_message=f"{type(e).__name__}: {e}",
            user_facing_error_message=message,
        )
