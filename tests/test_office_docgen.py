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
from ex_app.lib.generator import build_docx, strip_code_fence  # noqa: E402
from ex_app.lib.handler import handle_task  # noqa: E402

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
