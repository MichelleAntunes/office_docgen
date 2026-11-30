# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The task type ids this app registers (kept apart so they can be read without nc_py_api)."""
import os

# The identifiers Context Agent looks up. Defaults: this app's own types.
# For instances without Collabora/richdocuments, set the variables to the names the agent already knows
# ("richdocuments:text_to_text_document" and "richdocuments:text_to_spreadsheet_document") to make
# Context Agent's generate_document tool see this app today, without any change in Context Agent (experimental).
TASK_TYPE_ID = os.environ.get("OFFICE_DOCGEN_TASK_TYPE_ID", "office_docgen:text_to_document")
SPREADSHEET_TASK_TYPE_ID = os.environ.get("OFFICE_DOCGEN_SPREADSHEET_TASK_TYPE_ID", "office_docgen:text_to_spreadsheet")
