# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run with:  PYTHONPATH=. pytest tests/   (the network layer is faked)"""
import asyncio
import io
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from docx import Document  # noqa: E402

from ex_app.lib import llm  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from ex_app.lib.config import SPREADSHEET_TASK_TYPE_ID  # noqa: E402
from ex_app.lib.generator import build_docx, strip_code_fence  # noqa: E402
from ex_app.lib.handler import handle_task  # noqa: E402
from ex_app.lib.spreadsheet import SpreadsheetError, build_xlsx  # noqa: E402

SAMPLE = """# Meeting summary

Intro line one
continues here with **bold** and *italic* and `code`.

## Decisions
- First decision
  - A nested point
- Second decision

1. Step one
2. Step two

| Name | Role |
|------|------|
| Ana  | Dev  |
| Bob  | Ops  |

```
print("hello")
```
"""


def _open(data: bytes) -> Document:
    return Document(io.BytesIO(data))


def test_docx_structure():
    doc = _open(build_docx(SAMPLE))
    styles = [(p.style.name, p.text) for p in doc.paragraphs if p.text]
    assert ("Title", "Meeting summary") in styles
    assert ("Heading 2", "Decisions") in styles
    assert ("List Bullet", "First decision") in styles
    assert ("List Bullet 2", "A nested point") in styles
    assert ("List Number", "Step one") in styles
    # consecutive plain lines form one paragraph
    assert any(t == "Intro line one continues here with bold and italic and code." for _, t in styles)
    assert len(doc.tables) == 1
    assert [c.text for c in doc.tables[0].rows[0].cells] == ["Name", "Role"]
    assert [c.text for c in doc.tables[0].rows[1].cells] == ["Ana", "Dev"]
    bold = [r for p in doc.paragraphs for r in p.runs if r.bold and r.text == "bold"]
    assert bold


def test_strip_code_fence():
    assert strip_code_fence("```markdown\n# T\ntext\n```") == "# T\ntext"
    assert strip_code_fence("# T") == "# T"


class FakeApi:
    def __init__(self):
        self.uploaded = None
        self.result = None

    async def upload_result_file(self, task_id, file):
        self.uploaded = (task_id, file)
        return 4711

    async def report_result(self, task_id, output=None, error_message=None, user_facing_error_message=None):
        self.result = dict(task_id=task_id, output=output, error=error_message, user=user_facing_error_message)


class FakeNc:
    """Answers the text2text schedule and poll calls like Nextcloud does."""

    def __init__(self, status="STATUS_SUCCESSFUL"):
        self.status = status
        self.user = None
        self.calls = []
        self.providers = type("P", (), {"task_processing": FakeApi()})()

    async def set_user(self, user):
        self.user = user

    async def ocs(self, method, path, json=None, **kw):
        self.calls.append((method, path))
        if method == "POST":
            return {"task": {"id": 7, "status": "STATUS_SCHEDULED"}}
        return {"task": {"id": 7, "status": self.status, "output": {"output": "```markdown\n# Written\n\nBody\n```"}}}


def _task(**inp):
    return {"id": 99, "userId": "michelle", "input": {"text": "write something", "target_format": "docx", **inp}}


def test_handler_success(monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", lambda *_a, **_k: _done())
    nc = FakeNc()
    asyncio.run(handle_task(_task(), nc))
    api = nc.providers.task_processing
    assert nc.user == "michelle"
    assert api.result["output"] == {"file": 4711} and api.result["error"] is None
    name, data, mime = api.uploaded[1]
    assert name == "document.docx" and mime.endswith("wordprocessingml.document")
    assert [p.text for p in _open(data).paragraphs if p.text] == ["Written", "Body"]
    assert ("POST", "/ocs/v1.php/taskprocessing/schedule") in nc.calls


def test_handler_without_llm(monkeypatch):
    monkeypatch.setenv("OFFICE_DOCGEN_USE_LLM", "0")
    nc = FakeNc()
    asyncio.run(handle_task(_task(text="# Direct\n\ntext"), nc))
    assert nc.calls == []
    assert nc.providers.task_processing.result["output"] == {"file": 4711}


def test_handler_reports_llm_failure(monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", lambda *_a, **_k: _done())
    nc = FakeNc(status="STATUS_FAILED")
    asyncio.run(handle_task(_task(), nc))
    result = nc.providers.task_processing.result
    assert result["output"] is None and "failed" in result["user"]


def test_handler_rejects_other_formats():
    nc = FakeNc()
    asyncio.run(handle_task(_task(target_format="odt"), nc))
    result = nc.providers.task_processing.result
    assert result["output"] is None and "odt" in result["user"]


@pytest.mark.skipif(not (shutil.which("soffice") or shutil.which("libreoffice")), reason="LibreOffice not installed")
def test_handler_pdf(monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", lambda *_a, **_k: _done())
    nc = FakeNc()
    asyncio.run(handle_task(_task(target_format="pdf"), nc))
    api = nc.providers.task_processing
    assert api.result["output"] == {"file": 4711} and api.result["error"] is None
    name, data, mime = api.uploaded[1]
    assert name == "document.pdf" and mime == "application/pdf"
    assert data.startswith(b"%PDF")


def test_pdf_without_libreoffice_reports_error(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda *_a, **_k: None)
    monkeypatch.setenv("OFFICE_DOCGEN_USE_LLM", "0")
    nc = FakeNc()
    asyncio.run(handle_task(_task(text="# T\n\nx", target_format="pdf"), nc))
    result = nc.providers.task_processing.result
    assert result["output"] is None and "LibreOffice" in result["error"]


async def _done():
    return None


SHEET_MD = """## Budget
| Item | Qty | Price | Total |
|------|-----|-------|-------|
| Pens | 10 | 1,5 | =B2*C2 |
| Paper | 3 | 4.25 | =B3*C3 |
| Share | 12% | | =SUM(D2:D3) |

## Notes
| Note |
|------|
| **Check** the numbers |
"""


def _sheet(data: bytes):
    return load_workbook(io.BytesIO(data))


def test_xlsx_structure_and_types():
    wb = _sheet(build_xlsx(SHEET_MD))
    assert wb.sheetnames == ["Budget", "Notes"]
    ws = wb["Budget"]
    assert [c.value for c in ws[1]] == ["Item", "Qty", "Price", "Total"]
    assert ws["A1"].font.bold and ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:D4"
    assert ws["B2"].value == 10 and ws["C2"].value == 1.5 and ws["C3"].value == 4.25  # real numbers
    assert ws["D2"].value == "=B2*C2" and ws["D4"].value == "=SUM(D2:D3)"  # formulas kept
    assert ws["B4"].value == 0.12 and ws["B4"].number_format == "0.0%"
    assert ws["C4"].value is None
    assert _sheet(build_xlsx(SHEET_MD))["Notes"]["A2"].value == "Check the numbers"  # markdown stripped


def test_xlsx_formula_names_are_english():
    md = "| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n| =SUMME(A2:A3) | =summe(A2;B3) |\n| =SOMA(A2:A3) | =B2*A2 |\n"
    ws = _sheet(build_xlsx(md)).active
    assert [ws["A4"].value, ws["B4"].value] == ["=SUM(A2:A3)", "=SUM(A2,B3)"]
    assert [ws["A5"].value, ws["B5"].value] == ["=SUM(A2:A3)", "=B2*A2"]


def test_xlsx_unsafe_formula_stays_text():
    wb = _sheet(build_xlsx('| A |\n|---|\n| =HYPERLINK("http://evil","x") |\n| =\'[book]Sheet\'!A1 |\n'))
    ws = wb.active
    assert ws["A2"].data_type == "s" and ws["A3"].data_type == "s"


def test_xlsx_sheet_names_unique_and_clean():
    md = "## Sales/2026\n| a |\n|---|\n| 1 |\n\n## Sales/2026\n| a |\n|---|\n| 2 |\n"
    names = _sheet(build_xlsx(md)).sheetnames
    assert len(set(n.lower() for n in names)) == 2 and all("/" not in n for n in names)


def test_xlsx_without_table_fails_clearly():
    with pytest.raises(SpreadsheetError):
        build_xlsx("# just text\n\nno table here")


def _sheet_task(**inp):
    return {"id": 98, "userId": "michelle", "type": SPREADSHEET_TASK_TYPE_ID,
            "input": {"text": "a budget", "target_format": "xlsx", **inp}}


class SheetNc(FakeNc):
    async def ocs(self, method, path, json=None, **kw):
        self.calls.append((method, path))
        if method == "POST":
            self.prompt = json["input"]["input"]
            return {"task": {"id": 7, "status": "STATUS_SCHEDULED"}}
        return {"task": {"id": 7, "status": self.status, "output": {"output": "```markdown\n" + SHEET_MD + "```"}}}


def test_handler_xlsx(monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", lambda *_a, **_k: _done())
    nc = SheetNc()
    asyncio.run(handle_task(_sheet_task(), nc))
    api = nc.providers.task_processing
    assert api.result["output"] == {"file": 4711} and api.result["error"] is None
    name, data, mime = api.uploaded[1]
    assert name == "spreadsheet.xlsx" and mime.endswith("spreadsheetml.sheet")
    assert _sheet(data).sheetnames == ["Budget", "Notes"]
    assert "pipe table" in nc.prompt  # the spreadsheet prompt, not the document one


@pytest.mark.skipif(not (shutil.which("soffice") or shutil.which("libreoffice")), reason="LibreOffice not installed")
def test_handler_ods(monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", lambda *_a, **_k: _done())
    nc = SheetNc()
    asyncio.run(handle_task(_sheet_task(target_format="ods"), nc))
    name, data, mime = nc.providers.task_processing.uploaded[1]
    assert name == "spreadsheet.ods" and mime == "application/vnd.oasis.opendocument.spreadsheet"
    assert data[:2] == b"PK"


def test_handler_spreadsheet_rejects_document_formats():
    nc = SheetNc()
    asyncio.run(handle_task(_sheet_task(target_format="pdf"), nc))
    result = nc.providers.task_processing.result
    assert result["output"] is None and "pdf" in result["user"]


def test_handler_spreadsheet_without_table_reports_user_message(monkeypatch):
    monkeypatch.setenv("OFFICE_DOCGEN_USE_LLM", "0")
    nc = SheetNc()
    task = _sheet_task(text="only words, no table")
    asyncio.run(handle_task(task, nc))
    result = nc.providers.task_processing.result
    assert result["output"] is None and "no table" in result["user"]


def test_trigger_wakes_the_poll_loop():
    pytest.importorskip("nc_py_api")
    from ex_app.lib import main

    async def run():
        main.WAKE.clear()
        assert await main.trigger("office_docgen:docx") == {}
        assert main.WAKE.is_set()
        await asyncio.wait_for(main._sleep_or_wake(), 1)  # returns at once, not after 5 s
        assert not main.WAKE.is_set()

    asyncio.run(run())
