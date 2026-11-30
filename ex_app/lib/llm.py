# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Let the instance's own text generation write the document content.

The Agent passes a *description* of the document, not its final text. The content is
written through Nextcloud's core:text2text task, i.e. by whatever provider the admin chose
for "Generate text" (a local model keeps the content on the company server).
"""
import asyncio
import os
import time

from ex_app.lib.generator import strip_code_fence

APP_ID = "office_docgen"

PROMPT = """Write the document described below in Markdown.
Rules:
- Output only the Markdown of the document, without any introduction, comment or code fence.
- Use only: headings (#, ##, ###), paragraphs, bullet lists (-), numbered lists (1.), **bold**, *italic* and pipe tables.
- Start with one top-level heading (#) that is the title of the document.
- Write in the language of the description.

Description of the document:
{description}
"""

SPREADSHEET_PROMPT = """Create the spreadsheet described below.
Rules:
- Output only Markdown, without any introduction, comment or code fence.
- Every sheet is a heading (##) with the sheet name, followed by one pipe table.
- The first row of each table holds the column names.
- Write numbers as plain numbers: no thousands separators, no currency symbols, no units inside number cells.
- You may use formulas that start with = and refer to cells (for example =SUM(B2:B6)).
- Do not write anything outside the headings and the tables.
- Write in the language of the description.

Description of the spreadsheet:
{description}
"""


class DocgenError(Exception):
    """A failure whose message may be shown to the user."""


def use_llm() -> bool:
    return os.environ.get("OFFICE_DOCGEN_USE_LLM", "1").lower() not in ("0", "false", "no")


async def write_markdown(
    nc, description: str, timeout: int = 600, poll: float = 3.0, kind: str = "document"
) -> str:
    """Return the Markdown for the described document (kind "spreadsheet": one table per sheet)."""
    if not use_llm():
        return description
    template = SPREADSHEET_PROMPT if kind == "spreadsheet" else PROMPT
    response = await nc.ocs(
        "POST",
        "/ocs/v1.php/taskprocessing/schedule",
        json={"type": "core:text2text", "appId": APP_ID, "input": {"input": template.format(description=description)}},
    )
    task_id = response["task"]["id"]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        await asyncio.sleep(poll)
        task = (await nc.ocs("GET", f"/ocs/v1.php/taskprocessing/task/{task_id}"))["task"]
        if task["status"] == "STATUS_SUCCESSFUL":
            return strip_code_fence(task["output"]["output"])
        if task["status"] in ("STATUS_FAILED", "STATUS_CANCELLED"):
            raise DocgenError("The text generation for the document failed.")
    raise DocgenError("The text generation for the document took too long.")
