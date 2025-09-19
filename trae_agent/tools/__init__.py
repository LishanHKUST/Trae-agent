# Copyright (c) 2025 ByteDance Ltd. and/or its affiliates
# SPDX-License-Identifier: MIT

"""Tools module for Trae Agent."""

from __future__ import annotations

import logging

from trae_agent.tools.base import Tool, ToolCall, ToolExecutor, ToolResult
from trae_agent.tools.bash_tool import BashTool
from trae_agent.tools.ckg_tool import CKGTool
from trae_agent.tools.edit_tool import TextEditorTool
from trae_agent.tools.json_edit_tool import JSONEditTool
from trae_agent.tools.sequential_thinking_tool import SequentialThinkingTool
from trae_agent.tools.task_done_tool import TaskDoneTool

LOGGER = logging.getLogger(__name__)

SagaPlannerTool: type[Tool] | None

try:
    from trae_agent.tools.saga_planner_tool import SagaPlannerTool as _SagaPlannerTool
except ModuleNotFoundError as error:  # pragma: no cover - optional dependency
    LOGGER.debug("Saga planner tool unavailable: %s", error)
    _SagaPlannerTool = None

SagaPlannerTool = _SagaPlannerTool

__all__ = [
    "Tool",
    "ToolResult",
    "ToolCall",
    "ToolExecutor",
    "BashTool",
    "TextEditorTool",
    "JSONEditTool",
    "SequentialThinkingTool",
    "TaskDoneTool",
    "CKGTool",
]

if SagaPlannerTool is not None:
    __all__.append("SagaPlannerTool")

tools_registry: dict[str, type[Tool]] = {
    "bash": BashTool,
    "str_replace_based_edit_tool": TextEditorTool,
    "json_edit_tool": JSONEditTool,
    "sequentialthinking": SequentialThinkingTool,
    "task_done": TaskDoneTool,
    "ckg": CKGTool,
}

if SagaPlannerTool is not None:
    tools_registry["saga_planner"] = SagaPlannerTool
