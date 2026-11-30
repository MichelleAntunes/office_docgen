# office_docgen

A Nextcloud app (ExApp) that lets the Assistant write **Word (.docx), PDF and Excel (.xlsx / .ods) files**, whatever office suite the
instance uses (Euro-Office, Collabora, ...). It builds the file itself, so it does not need `richdocuments`.

## Why

Context Agent's `generate_document` tool only appears when a Task Processing task type for documents is
registered, and today only Collabora's `richdocuments` app registers them. Instances that use Euro-Office
therefore cannot let the agent create Office documents. This app registers such a task type.

## How it works

1. The app registers a Task Processing provider and a task type (`office_docgen:text_to_document`:
   input `text` and `target_format`, output `file`).
2. When a task arrives (from the Assistant, or from Context Agent), the app asks the instance's own
   text generation (`core:text2text`, the provider chosen for "Generate text") to write the document
   in Markdown from the description.
3. It turns the Markdown into a `.docx` file and returns it as the task's output file.

The content is written by the provider you chose for "Generate text". With a local model nothing leaves your server.

## Install

The image is built by GitHub Actions when you push a tag (`git tag v0.1.0 && git push --tags`) and published to
`ghcr.io/michelleantunes/office_docgen`. Make the package public in the GitHub package settings, then on the Nextcloud server:

```
occ app_api:app:register office_docgen <your-deploy-daemon> \
  --info-xml https://raw.githubusercontent.com/MichelleAntunes/office_docgen/main/appinfo/info.xml
```

## Test it without the Agent

Create a task with the OCS API (use an app password) and poll it:

```
curl -u USER:APP_PASSWORD -H "OCS-APIRequest: true" -H "Accept: application/json" \
  -X POST https://YOUR-NEXTCLOUD/ocs/v1.php/taskprocessing/schedule \
  -d '{"type":"office_docgen:text_to_document","appId":"test","input":{"text":"A one page meeting agenda for the IT team","target_format":"docx"}}' \
  -H "Content-Type: application/json"

curl -u USER:APP_PASSWORD -H "OCS-APIRequest: true" -H "Accept: application/json" \
  https://YOUR-NEXTCLOUD/ocs/v1.php/taskprocessing/task/TASK_ID
```

When `status` is `STATUS_SUCCESSFUL`, the output holds the id of the generated file.

## Use it from Context Agent

Context Agent looks for fixed task type names (`FORMAT_TASK_TYPES` in its `doc_gen.py`). Two ways:

- **Experimental, no change in Context Agent:** on an instance *without* `richdocuments`, set the environment
  variables `OFFICE_DOCGEN_TASK_TYPE_ID=richdocuments:text_to_text_document` and
  `OFFICE_DOCGEN_SPREADSHEET_TASK_TYPE_ID=richdocuments:text_to_spreadsheet_document` for the app, so that it registers the
  name the agent already knows. Do not use this where Collabora is installed.
- **Proper:** a pull request to `nextcloud/context_agent` adding `office_docgen:text_to_document` to
  `FORMAT_TASK_TYPES` for the formats it serves.

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `OFFICE_DOCGEN_TASK_TYPE_ID` | `office_docgen:text_to_document` | The task type id to register |
| `OFFICE_DOCGEN_SPREADSHEET_TASK_TYPE_ID` | `office_docgen:text_to_spreadsheet` | The task type id registered for spreadsheets (the agent asks for `richdocuments:text_to_spreadsheet_document`) |
| `OFFICE_DOCGEN_USE_LLM` | `1` | `0`: use the task's text as the Markdown of the document, without asking a model |

## Status

Version 0.3: .docx and .pdf (the PDF is the Word file converted with headless LibreOffice, so both look the same), and spreadsheets: .xlsx (header row, number cells, formulas, one sheet per table) and .ods (the xlsx converted with LibreOffice). Nextcloud's `/trigger` call wakes the worker at once, so a task starts without waiting for the 5 second poll. The Markdown-to-docx conversion and the task handling are covered by tests with a faked
Nextcloud. **Not yet tested against a live Nextcloud**: the registration, the file upload and the output file in a real
Task Processing run. Slides are left to the SlidePrepper app.

## Development

```
pip install -r requirements.txt pytest
PYTHONPATH=. pytest -q tests
```

## License

AGPL-3.0-or-later. `start.sh`, `healthcheck.sh` and the FRP client part of the `Dockerfile` come from Nextcloud's
[context_agent](https://github.com/nextcloud/context_agent).
