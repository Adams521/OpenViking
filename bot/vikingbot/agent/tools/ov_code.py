"""OpenViking readonly Code Intelligence tools for Vikingbot."""

from __future__ import annotations

import re
from typing import Any

from loguru import logger

from openviking.codeint import (
    CodeEvidenceBudgetPolicy,
    CodeIndexStatus,
    CodeOperation,
    CodeOperationEdge,
    CodeOperationNode,
    CodeOperationResult,
    ExternalCodeIndexStatus,
    validate_strict_resource_uri,
)
from vikingbot.agent.tools.base import ToolContext
from vikingbot.agent.tools.ov_file import OVFileTool

VIKING_CODE_TOOL_NAMES = (
    "openviking_code_status",
    "openviking_code_symbols",
    "openviking_code_definition",
    "openviking_code_callers",
    "openviking_code_callees",
    "openviking_code_impact",
)

_BUDGETS = CodeEvidenceBudgetPolicy()
_MAX_DEPTH = 10
_MAX_SYMBOL_LIMIT = 100
_MAX_DEFINITION_LIMIT = 50
_RESULT_CHAR_LIMIT = _BUDGETS.max_result_chars
_INVALID_RESOURCE_URI_MESSAGE = "Error: Invalid code intelligence resource URI."
_UNAVAILABLE_WARNING = (
    "Code graph intelligence is unavailable for this resource; "
    "use OpenViking search/read/grep fallback evidence."
)
_WINDOWS_PATH_RE = re.compile(r"(^|[\s=\"'])[A-Za-z]:[\\/][^\s]+", re.IGNORECASE)
_LOCAL_OR_WORKSPACE_PATH_RE = re.compile(
    r"(^|[\s=:\"'])/(home|tmp|var|private|Users|root|mnt|opt|workspace|workspaces)\b",
    re.IGNORECASE,
)
_UNSAFE_OUTPUT_MARKERS = (
    ".codegraph",
    "active/workspace",
    "builds/",
    "metadata.json",
    "build.lock",
    "workspace_path",
    "index_path",
    "internal_path",
    "Traceback",
    "traceback",
    "stderr",
    "stdout",
    "stack trace",
    "stacktrace",
    "viking://user/",
    "viking://temp/",
    "/tmp/openviking-upload",
    "/var/lib/openviking",
)


def _safe_code_resource_uri(resource_uri: object) -> tuple[str | None, str | None]:
    try:
        return validate_strict_resource_uri(resource_uri), None  # type: ignore[arg-type]
    except ValueError:
        return None, _INVALID_RESOURCE_URI_MESSAGE


def _require_non_empty_text(value: object, field_name: str) -> tuple[str | None, str | None]:
    if not isinstance(value, str) or not value.strip():
        return None, f"Error: code intelligence {field_name} must be a non-empty string."
    return value.strip(), None


def _validate_optional_kind(kind: object | None) -> tuple[str | None, str | None]:
    if kind is None:
        return None, None
    if not isinstance(kind, str):
        return None, "Error: code intelligence kind must be a string when provided."
    return kind, None


def _validate_optional_int(
    value: object | None,
    *,
    field_name: str,
    max_value: int,
) -> tuple[int | None, str | None]:
    if value is None:
        return None, None
    if not isinstance(value, int) or isinstance(value, bool) or value < 1 or value > max_value:
        return None, (
            f"Error: code intelligence {field_name} must be an integer between "
            f"1 and {max_value}."
        )
    return value, None


def _validate_include_snippets(value: object) -> tuple[bool | None, str | None]:
    if not isinstance(value, bool):
        return None, "Error: code intelligence include_snippets must be a boolean."
    return value, None


def _enum_value(value: object) -> str:
    return str(getattr(value, "value", value))


def _is_safe_output_text(value: object) -> bool:
    if value is None:
        return True
    text = str(value)
    if _WINDOWS_PATH_RE.search(text) or _LOCAL_OR_WORKSPACE_PATH_RE.search(text):
        return False
    text_lower = text.lower()
    return not any(marker.lower() in text_lower for marker in _UNSAFE_OUTPUT_MARKERS)


def _append_safe_value(lines: list[str], label: str, value: object | None) -> None:
    if value is not None and _is_safe_output_text(value):
        lines.append(f"{label}: {value}")


def _format_safe_warning_lines(warnings: list[str]) -> list[str]:
    safe = [warning for warning in warnings if _is_safe_output_text(warning)]
    if not safe:
        return []
    return [f"warnings: {len(safe)}"] + [f"- {warning}" for warning in safe]


def _format_code_status_result(status: ExternalCodeIndexStatus, *, resource_uri: str) -> str:
    lines = [
        "operation: status",
        f"resource_uri: {resource_uri}",
        f"provider: {_enum_value(status.provider)}",
        f"index_status: {_enum_value(status.status)}",
    ]
    _append_safe_value(lines, "checked_at", status.checked_at)
    if status.fallback is not None:
        _append_safe_value(lines, "fallback.mode", status.fallback.mode)
        _append_safe_value(lines, "fallback.reason", status.fallback.reason)
        _append_safe_value(lines, "fallback.operation", status.fallback.operation)
    if status.filtered_count is not None:
        lines.append(f"filtered_count: {status.filtered_count}")
    if status.last_error is not None:
        _append_safe_value(lines, "last_error.code", status.last_error.code)
        _append_safe_value(lines, "last_error.summary", status.last_error.summary)
    lines.extend(_format_safe_warning_lines(status.warnings))
    return _enforce_text_budget(lines)


def _format_node_row(index: int, node: CodeOperationNode) -> str | None:
    pieces = [f"{index}."]
    for key in ("name", "qualified_name", "kind", "language"):
        value = getattr(node, key)
        if value is not None:
            if not _is_safe_output_text(value):
                return None
            pieces.append(f"{key}={value}")
    if node.location is not None:
        for key in ("uri", "relative_path"):
            value = getattr(node.location, key)
            if not _is_safe_output_text(value):
                return None
            pieces.append(f"{key}={value}")
        pieces.append(f"lines={node.location.line_start}-{node.location.line_end}")
    if node.score is not None:
        pieces.append(f"score={node.score:.3g}")
    return " ".join(pieces)


def _format_snippet(snippet: str | None) -> list[str]:
    if not snippet or not _is_safe_output_text(snippet):
        return []
    lines = snippet.splitlines()
    if len(lines) > 20:
        lines = lines[:20] + ["..."]
    rendered = "\n".join(lines)
    if len(rendered) > 1000:
        rendered = rendered[:1000] + "..."
    return ["  snippet:"] + [f"    {line}" for line in rendered.splitlines()]


def _format_edge_row(index: int, edge: CodeOperationEdge) -> str | None:
    values = (
        edge.source_qualified_name,
        edge.relationship,
        edge.target_qualified_name,
    )
    if not all(_is_safe_output_text(value) for value in values):
        return None
    return (
        f"{index}. {edge.source_qualified_name} "
        f"-[{edge.relationship}]-> {edge.target_qualified_name}"
    )


def _format_code_operation_result(result: CodeOperationResult, *, resource_uri: str) -> str:
    lines = [
        f"operation: {_enum_value(result.operation)}",
        f"status: {_enum_value(result.status)}",
        f"resource_uri: {resource_uri}",
        f"provider: {_enum_value(result.provider)}",
        f"index_status: {_enum_value(result.index_status)}",
        f"node_count: {result.node_count}",
        f"edge_count: {result.edge_count}",
    ]
    if result.filtered_count is not None:
        lines.append(f"filtered_count: {result.filtered_count}")
    _append_safe_value(lines, "checked_at", result.checked_at)
    if result.fallback is not None:
        _append_safe_value(lines, "fallback.mode", result.fallback.mode)
        _append_safe_value(lines, "fallback.reason", result.fallback.reason)
        _append_safe_value(lines, "fallback.operation", result.fallback.operation)
    if result.last_error is not None:
        _append_safe_value(lines, "last_error.code", result.last_error.code)
        _append_safe_value(lines, "last_error.summary", result.last_error.summary)
    lines.extend(_format_safe_warning_lines(result.warnings))

    node_lines: list[str] = []
    for index, node in enumerate(result.nodes, start=1):
        row = _format_node_row(index, node)
        if row is None:
            continue
        node_lines.append(row)
        node_lines.extend(_format_snippet(node.snippet))
    if node_lines:
        lines.append("nodes:")
        lines.extend(node_lines)

    edge_lines = [
        row
        for index, edge in enumerate(result.edges, start=1)
        if (row := _format_edge_row(index, edge)) is not None
    ]
    if edge_lines:
        lines.append("edges:")
        lines.extend(edge_lines)
    return _enforce_text_budget(lines)


def _enforce_text_budget(lines: list[str]) -> str:
    text = "\n".join(lines)
    if len(text) <= _RESULT_CHAR_LIMIT:
        return text
    return text[: _RESULT_CHAR_LIMIT - 4] + "\n..."


def _handled_unavailable(operation: str, resource_uri: str) -> str:
    return "\n".join(
        [
            f"operation: {operation}",
            "status: fallback",
            f"resource_uri: {resource_uri}",
            f"index_status: {CodeIndexStatus.MISSING.value}",
            "fallback.mode: openviking_search_read_grep",
            "fallback.reason: code_intelligence_unavailable",
            f"- {_UNAVAILABLE_WARNING}",
        ]
    )


def _extract_result_payload(value: Any) -> Any:
    if isinstance(value, dict) and value.get("status") == "ok" and "result" in value:
        return value["result"]
    return value


class VikingCodeTool(OVFileTool):
    """Base helper for readonly OpenViking code intelligence tools."""

    def _resource_schema(self) -> dict[str, Any]:
        return {
            "type": "string",
            "description": "Strict viking://resources/... repository resource URI.",
            "minLength": 1,
        }

    def _common_properties(self) -> dict[str, Any]:
        return {
            "resource_uri": self._resource_schema(),
            "kind": {
                "type": "string",
                "description": "Optional provider-neutral symbol kind filter.",
            },
            "limit": {
                "type": "integer",
                "description": "Maximum evidence rows to return within stable service bounds.",
                "minimum": 1,
                "maximum": self._max_limit,
            },
            "include_snippets": {
                "type": "boolean",
                "description": "Whether to include bounded code snippets.",
                "default": True,
            },
        }

    @property
    def _max_limit(self) -> int:
        return _MAX_SYMBOL_LIMIT

    async def _code_status(self, tool_context: ToolContext, resource_uri: object) -> str:
        safe_uri, error = _safe_code_resource_uri(resource_uri)
        if error:
            return error
        assert safe_uri is not None
        client = None
        try:
            client = await self._get_client(tool_context)
            raw = await client.code_intelligence_status(safe_uri)
            status = ExternalCodeIndexStatus.model_validate(_extract_result_payload(raw))
            return _format_code_status_result(status, resource_uri=safe_uri)
        except Exception as exc:
            logger.warning("Code intelligence status unavailable: {}", exc)
            return _handled_unavailable("status", safe_uri)
        finally:
            await self._release_client(tool_context, client)

    async def _code_operation(
        self,
        tool_context: ToolContext,
        operation: CodeOperation,
        resource_uri: object,
        *,
        query: object | None = None,
        symbol: object | None = None,
        kind: object | None = None,
        limit: object | None = None,
        depth: object | None = None,
        include_snippets: object = True,
    ) -> str:
        safe_uri, error = _safe_code_resource_uri(resource_uri)
        if error:
            return error
        assert safe_uri is not None
        if operation is CodeOperation.SYMBOLS:
            query_value, error = _require_non_empty_text(query, "query")
            symbol_value = None
        else:
            symbol_value, error = _require_non_empty_text(symbol, "symbol")
            query_value = None
        if error:
            return error
        kind_value, error = _validate_optional_kind(kind)
        if error:
            return error
        limit_value, error = _validate_optional_int(
            limit,
            field_name="limit",
            max_value=self._max_limit,
        )
        if error:
            return error
        depth_value = None
        if operation in {CodeOperation.CALLERS, CodeOperation.CALLEES, CodeOperation.IMPACT}:
            depth_value, error = _validate_optional_int(
                depth,
                field_name="depth",
                max_value=_MAX_DEPTH,
            )
            if error:
                return error
        snippets_value, error = _validate_include_snippets(include_snippets)
        if error:
            return error

        payload = {
            "resource_uri": safe_uri,
            "query": query_value,
            "symbol": symbol_value,
            "kind": kind_value,
            "limit": limit_value,
            "depth": depth_value,
            "include_snippets": snippets_value if snippets_value is not None else True,
        }
        compact_payload = {key: value for key, value in payload.items() if value is not None}
        client = None
        try:
            client = await self._get_client(tool_context)
            raw = await client.code_intelligence_operation(operation.value, compact_payload)
            result = CodeOperationResult.model_validate(_extract_result_payload(raw))
            return _format_code_operation_result(result, resource_uri=safe_uri)
        except Exception as exc:
            logger.warning("Code intelligence operation unavailable: {}", exc)
            return _handled_unavailable(operation.value, safe_uri)
        finally:
            await self._release_client(tool_context, client)


class VikingCodeStatusTool(VikingCodeTool):
    @property
    def name(self) -> str:
        return "openviking_code_status"

    @property
    def description(self) -> str:
        return "Readonly Code Intelligence index status for one strict viking://resources/... repository resource."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {"resource_uri": self._resource_schema()},
            "required": ["resource_uri"],
            "additionalProperties": False,
        }

    async def execute(self, tool_context: ToolContext, resource_uri: object, **kwargs: Any) -> str:
        return await self._code_status(tool_context, resource_uri)


class VikingCodeSymbolsTool(VikingCodeTool):
    @property
    def name(self) -> str:
        return "openviking_code_symbols"

    @property
    def description(self) -> str:
        return "Readonly Code Intelligence symbol search within one strict viking://resources/... repository resource."

    @property
    def parameters(self) -> dict[str, Any]:
        properties = self._common_properties()
        properties["query"] = {
            "type": "string",
            "description": "Non-empty symbol search query.",
            "minLength": 1,
        }
        return {
            "type": "object",
            "properties": properties,
            "required": ["resource_uri", "query"],
            "additionalProperties": False,
        }

    async def execute(
        self,
        tool_context: ToolContext,
        resource_uri: object,
        query: object,
        kind: object | None = None,
        limit: object | None = None,
        include_snippets: object = True,
        **kwargs: Any,
    ) -> str:
        return await self._code_operation(
            tool_context,
            CodeOperation.SYMBOLS,
            resource_uri,
            query=query,
            kind=kind,
            limit=limit,
            include_snippets=include_snippets,
        )


class _VikingSymbolOperationTool(VikingCodeTool):
    operation: CodeOperation

    @property
    def _symbol_properties(self) -> dict[str, Any]:
        properties = self._common_properties()
        properties["symbol"] = {
            "type": "string",
            "description": "Non-empty symbol name or qualified symbol.",
            "minLength": 1,
        }
        return properties

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": self._symbol_properties,
            "required": ["resource_uri", "symbol"],
            "additionalProperties": False,
        }

    async def execute(
        self,
        tool_context: ToolContext,
        resource_uri: object,
        symbol: object,
        kind: object | None = None,
        limit: object | None = None,
        include_snippets: object = True,
        **kwargs: Any,
    ) -> str:
        return await self._code_operation(
            tool_context,
            self.operation,
            resource_uri,
            symbol=symbol,
            kind=kind,
            limit=limit,
            include_snippets=include_snippets,
        )


class VikingCodeDefinitionTool(_VikingSymbolOperationTool):
    operation = CodeOperation.DEFINITION

    @property
    def _max_limit(self) -> int:
        return _MAX_DEFINITION_LIMIT

    @property
    def name(self) -> str:
        return "openviking_code_definition"

    @property
    def description(self) -> str:
        return "Readonly Code Intelligence definition lookup within one strict viking://resources/... repository resource."


class _VikingTraversalOperationTool(_VikingSymbolOperationTool):
    @property
    def _symbol_properties(self) -> dict[str, Any]:
        properties = super()._symbol_properties
        properties["depth"] = {
            "type": "integer",
            "description": "Traversal depth within stable service bounds.",
            "minimum": 1,
            "maximum": _MAX_DEPTH,
        }
        return properties

    async def execute(
        self,
        tool_context: ToolContext,
        resource_uri: object,
        symbol: object,
        kind: object | None = None,
        limit: object | None = None,
        depth: object | None = None,
        include_snippets: object = True,
        **kwargs: Any,
    ) -> str:
        return await self._code_operation(
            tool_context,
            self.operation,
            resource_uri,
            symbol=symbol,
            kind=kind,
            limit=limit,
            depth=depth,
            include_snippets=include_snippets,
        )


class VikingCodeCallersTool(_VikingTraversalOperationTool):
    operation = CodeOperation.CALLERS

    @property
    def _max_limit(self) -> int:
        return _BUDGETS.max_call_chain_nodes

    @property
    def name(self) -> str:
        return "openviking_code_callers"

    @property
    def description(self) -> str:
        return "Readonly Code Intelligence caller graph for one strict viking://resources/... repository resource."


class VikingCodeCalleesTool(_VikingTraversalOperationTool):
    operation = CodeOperation.CALLEES

    @property
    def _max_limit(self) -> int:
        return _BUDGETS.max_call_chain_nodes

    @property
    def name(self) -> str:
        return "openviking_code_callees"

    @property
    def description(self) -> str:
        return "Readonly Code Intelligence callee graph for one strict viking://resources/... repository resource."


class VikingCodeImpactTool(_VikingTraversalOperationTool):
    operation = CodeOperation.IMPACT

    @property
    def _max_limit(self) -> int:
        return _BUDGETS.max_impact_nodes

    @property
    def name(self) -> str:
        return "openviking_code_impact"

    @property
    def description(self) -> str:
        return "Readonly Code Intelligence impact analysis for one strict viking://resources/... repository resource."
