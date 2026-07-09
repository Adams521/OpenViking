"""Codegraph provider adapter boundary.

All Codegraph-native command execution, output parsing, compatibility checks,
and error normalization live in this module.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from openviking.codeint.models import CodeIndexLastError, CodeIndexStatus
from openviking.codeint.providers.base import (
    ProviderBuildRequest,
    ProviderBuildResult,
    ProviderCodeEdge,
    ProviderCodeLocation,
    ProviderCodeNode,
    ProviderProbe,
    ProviderQueryOperation,
    ProviderQueryRequest,
    ProviderQueryResult,
)

REQUIRED_CAPABILITIES = frozenset(
    {"status", "symbols", "definition", "callers", "callees", "impact"}
)
SUPPORTED_SCHEMA_VERSIONS = frozenset({"24"})
COMMAND_CAPABILITIES = {
    "status": frozenset({"status"}),
    "query": frozenset({"symbols", "definition"}),
    "callers": frozenset({"callers"}),
    "callees": frozenset({"callees"}),
    "impact": frozenset({"impact"}),
}
MIN_SUPPORTED_VERSION = (1, 2, 0)
MAX_SUPPORTED_VERSION_EXCLUSIVE = (2, 0, 0)
VERSION_PATTERN = re.compile(r"(?P<version>\d+\.\d+\.\d+)")
PATH_KEYS = {
    "projectpath",
    "workspacepath",
    "rootpath",
    "indexpath",
    "dbpath",
    "databasepath",
    "codegraphpath",
}
WORKSPACE_PATH_KEYS = {"projectpath", "workspacepath", "rootpath"}
INDEX_PATH_KEYS = {"indexpath", "dbpath", "databasepath", "codegraphpath"}


@dataclass(frozen=True)
class CodegraphCommandResult:
    """Internal command result used by tests and the Codegraph adapter."""

    returncode: int
    stdout: str = ""
    stderr: str = ""


CodegraphRunner = Callable[[tuple[str, ...]], CodegraphCommandResult]


@dataclass(frozen=True)
class _WorkspaceGuard:
    root: Path
    workspace: Path
    workspace_parent: Path
    staging: bool


class _SubprocessCodegraphRunner:
    def __call__(self, args: tuple[str, ...]) -> CodegraphCommandResult:
        completed = subprocess.run(
            args,
            capture_output=True,
            check=False,
            text=True,
        )
        return CodegraphCommandResult(
            returncode=completed.returncode,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
        )


class CodegraphProvider:
    """Codegraph probe/build/query adapter."""

    def __init__(
        self,
        *,
        binary: str | None = "codegraph",
        runner: CodegraphRunner | None = None,
    ) -> None:
        self._binary = binary
        self._runner = runner or _SubprocessCodegraphRunner()
        self._runner_injected = runner is not None

    def probe(self, workspace_path: Path, *, code_index_root: Path) -> ProviderProbe:
        checked_at = _utc_now()
        guard = _validate_ov_workspace(
            code_index_root,
            workspace_path,
            staging_only=False,
        )
        if isinstance(guard, CodeIndexLastError):
            return _probe(
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=guard,
            )

        binary = self._resolve_binary()
        if binary is None:
            return _probe(
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=_error("provider_binary_missing", checked_at=checked_at),
            )

        version_result = self._run(binary, "--version")
        version = _parse_version(version_result.stdout + "\n" + version_result.stderr)
        if version_result.returncode != 0:
            return _probe(
                provider_version=version,
                status=CodeIndexStatus.FAILED,
                checked_at=checked_at,
                last_error=_error("provider_version_failed", checked_at=checked_at),
            )
        if version is None or not _is_supported_version(version):
            return _probe(
                provider_version=version,
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=_error(
                    "provider_version_unsupported",
                    checked_at=checked_at,
                    detail=version or "unknown",
                ),
            )

        status_result = self._run(binary, "status", str(guard.workspace), "-j")
        text_error = _classify_text_error(status_result)
        if text_error is not None:
            return _probe(
                provider_version=version,
                status=CodeIndexStatus.FAILED,
                checked_at=checked_at,
                last_error=_error(text_error, checked_at=checked_at),
            )
        if status_result.returncode != 0:
            return _probe(
                provider_version=version,
                status=CodeIndexStatus.FAILED,
                checked_at=checked_at,
                last_error=_error("provider_status_failed", checked_at=checked_at),
            )

        payload = _parse_json_object(status_result)
        if isinstance(payload, CodeIndexLastError):
            return _probe(
                provider_version=version,
                status=CodeIndexStatus.FAILED,
                checked_at=checked_at,
                last_error=payload,
            )

        if _payload_is_uninitialized(payload):
            return _probe(
                provider_version=version,
                status=CodeIndexStatus.FAILED,
                checked_at=checked_at,
                last_error=_error("provider_uninitialized", checked_at=checked_at),
            )

        schema_version = _extract_schema_version(payload)
        if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
            return _probe(
                provider_version=version,
                schema_version=schema_version,
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=_error(
                    "provider_schema_unsupported",
                    checked_at=checked_at,
                    detail=schema_version or "unknown",
                ),
            )

        capabilities = _extract_capabilities(payload)
        if capabilities is None:
            capabilities = self._probe_command_capabilities(binary)
        missing = sorted(REQUIRED_CAPABILITIES.difference(capabilities))
        if missing:
            return _probe(
                provider_version=version,
                schema_version=schema_version,
                capabilities=sorted(capabilities),
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=_error(
                    "provider_capability_missing",
                    checked_at=checked_at,
                    detail=", ".join(missing),
                ),
            )

        path_error = _validate_provider_paths(payload, guard, checked_at=checked_at)
        if path_error is not None:
            return _probe(
                provider_version=version,
                schema_version=schema_version,
                capabilities=sorted(capabilities),
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=path_error,
            )

        return _probe(
            provider_version=version,
            schema_version=schema_version,
            capabilities=sorted(capabilities),
            status=CodeIndexStatus.READY,
            checked_at=checked_at,
        )

    def build(self, request: ProviderBuildRequest) -> ProviderBuildResult:
        checked_at = _utc_now()
        guard = _validate_ov_workspace(
            request.code_index_root,
            request.staging_workspace,
            staging_only=True,
        )
        if isinstance(guard, CodeIndexLastError):
            return _build(
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=guard,
            )

        binary = self._resolve_binary()
        if binary is None:
            return _build(
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=_error("provider_binary_missing", checked_at=checked_at),
            )

        version_result = self._run(binary, "--version")
        version = _parse_version(version_result.stdout + "\n" + version_result.stderr)
        if version_result.returncode != 0:
            return _build(
                provider_version=version,
                status=CodeIndexStatus.FAILED,
                checked_at=checked_at,
                last_error=_error("provider_version_failed", checked_at=checked_at),
            )
        if version is None or not _is_supported_version(version):
            return _build(
                provider_version=version,
                status=CodeIndexStatus.INCOMPATIBLE,
                checked_at=checked_at,
                last_error=_error(
                    "provider_version_unsupported",
                    checked_at=checked_at,
                    detail=version or "unknown",
                ),
            )

        build_command = "index" if request.rebuild_existing else "init"
        build_result = self._run(binary, build_command, str(guard.workspace))
        if build_result.returncode != 0 or _classify_text_error(build_result):
            return _build(
                provider_version=version,
                status=CodeIndexStatus.FAILED,
                checked_at=checked_at,
                last_error=_error("provider_build_failed", checked_at=checked_at),
            )

        probe = self.probe(guard.workspace, code_index_root=guard.root)
        if probe.status is not CodeIndexStatus.READY:
            return _build(
                provider_version=probe.provider_version or version,
                schema_version=probe.schema_version,
                capabilities=probe.capabilities,
                status=probe.status,
                checked_at=probe.checked_at or checked_at,
                last_error=probe.last_error,
            )

        now = _utc_now()
        return _build(
            provider_version=probe.provider_version,
            schema_version=probe.schema_version,
            capabilities=probe.capabilities,
            status=CodeIndexStatus.READY,
            promotable=True,
            built_at=now,
            checked_at=probe.checked_at or now,
        )

    def symbols(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Run a Codegraph JSON symbol query."""
        extra_args: list[str] = []
        if request.kind:
            extra_args.extend(["-k", request.kind])
        if request.limit is not None:
            extra_args.extend(["-l", str(request.limit)])
        return self._query(
            request,
            operation=ProviderQueryOperation.SYMBOLS,
            command="query",
            input_value=request.query,
            extra_args=tuple(extra_args),
            parser=lambda payload, guard, checked_at: _parse_query_payload(
                payload,
                guard,
                operation=ProviderQueryOperation.SYMBOLS,
                checked_at=checked_at,
                include_snippets=request.include_snippets,
            ),
        )

    def definition(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Run a Codegraph JSON query and keep definition candidates."""
        extra_args: list[str] = []
        if request.kind:
            extra_args.extend(["-k", request.kind])
        if request.limit is not None:
            extra_args.extend(["-l", str(request.limit)])
        return self._query(
            request,
            operation=ProviderQueryOperation.DEFINITION,
            command="query",
            input_value=request.symbol,
            extra_args=tuple(extra_args),
            parser=lambda payload, guard, checked_at: _parse_query_payload(
                payload,
                guard,
                operation=ProviderQueryOperation.DEFINITION,
                checked_at=checked_at,
                include_snippets=request.include_snippets,
                exact_symbol=request.symbol,
            ),
        )

    def callers(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Run a Codegraph JSON callers query."""
        extra_args: list[str] = []
        if request.limit is not None:
            extra_args.extend(["-l", str(request.limit)])
        return self._query(
            request,
            operation=ProviderQueryOperation.CALLERS,
            command="callers",
            input_value=request.symbol,
            extra_args=tuple(extra_args),
            parser=lambda payload, guard, checked_at: _parse_graph_payload(
                payload,
                guard,
                operation=ProviderQueryOperation.CALLERS,
                collection_key="callers",
                relationship="calls",
                checked_at=checked_at,
                requested_symbol=request.symbol,
                include_snippets=request.include_snippets,
            ),
        )

    def callees(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Run a Codegraph JSON callees query."""
        extra_args: list[str] = []
        if request.limit is not None:
            extra_args.extend(["-l", str(request.limit)])
        return self._query(
            request,
            operation=ProviderQueryOperation.CALLEES,
            command="callees",
            input_value=request.symbol,
            extra_args=tuple(extra_args),
            parser=lambda payload, guard, checked_at: _parse_graph_payload(
                payload,
                guard,
                operation=ProviderQueryOperation.CALLEES,
                collection_key="callees",
                relationship="calls",
                checked_at=checked_at,
                requested_symbol=request.symbol,
                include_snippets=request.include_snippets,
            ),
        )

    def impact(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Run a Codegraph JSON impact query."""
        extra_args: list[str] = []
        if request.depth is not None:
            extra_args.extend(["-d", str(request.depth)])
        return self._query(
            request,
            operation=ProviderQueryOperation.IMPACT,
            command="impact",
            input_value=request.symbol,
            extra_args=tuple(extra_args),
            parser=lambda payload, guard, checked_at: _parse_impact_payload(
                payload,
                guard,
                checked_at=checked_at,
                include_snippets=request.include_snippets,
            ),
        )

    def _query(
        self,
        request: ProviderQueryRequest,
        *,
        operation: ProviderQueryOperation,
        command: str,
        input_value: str | None,
        extra_args: tuple[str, ...],
        parser: Callable[[Any, _WorkspaceGuard, datetime], ProviderQueryResult],
    ) -> ProviderQueryResult:
        checked_at = _utc_now()
        guard = _validate_ov_workspace(
            request.code_index_root,
            request.workspace_path,
            staging_only=False,
        )
        if isinstance(guard, CodeIndexLastError):
            return _query_error(operation, CodeIndexStatus.INCOMPATIBLE, checked_at, guard)
        if guard.staging:
            return _query_error(
                operation,
                CodeIndexStatus.INCOMPATIBLE,
                checked_at,
                _error("provider_workspace_outside_ov", checked_at=checked_at),
            )
        if not input_value:
            return _query_error(
                operation,
                CodeIndexStatus.FAILED,
                checked_at,
                _error("provider_query_input_missing", checked_at=checked_at),
            )

        binary = self._resolve_binary()
        if binary is None:
            return _query_error(
                operation,
                CodeIndexStatus.INCOMPATIBLE,
                checked_at,
                _error("provider_binary_missing", checked_at=checked_at),
            )

        command_result = self._run(
            binary,
            command,
            input_value,
            "-p",
            str(guard.workspace),
            "-j",
            *extra_args,
        )
        if command_result.returncode == 0:
            payload = _parse_json_value(command_result)
            if isinstance(payload, CodeIndexLastError):
                text_error = _classify_text_error(command_result)
                if text_error is not None:
                    return _query_error(
                        operation,
                        CodeIndexStatus.FAILED,
                        checked_at,
                        _error(text_error, checked_at=checked_at),
                    )
                return _query_error(operation, CodeIndexStatus.FAILED, checked_at, payload)
            return parser(payload, guard, checked_at)

        text_error = _classify_text_error(command_result)
        if text_error is not None:
            return _query_error(
                operation,
                CodeIndexStatus.FAILED,
                checked_at,
                _error(text_error, checked_at=checked_at),
            )
        return _query_error(
            operation,
            CodeIndexStatus.FAILED,
            checked_at,
            _error("provider_query_failed", checked_at=checked_at),
        )

    def _resolve_binary(self) -> str | None:
        if not self._binary:
            return None

        if self._runner_injected:
            return self._binary

        if os.sep in self._binary or (os.altsep and os.altsep in self._binary):
            candidate = Path(self._binary)
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
            return None

        resolved = shutil.which(self._binary)
        if resolved and os.access(resolved, os.X_OK):
            return resolved
        return None

    def _run(self, binary: str, *args: str) -> CodegraphCommandResult:
        return self._runner((binary, *args))

    def _probe_command_capabilities(self, binary: str) -> set[str]:
        capabilities: set[str] = set()
        for command, command_capabilities in COMMAND_CAPABILITIES.items():
            result = self._run(binary, command, "--help")
            if _command_help_supports_json(command, result):
                capabilities.update(command_capabilities)
        return capabilities


def _validate_ov_workspace(
    code_index_root: Path,
    workspace_path: Path,
    *,
    staging_only: bool,
) -> _WorkspaceGuard | CodeIndexLastError:
    checked_at = _utc_now()
    root = code_index_root.expanduser().resolve(strict=False)
    workspace = workspace_path.expanduser().resolve(strict=False)

    if not _is_relative_to(workspace, root):
        return _error("provider_workspace_outside_ov", checked_at=checked_at)

    rel = workspace.relative_to(root)
    parts = rel.parts
    is_active = len(parts) == 4 and parts[2] == "active" and parts[3] == "workspace"
    is_staging = (
        len(parts) == 5
        and parts[2] == "builds"
        and bool(parts[3])
        and parts[4] == "workspace"
    )
    common_shape = len(parts) >= 2 and all(parts[:2])
    if not common_shape or (staging_only and not is_staging) or not (is_active or is_staging):
        return _error("provider_workspace_outside_ov", checked_at=checked_at)

    return _WorkspaceGuard(
        root=root,
        workspace=workspace,
        workspace_parent=workspace.parent,
        staging=is_staging,
    )


def _parse_json_value(result: CodegraphCommandResult) -> dict[str, Any] | list[Any] | CodeIndexLastError:
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return _error("provider_json_parse_failed", checked_at=_utc_now())

    if not isinstance(payload, (dict, list)):
        return _error("provider_json_shape_invalid", checked_at=_utc_now())
    return payload


def _parse_json_object(result: CodegraphCommandResult) -> dict[str, Any] | CodeIndexLastError:
    payload = _parse_json_value(result)
    if isinstance(payload, CodeIndexLastError):
        return payload
    if not isinstance(payload, dict):
        return _error("provider_json_shape_invalid", checked_at=_utc_now())
    return payload


def _parse_query_payload(
    payload: Any,
    guard: _WorkspaceGuard,
    *,
    operation: ProviderQueryOperation,
    checked_at: datetime,
    include_snippets: bool,
    exact_symbol: str | None = None,
) -> ProviderQueryResult:
    entries = _extract_result_entries(payload)
    if entries is None:
        return _query_parse_error(operation, checked_at)

    nodes: list[ProviderCodeNode] = []
    filtered_count = 0
    for entry in entries:
        parsed = _parse_node_entry(
            entry,
            guard,
            checked_at=checked_at,
            include_snippets=include_snippets,
        )
        if isinstance(parsed, CodeIndexLastError):
            return _query_error_for_last_error(operation, checked_at, parsed)
        if exact_symbol and not _node_matches_symbol(parsed, exact_symbol):
            filtered_count += 1
            continue
        nodes.append(parsed)

    return ProviderQueryResult(
        operation=operation,
        status=CodeIndexStatus.READY,
        nodes=nodes,
        filtered_count=filtered_count or None,
        checked_at=checked_at,
    )


def _parse_graph_payload(
    payload: Any,
    guard: _WorkspaceGuard,
    *,
    operation: ProviderQueryOperation,
    collection_key: str,
    relationship: str,
    checked_at: datetime,
    requested_symbol: str | None,
    include_snippets: bool,
) -> ProviderQueryResult:
    if not isinstance(payload, dict):
        return _query_parse_error(operation, checked_at)
    entries = payload.get(collection_key)
    if not isinstance(entries, list):
        return _query_parse_error(operation, checked_at)

    symbol_node = _parse_optional_symbol_node(
        payload.get("symbol"),
        guard,
        checked_at=checked_at,
        include_snippets=include_snippets,
    )
    if isinstance(symbol_node, CodeIndexLastError):
        return _query_error_for_last_error(operation, checked_at, symbol_node)
    requested_name = (
        symbol_node.qualified_name
        if symbol_node is not None and symbol_node.qualified_name
        else requested_symbol
    )
    if not requested_name:
        return _query_parse_error(operation, checked_at)

    nodes: list[ProviderCodeNode] = []
    edges: list[ProviderCodeEdge] = []
    for entry in entries:
        node = _parse_node_entry(
            entry,
            guard,
            checked_at=checked_at,
            include_snippets=include_snippets,
        )
        if isinstance(node, CodeIndexLastError):
            return _query_error_for_last_error(operation, checked_at, node)
        endpoint_name = node.qualified_name or node.name
        nodes.append(node)
        if operation is ProviderQueryOperation.CALLERS:
            source_name = endpoint_name
            target_name = requested_name
        else:
            source_name = requested_name
            target_name = endpoint_name
        edges.append(
            ProviderCodeEdge(
                source_qualified_name=source_name,
                target_qualified_name=target_name,
                relationship=relationship,
            )
        )

    return ProviderQueryResult(
        operation=operation,
        status=CodeIndexStatus.READY,
        nodes=nodes,
        edges=edges,
        checked_at=checked_at,
    )


def _parse_impact_payload(
    payload: Any,
    guard: _WorkspaceGuard,
    *,
    checked_at: datetime,
    include_snippets: bool,
) -> ProviderQueryResult:
    operation = ProviderQueryOperation.IMPACT
    if not isinstance(payload, dict):
        return _query_parse_error(operation, checked_at)
    entries = payload.get("affected")
    if entries is None:
        entries = payload.get("nodes")
    if not isinstance(entries, list):
        return _query_parse_error(operation, checked_at)

    nodes: list[ProviderCodeNode] = []
    for entry in entries:
        node = _parse_node_entry(
            entry,
            guard,
            checked_at=checked_at,
            include_snippets=include_snippets,
        )
        if isinstance(node, CodeIndexLastError):
            return _query_error_for_last_error(operation, checked_at, node)
        nodes.append(node)

    provider_metadata: dict[str, str | int | float | bool] = {}
    depth = _extract_int(payload, ("depth",))
    if depth is not None:
        provider_metadata["depth"] = depth
    return ProviderQueryResult(
        operation=operation,
        status=CodeIndexStatus.READY,
        nodes=nodes,
        node_count=_extract_int(payload, ("nodeCount", "node_count")),
        edge_count=_extract_int(payload, ("edgeCount", "edge_count")),
        provider_metadata=provider_metadata,
        checked_at=checked_at,
    )


def _extract_result_entries(payload: Any) -> list[Any] | None:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return None
    if isinstance(payload.get("node"), dict):
        return [payload]
    for key in ("results", "symbols", "matches", "definitions", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return None


def _parse_optional_symbol_node(
    value: Any,
    guard: _WorkspaceGuard,
    *,
    checked_at: datetime,
    include_snippets: bool,
) -> ProviderCodeNode | CodeIndexLastError | None:
    if value is None:
        return None
    return _parse_node_entry(
        value,
        guard,
        checked_at=checked_at,
        include_snippets=include_snippets,
    )


def _parse_node_entry(
    entry: Any,
    guard: _WorkspaceGuard,
    *,
    checked_at: datetime,
    include_snippets: bool,
) -> ProviderCodeNode | CodeIndexLastError:
    if not isinstance(entry, dict):
        return _error("provider_json_shape_invalid", checked_at=checked_at)
    node_payload = entry.get("node")
    if node_payload is None:
        node_payload = entry
    if not isinstance(node_payload, dict):
        return _error("provider_json_shape_invalid", checked_at=checked_at)

    qualified_name = _extract_str(
        node_payload,
        ("qualifiedName", "qualified_name", "qualified", "qname"),
    )
    name = _extract_str(node_payload, ("name", "symbol"))
    if name is None and qualified_name:
        name = qualified_name.rsplit(".", 1)[-1]
    if name is None:
        return _error("provider_json_shape_invalid", checked_at=checked_at)

    location = _parse_location(node_payload, guard, checked_at=checked_at)
    if isinstance(location, CodeIndexLastError):
        return location
    if location is None or location.internal_path is None:
        return _error("provider_json_shape_invalid", checked_at=checked_at)

    snippet = (
        _extract_str(node_payload, ("snippet", "source", "text"))
        if include_snippets
        else None
    )
    return ProviderCodeNode(
        name=name,
        qualified_name=qualified_name,
        kind=_extract_str(node_payload, ("kind", "type")),
        language=_extract_str(node_payload, ("language", "lang")),
        location=location,
        snippet=snippet,
        score=_extract_float(entry, ("score", "rank")),
    )


def _parse_location(
    payload: dict[str, Any],
    guard: _WorkspaceGuard,
    *,
    checked_at: datetime,
) -> ProviderCodeLocation | CodeIndexLastError | None:
    raw_path = _extract_str(
        payload,
        ("filePath", "file_path", "path", "relativePath", "relative_path"),
    )
    if raw_path is None:
        return None
    internal_path = _normalize_provider_path(raw_path, guard, checked_at=checked_at)
    if isinstance(internal_path, CodeIndexLastError):
        return internal_path

    line_start = _extract_int(
        payload,
        ("lineStart", "startLine", "line_start", "start_line", "line"),
    )
    line_end = _extract_int(
        payload,
        ("lineEnd", "endLine", "line_end", "end_line"),
    )
    column_start = _extract_int(
        payload,
        ("columnStart", "startColumn", "column_start", "start_column", "column"),
    )
    column_end = _extract_int(
        payload,
        ("columnEnd", "endColumn", "column_end", "end_column"),
    )
    line_values = (line_start, line_end)
    column_values = (column_start, column_end)
    if any(value is not None and value < 1 for value in line_values) or any(
        value is not None and value < 0 for value in column_values
    ):
        return _error("provider_json_shape_invalid", checked_at=checked_at)
    if column_start == 0:
        column_start = 1
    if column_end == 0:
        column_end = 1
    return ProviderCodeLocation(
        internal_path=internal_path,
        line_start=line_start,
        line_end=line_end if line_end is not None else line_start,
        column_start=column_start,
        column_end=column_end if column_end is not None else column_start,
    )


def _normalize_provider_path(
    value: str,
    guard: _WorkspaceGuard,
    *,
    checked_at: datetime,
) -> str | CodeIndexLastError:
    normalized_value = value.replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", normalized_value):
        return _error("provider_workspace_outside_ov", checked_at=checked_at)

    path = Path(normalized_value)
    if path.is_absolute():
        resolved = path.expanduser().resolve(strict=False)
        if not _is_relative_to(resolved, guard.workspace):
            return _error("provider_workspace_outside_ov", checked_at=checked_at)
        return resolved.relative_to(guard.workspace).as_posix()

    parts = path.parts
    if ".." in parts or ".codegraph" in parts:
        return _error("provider_workspace_outside_ov", checked_at=checked_at)
    return Path(*[part for part in parts if part not in {"", "."}]).as_posix()


def _extract_str(payload: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _extract_int(payload: dict[str, Any], keys: tuple[str, ...]) -> int | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError:
                continue
    return None


def _extract_float(payload: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                continue
    return None


def _node_matches_symbol(node: ProviderCodeNode, symbol: str) -> bool:
    return node.name == symbol or node.qualified_name == symbol


def _query_parse_error(
    operation: ProviderQueryOperation,
    checked_at: datetime,
) -> ProviderQueryResult:
    return _query_error(
        operation,
        CodeIndexStatus.FAILED,
        checked_at,
        _error("provider_json_shape_invalid", checked_at=checked_at),
    )


def _query_error_for_last_error(
    operation: ProviderQueryOperation,
    checked_at: datetime,
    last_error: CodeIndexLastError,
) -> ProviderQueryResult:
    status = (
        CodeIndexStatus.INCOMPATIBLE
        if last_error.code == "provider_workspace_outside_ov"
        else CodeIndexStatus.FAILED
    )
    return _query_error(operation, status, checked_at, last_error)


def _query_error(
    operation: ProviderQueryOperation,
    status: CodeIndexStatus,
    checked_at: datetime,
    last_error: CodeIndexLastError,
) -> ProviderQueryResult:
    return ProviderQueryResult(
        operation=operation,
        status=status,
        checked_at=checked_at,
        last_error=last_error,
    )


def _parse_version(text: str) -> str | None:
    match = VERSION_PATTERN.search(text)
    return match.group("version") if match else None


def _is_supported_version(version: str) -> bool:
    try:
        parsed = tuple(int(part) for part in version.split("."))
    except ValueError:
        return False
    return MIN_SUPPORTED_VERSION <= parsed < MAX_SUPPORTED_VERSION_EXCLUSIVE


def _extract_schema_version(payload: dict[str, Any]) -> str | None:
    built_extraction = _find_first_key(
        payload,
        {
            "builtwithextractionversion",
            "built_with_extraction_version",
        },
    )
    current_extraction = _find_first_key(
        payload,
        {
            "currentextractionversion",
            "current_extraction_version",
        },
    )
    if isinstance(built_extraction, (str, int, float)) and isinstance(
        current_extraction, (str, int, float)
    ):
        built = str(built_extraction)
        current = str(current_extraction)
        return current if built == current else f"{built}->{current}"
    if isinstance(current_extraction, (str, int, float)):
        return str(current_extraction)
    if isinstance(built_extraction, (str, int, float)):
        return str(built_extraction)

    value = _find_first_key(
        payload,
        {
            "schemaversion",
            "schema_version",
            "extractionschemaversion",
            "extraction_schema_version",
            "extractionversion",
            "extraction_version",
        },
    )
    if isinstance(value, (str, int, float)):
        return str(value)
    return None


def _extract_capabilities(payload: dict[str, Any]) -> set[str] | None:
    value = _find_first_key(payload, {"capabilities", "commands", "operations"})
    if value is None:
        return None
    if isinstance(value, dict):
        return {str(key) for key, enabled in value.items() if enabled}
    if isinstance(value, list):
        return {str(item) for item in value}
    return set()


def _find_first_key(value: Any, normalized_keys: set[str]) -> Any:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).replace("-", "_").lower()
            if normalized in normalized_keys:
                return item
        for item in value.values():
            found = _find_first_key(item, normalized_keys)
            if found is not None:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _find_first_key(item, normalized_keys)
            if found is not None:
                return found
    return None


def _payload_is_uninitialized(payload: dict[str, Any]) -> bool:
    initialized = _find_first_key(payload, {"initialized", "isinitialized"})
    if initialized is False:
        return True

    status = _find_first_key(payload, {"status", "state"})
    if isinstance(status, str):
        normalized = status.lower().replace("-", "_")
        return normalized in {"uninitialized", "not_initialized", "missing_index"}
    return False


def _validate_provider_paths(
    payload: dict[str, Any],
    guard: _WorkspaceGuard,
    *,
    checked_at: datetime,
) -> CodeIndexLastError | None:
    workspace_values = list(_find_path_values(payload, WORKSPACE_PATH_KEYS))
    index_values = list(_find_path_values(payload, INDEX_PATH_KEYS))
    if not workspace_values or not index_values:
        return _error("provider_workspace_path_missing", checked_at=checked_at)

    for value in workspace_values:
        if not isinstance(value, str) or not Path(value).is_absolute():
            return _error("provider_workspace_path_missing", checked_at=checked_at)
        path = Path(value).expanduser().resolve(strict=False)
        if path != guard.workspace:
            return _error("provider_workspace_outside_ov", checked_at=checked_at)
        if not _is_relative_to(path, guard.root):
            return _error("provider_workspace_outside_ov", checked_at=checked_at)

    expected_index_root = guard.workspace / ".codegraph"
    for value in index_values:
        if not isinstance(value, str) or not Path(value).is_absolute():
            return _error("provider_workspace_path_missing", checked_at=checked_at)
        path = Path(value).expanduser().resolve(strict=False)
        if not (path == expected_index_root or _is_relative_to(path, expected_index_root)):
            return _error("provider_workspace_outside_ov", checked_at=checked_at)
        if not _is_relative_to(path, guard.root):
            return _error("provider_workspace_outside_ov", checked_at=checked_at)
    return None


def _find_path_values(payload: Any, normalized_keys: set[str]) -> Iterable[Any]:
    if isinstance(payload, dict):
        for key, value in payload.items():
            normalized = str(key).replace("-", "_").lower()
            if normalized in normalized_keys:
                yield value
            yield from _find_path_values(value, normalized_keys)
    elif isinstance(payload, list):
        for item in payload:
            yield from _find_path_values(item, normalized_keys)


def _classify_text_error(result: CodegraphCommandResult) -> str | None:
    text = (result.stdout + "\n" + result.stderr).lower()
    if "not initialized" in text or "uninitialized" in text:
        return "provider_uninitialized"
    if "not found" in text:
        return "provider_not_found"
    return None


def _command_help_supports_json(command: str, result: CodegraphCommandResult) -> bool:
    if result.returncode != 0 or _classify_text_error(result) is not None:
        return False

    text = result.stdout + "\n" + result.stderr
    if re.search(rf"(?m)^Usage:\s+codegraph\s+{re.escape(command)}\b", text) is None:
        return False
    return "-j" in text or "--json" in text


def _probe(
    *,
    status: CodeIndexStatus,
    checked_at: datetime,
    provider_version: str | None = None,
    schema_version: str | None = None,
    capabilities: list[str] | None = None,
    last_error: CodeIndexLastError | None = None,
) -> ProviderProbe:
    return ProviderProbe(
        provider_version=provider_version,
        schema_version=schema_version,
        capabilities=capabilities or [],
        status=status,
        checked_at=checked_at,
        last_error=last_error,
    )


def _build(
    *,
    status: CodeIndexStatus,
    checked_at: datetime,
    provider_version: str | None = None,
    schema_version: str | None = None,
    capabilities: list[str] | None = None,
    promotable: bool = False,
    built_at: datetime | None = None,
    last_error: CodeIndexLastError | None = None,
) -> ProviderBuildResult:
    return ProviderBuildResult(
        provider_version=provider_version,
        schema_version=schema_version,
        capabilities=capabilities or [],
        status=status,
        promotable=promotable,
        built_at=built_at,
        checked_at=checked_at,
        last_error=last_error,
    )


def _error(
    code: str,
    *,
    checked_at: datetime,
    detail: str | None = None,
) -> CodeIndexLastError:
    summaries = {
        "provider_binary_missing": "Codegraph binary is unavailable or not executable; OV search/read remain available.",
        "provider_version_failed": "Codegraph version check failed; OV search/read remain available.",
        "provider_version_unsupported": "Codegraph version {detail} is not supported; OV search/read remain available.",
        "provider_schema_unsupported": "Codegraph schema {detail} is not supported; OV search/read remain available.",
        "provider_capability_missing": "Codegraph is missing required capabilities: {detail}; OV search/read remain available.",
        "provider_workspace_path_missing": "Codegraph status did not include absolute OV-managed workspace and index path evidence; OV search/read remain available.",
        "provider_workspace_outside_ov": "Codegraph workspace or index path is outside the OV-managed workspace; OV search/read remain available.",
        "provider_status_failed": "Codegraph status command failed; OV search/read remain available.",
        "provider_json_parse_failed": "Codegraph returned non-JSON output where JSON was required; OV search/read remain available.",
        "provider_json_shape_invalid": "Codegraph returned an unsupported JSON shape; OV search/read remain available.",
        "provider_uninitialized": "Codegraph index is not initialized for the OV-managed workspace; OV search/read remain available.",
        "provider_not_found": "Codegraph sanity check did not find requested provider data; OV search/read remain available.",
        "provider_query_failed": "Codegraph query command failed; OV search/read remain available.",
        "provider_query_input_missing": "Codegraph query input is missing; OV search/read remain available.",
        "provider_build_failed": "Codegraph build command failed; OV search/read remain available.",
    }
    template = summaries[code]
    summary = template.format(detail=_safe_detail(detail))
    return CodeIndexLastError(code=code, summary=summary, occurred_at=checked_at)


def _safe_detail(detail: str | None) -> str:
    if detail is None:
        return "unknown"
    allowed = re.sub(r"[^A-Za-z0-9._, -]", "", detail)
    return allowed[:160] or "unknown"


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)
