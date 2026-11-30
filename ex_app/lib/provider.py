# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The task type and the provider this app registers with Nextcloud Task Processing."""
import os

from nc_py_api.ex_app.providers.task_processing import (
    ShapeDescriptor,
    ShapeEnumValue,
    ShapeType,
    TaskProcessingProvider,
    TaskType,
)

# The identifier Context Agent looks up. Default: this app's own type.
# For instances without Collabora/richdocuments, set OFFICE_DOCGEN_TASK_TYPE_ID to
# "richdocuments:text_to_text_document" to make Context Agent's generate_document tool
# see this app today, without any change in Context Agent (experimental).
TASK_TYPE_ID = os.environ.get("OFFICE_DOCGEN_TASK_TYPE_ID", "office_docgen:text_to_document")

TASK_TYPE = TaskType(
    id=TASK_TYPE_ID,
    name="Text to document",
    description="Writes an office document from a description of what it should contain",
    input_shape=[
        ShapeDescriptor(name="text", description="What the document should contain", shape_type=ShapeType.TEXT),
        ShapeDescriptor(name="target_format", description="File format", shape_type=ShapeType.ENUM),
    ],
    output_shape=[
        ShapeDescriptor(name="file", description="The generated document", shape_type=ShapeType.FILE),
    ],
)

PROVIDER = TaskProcessingProvider(
    id="office_docgen:docx",
    name="Office document generator",
    task_type=TASK_TYPE_ID,
    expected_runtime=120,
    input_shape_enum_values={
        "target_format": [
            ShapeEnumValue(name="Word (.docx)", value="docx"),
            ShapeEnumValue(name="PDF (.pdf)", value="pdf"),
        ]
    },
    input_shape_defaults={"target_format": "docx"},
)
