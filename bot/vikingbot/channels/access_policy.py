"""Shared channel access policy helpers."""

from typing import Any

RESOURCE_QA_ACCESS_MODE = "qa_readonly"

RESOURCE_QA_ALLOWED_TOOLS = [
    "openviking_search",
    "openviking_read",
    "openviking_multi_read",
    "openviking_list",
    "openviking_grep",
    "openviking_glob",
    "openviking_code_status",
    "openviking_code_symbols",
    "openviking_code_definition",
    "openviking_code_callers",
    "openviking_code_callees",
    "openviking_code_impact",
]

RESOURCE_QA_DISABLED_TOOLS = [
    "read_file",
    "write_file",
    "edit_file",
    "list_dir",
    "exec",
    "spawn",
    "cron",
    "generate_image",
    "web_search",
    "web_fetch",
    "openviking_add_resource",
    "openviking_memory_commit",
]


def _dedupe_tools(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if isinstance(value, str) and value))


def apply_channel_access_policy(
    metadata: dict[str, Any] | None = None,
    *,
    disabled_tools: list[str] | None = None,
    access_mode: str | None = None,
) -> dict[str, Any]:
    """Merge request/channel metadata with the configured access policy."""
    merged = dict(metadata or {})
    effective_access_mode = access_mode or merged.get("access_mode")

    request_disabled_tools = merged.get("disabled_tools", [])
    if not isinstance(request_disabled_tools, list):
        request_disabled_tools = []

    merged_disabled_tools = [*request_disabled_tools, *(disabled_tools or [])]
    if effective_access_mode == RESOURCE_QA_ACCESS_MODE:
        merged["access_mode"] = RESOURCE_QA_ACCESS_MODE
        merged["allowed_tools"] = RESOURCE_QA_ALLOWED_TOOLS
        merged_disabled_tools.extend(RESOURCE_QA_DISABLED_TOOLS)
    elif access_mode:
        merged["access_mode"] = access_mode

    merged_disabled_tools = _dedupe_tools(merged_disabled_tools)
    if merged_disabled_tools:
        merged["disabled_tools"] = merged_disabled_tools

    return merged
