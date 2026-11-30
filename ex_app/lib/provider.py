# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The task type and the provider this app registers with Nextcloud Task Processing."""
from nc_py_api.ex_app.providers.task_processing import (
    ShapeDescriptor,
    ShapeEnumValue,
    ShapeType,
    TaskProcessingProvider,
    TaskType,
)

from ex_app.lib.config import SPREADSHEET_TASK_TYPE_ID, TASK_TYPE_ID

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

# The spreadsheet side. Context Agent asks for "richdocuments:text_to_spreadsheet_document".

SPREADSHEET_TASK_TYPE = TaskType(
    id=SPREADSHEET_TASK_TYPE_ID,
    name="Text to spreadsheet",
    description="Creates a spreadsheet from a description of the data it should contain",
    input_shape=[
        ShapeDescriptor(name="text", description="What the spreadsheet should contain", shape_type=ShapeType.TEXT),
        ShapeDescriptor(name="target_format", description="File format", shape_type=ShapeType.ENUM),
    ],
    output_shape=[
        ShapeDescriptor(name="file", description="The generated spreadsheet", shape_type=ShapeType.FILE),
    ],
)

SPREADSHEET_PROVIDER = TaskProcessingProvider(
    id="office_docgen:xlsx",
    name="Office spreadsheet generator",
    task_type=SPREADSHEET_TASK_TYPE_ID,
    expected_runtime=120,
    input_shape_enum_values={
        "target_format": [
            ShapeEnumValue(name="Excel (.xlsx)", value="xlsx"),
            ShapeEnumValue(name="OpenDocument (.ods)", value="ods"),
        ]
    },
    input_shape_defaults={"target_format": "xlsx"},
)

PROVIDERS = [(PROVIDER, TASK_TYPE), (SPREADSHEET_PROVIDER, SPREADSHEET_TASK_TYPE)]
