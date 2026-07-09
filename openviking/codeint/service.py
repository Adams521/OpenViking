"""Internal stable code intelligence operation service."""

from __future__ import annotations

import json
import re
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import TypeAlias
from urllib.parse import unquote

from pydantic import BaseModel, ConfigDict, Field

from openviking.codeint.index_service import CodeIndexService
from openviking.codeint.models import (
    CodeIndexFallback,
    CodeIndexLastError,
    CodeIndexStatus,
    CodeIntelligenceProviderName,
    ExternalCodeIndexStatus,
    sanitize_code_index_last_error,
)
from openviking.codeint.observability import observe_code_query_fallback
from openviking.codeint.path_mapping import (
    CodeEvidenceBudgetPolicy,
    CodeEvidencePathMapper,
    MappedEvidenceLocation,
    truncate_snippet_lines,
    validate_strict_resource_uri,
)
from openviking.codeint.providers import (
    CodeIntelligenceProvider,
    ProviderCodeEdge,
    ProviderCodeNode,
    ProviderQueryRequest,
    ProviderQueryResult,
)
from openviking_cli.utils import get_logger

logger = get_logger(__name__)

CodeOperationLocation: TypeAlias = MappedEvidenceLocation

_MAX_PROVIDER_SCALAR_CHARS = 512
_MAX_PROVIDER_METADATA_VALUE_CHARS = 128
_WINDOWS_DRIVE_MARKER_RE = re.compile(r"(^|[^A-Za-z0-9_])[A-Za-z]:")
_LOCAL_ABSOLUTE_PATH_RE = re.compile(
    r"(^|[^A-Za-z0-9_])/"
    r"(?:home|tmp|var|private|users?|root|mnt|opt|workspace|workspaces)"
    r"(?:/|\b)[^\s\"'`<>)]*"
)
_SAFE_PROVIDER_METADATA_KEYS = frozenset({"depth", "schema"})
_SERVICE_GENERATED_METADATA_KEYS = frozenset(
    {
        "snippet_truncated_count",
        "node_budget_truncated_count",
        "result_char_budget_truncated_count",
    }
)
_UNSAFE_PROVIDER_METADATA_KEY_TOKENS = (
    "raw",
    "path",
    "workspace",
    "index",
    "stdout",
    "stderr",
    "command",
)
_UNSAFE_PROVIDER_TEXT_TOKENS = (
    "viking://",
    ".codegraph",
    "active/workspace",
    "metadata.json",
    "build.lock",
    "traceback",
    "stderr",
    "stdout",
    "workspace_path",
    "index_path",
    "internal_path",
)
_UNSAFE_PROVIDER_SNIPPET_TOKENS = _UNSAFE_PROVIDER_TEXT_TOKENS + (
    "/home/",
    "/tmp/openviking-upload",
    "/var/lib/openviking",
    "/root/",
    "/mnt/",
    "/opt/",
    "/workspace/",
    "/workspaces/",
)
_OPERATION_FALLBACK_WARNING = (
    "Code graph intelligence is unavailable for this resource; "
    "OpenViking search/read fallback is available."
)
_PROVIDER_QUERY_FAILED_REASON = "provider_query_failed"
_FALLBACK_REASON_BY_INDEX_STATUS = {
    CodeIndexStatus.MISSING: "code_index_missing",
    CodeIndexStatus.BUILDING: "code_index_building",
    CodeIndexStatus.STALE: "code_index_stale",
    CodeIndexStatus.FAILED: "code_index_failed",
    CodeIndexStatus.INCOMPATIBLE: "provider_incompatible",
}


class CodeOperation(str, Enum):
    """Provider-neutral stable code operation names."""

    SYMBOLS = "symbols"
    DEFINITION = "definition"
    CALLERS = "callers"
    CALLEES = "callees"
    IMPACT = "impact"


class CodeOperationStatus(str, Enum):
    """Service-level operation outcome."""

    OK = "ok"
    FALLBACK = "fallback"
    NOT_READY = "not_ready"
    ERROR = "error"


class CodeOperationRequest(BaseModel):
    """Request for a stable internal code operation."""

    model_config = ConfigDict(extra="forbid")

    operation: CodeOperation
    resource_uri: str
    account_id: str = "default"
    query: str | None = None
    symbol: str | None = None
    kind: str | None = None
    limit: int | None = Field(default=None, ge=1)
    depth: int | None = Field(default=None, ge=1)
    include_snippets: bool = True


class CodeOperationNode(BaseModel):
    """Provider-neutral code evidence node."""

    model_config = ConfigDict(extra="forbid")

    name: str
    qualified_name: str | None = None
    kind: str | None = None
    language: str | None = None
    location: CodeOperationLocation | None = None
    snippet: str | None = None
    score: float | None = None

    @classmethod
    def from_provider(
        cls,
        node: ProviderCodeNode,
        *,
        location: CodeOperationLocation,
        snippet: str | None,
    ) -> "CodeOperationNode":
        return cls(
            name=node.name,
            qualified_name=node.qualified_name,
            kind=node.kind,
            language=node.language,
            location=location,
            snippet=snippet,
            score=node.score,
        )


class CodeOperationEdge(BaseModel):
    """Provider-neutral graph edge between code evidence nodes."""

    model_config = ConfigDict(extra="forbid")

    source_qualified_name: str
    target_qualified_name: str
    relationship: str

    @classmethod
    def from_provider(cls, edge: ProviderCodeEdge) -> "CodeOperationEdge":
        return cls(
            source_qualified_name=edge.source_qualified_name,
            target_qualified_name=edge.target_qualified_name,
            relationship=edge.relationship,
        )


class CodeOperationResult(BaseModel):
    """Stable internal service result for code operations."""

    model_config = ConfigDict(extra="forbid")

    operation: CodeOperation
    provider: CodeIntelligenceProviderName = CodeIntelligenceProviderName.CODEGRAPH
    resource_uri: str
    index_status: CodeIndexStatus
    status: CodeOperationStatus
    nodes: list[CodeOperationNode] = Field(default_factory=list)
    edges: list[CodeOperationEdge] = Field(default_factory=list)
    node_count: int = 0
    edge_count: int = 0
    filtered_count: int | None = None
    checked_at: datetime | None = None
    last_error: CodeIndexLastError | None = None
    fallback: CodeIndexFallback | None = None
    warnings: list[str] = Field(default_factory=list)
    readiness: ExternalCodeIndexStatus | None = None
    provider_metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class CodeIntelligenceService:
    """Read-only orchestrator for stable code intelligence operations."""

    _PROVIDER_METHODS = {
        CodeOperation.SYMBOLS: "symbols",
        CodeOperation.DEFINITION: "definition",
        CodeOperation.CALLERS: "callers",
        CodeOperation.CALLEES: "callees",
        CodeOperation.IMPACT: "impact",
    }

    def __init__(
        self,
        *,
        index_service: CodeIndexService,
        provider: CodeIntelligenceProvider,
        budget_policy: CodeEvidenceBudgetPolicy | None = None,
    ) -> None:
        self.index_service = index_service
        self.provider = provider
        self.budget_policy = budget_policy or CodeEvidenceBudgetPolicy()

    def query(self, request: CodeOperationRequest) -> CodeOperationResult:
        """Run one stable operation against a ready OV-managed code index."""

        resource_uri = validate_strict_resource_uri(request.resource_uri)
        layout = self.index_service.resolve_workspace(
            resource_uri,
            account_id=request.account_id,
        )
        readiness = self.index_service.read_query_readiness(
            layout,
            operation=request.operation.value,
        )
        if readiness.status is not CodeIndexStatus.READY:
            return self._not_ready_result(request, readiness)

        provider_request = ProviderQueryRequest(
            code_index_root=self.index_service.code_index_root,
            workspace_path=layout.active_workspace,
            query=request.query,
            symbol=request.symbol,
            kind=request.kind,
            limit=request.limit,
            depth=request.depth,
            include_snippets=request.include_snippets,
        )
        method_name = self._PROVIDER_METHODS[request.operation]
        provider_result = getattr(self.provider, method_name)(provider_request)
        return self._from_provider_result(request, readiness, provider_result, layout.active_workspace)

    def symbols(self, request: CodeOperationRequest) -> CodeOperationResult:
        """Run the stable symbols operation."""

        return self._query_as(CodeOperation.SYMBOLS, request)

    def definition(self, request: CodeOperationRequest) -> CodeOperationResult:
        """Run the stable definition operation."""

        return self._query_as(CodeOperation.DEFINITION, request)

    def callers(self, request: CodeOperationRequest) -> CodeOperationResult:
        """Run the stable callers operation."""

        return self._query_as(CodeOperation.CALLERS, request)

    def callees(self, request: CodeOperationRequest) -> CodeOperationResult:
        """Run the stable callees operation."""

        return self._query_as(CodeOperation.CALLEES, request)

    def impact(self, request: CodeOperationRequest) -> CodeOperationResult:
        """Run the stable impact operation."""

        return self._query_as(CodeOperation.IMPACT, request)

    def _query_as(
        self,
        operation: CodeOperation,
        request: CodeOperationRequest,
    ) -> CodeOperationResult:
        if request.operation is not operation:
            raise ValueError(f"request operation must be {operation.value}")
        return self.query(request)

    def _not_ready_result(
        self,
        request: CodeOperationRequest,
        readiness: ExternalCodeIndexStatus,
    ) -> CodeOperationResult:
        fallback = readiness.fallback or CodeIndexFallback(
            mode="openviking_search_read",
            reason=_FALLBACK_REASON_BY_INDEX_STATUS.get(
                readiness.status,
                "code_index_missing",
            ),
            operation=request.operation.value,
        )
        if fallback.operation != request.operation.value:
            fallback = fallback.model_copy(update={"operation": request.operation.value})
        result = CodeOperationResult(
            operation=request.operation,
            provider=readiness.provider,
            resource_uri=request.resource_uri,
            index_status=readiness.status,
            status=CodeOperationStatus.FALLBACK,
            node_count=0,
            edge_count=0,
            filtered_count=readiness.filtered_count,
            checked_at=readiness.checked_at,
            last_error=readiness.last_error,
            fallback=fallback,
            warnings=[_OPERATION_FALLBACK_WARNING],
            readiness=readiness,
        )
        observe_code_query_fallback(
            operation=request.operation.value,
            resource_uri=request.resource_uri,
            account_id=request.account_id,
            readiness=readiness,
            index_status=result.index_status,
            provider=result.provider,
            fallback_mode=fallback.mode,
            fallback_reason=fallback.reason,
            last_error=result.last_error,
            checked_at=result.checked_at,
            logger=logger,
        )
        return result

    def _from_provider_result(
        self,
        request: CodeOperationRequest,
        readiness: ExternalCodeIndexStatus,
        provider_result: ProviderQueryResult,
        active_workspace: Path,
    ) -> CodeOperationResult:
        checked_at = provider_result.checked_at or readiness.checked_at
        if provider_result.last_error is not None:
            if provider_result.last_error.code == "provider_not_found":
                return self._empty_ok_result(
                    request,
                    readiness,
                    provider_result,
                    checked_at=checked_at,
                )
            return self._provider_query_fallback_result(
                request,
                readiness,
                provider_result,
                checked_at=checked_at,
            )
        if provider_result.status is not CodeIndexStatus.READY:
            return self._provider_query_fallback_result(
                request,
                readiness,
                provider_result,
                checked_at=checked_at,
            )

        nodes, service_filtered_count, metadata = self._map_provider_nodes(
            request,
            provider_result.nodes,
            active_workspace=active_workspace,
            resource_uri=request.resource_uri,
        )
        nodes, node_budget_filtered_count, node_budget_metadata = self._apply_node_budget(
            request.operation,
            nodes,
        )
        service_filtered_count += node_budget_filtered_count
        metadata.update(node_budget_metadata)
        edges, edge_filtered_count = self._map_provider_edges(provider_result.edges, nodes)
        service_filtered_count += edge_filtered_count
        safe_provider_metadata = _safe_provider_metadata(provider_result.provider_metadata)
        safe_provider_metadata.update(metadata)
        filtered_count = _merge_filtered_count(provider_result.filtered_count, service_filtered_count)
        result = CodeOperationResult(
            operation=request.operation,
            provider=provider_result.provider,
            resource_uri=request.resource_uri,
            index_status=readiness.status,
            status=CodeOperationStatus.OK,
            nodes=nodes,
            edges=edges,
            node_count=len(nodes),
            edge_count=len(edges),
            filtered_count=filtered_count,
            checked_at=checked_at,
            provider_metadata=safe_provider_metadata,
        )
        return self._enforce_result_char_budget(result)

    def _empty_ok_result(
        self,
        request: CodeOperationRequest,
        readiness: ExternalCodeIndexStatus,
        provider_result: ProviderQueryResult,
        *,
        checked_at: datetime | None,
    ) -> CodeOperationResult:
        return CodeOperationResult(
            operation=request.operation,
            provider=provider_result.provider,
            resource_uri=request.resource_uri,
            index_status=readiness.status,
            status=CodeOperationStatus.OK,
            node_count=0,
            edge_count=0,
            filtered_count=provider_result.filtered_count,
            checked_at=checked_at,
            provider_metadata=_safe_provider_metadata(provider_result.provider_metadata),
        )

    def _provider_query_fallback_result(
        self,
        request: CodeOperationRequest,
        readiness: ExternalCodeIndexStatus,
        provider_result: ProviderQueryResult,
        *,
        checked_at: datetime | None,
    ) -> CodeOperationResult:
        result = CodeOperationResult(
            operation=request.operation,
            provider=provider_result.provider,
            resource_uri=request.resource_uri,
            index_status=readiness.status,
            status=CodeOperationStatus.FALLBACK,
            node_count=0,
            edge_count=0,
            filtered_count=provider_result.filtered_count,
            checked_at=checked_at,
            last_error=self._sanitize_query_error(provider_result, checked_at=checked_at),
            fallback=CodeIndexFallback(
                mode="openviking_search_read",
                reason=_PROVIDER_QUERY_FAILED_REASON,
                operation=request.operation.value,
            ),
            warnings=[_OPERATION_FALLBACK_WARNING],
            provider_metadata=_safe_provider_metadata(provider_result.provider_metadata),
        )
        observe_code_query_fallback(
            operation=request.operation.value,
            resource_uri=request.resource_uri,
            account_id=request.account_id,
            readiness=readiness,
            index_status=result.index_status,
            provider=result.provider,
            fallback_mode=result.fallback.mode if result.fallback is not None else None,
            fallback_reason=result.fallback.reason if result.fallback is not None else None,
            last_error=result.last_error,
            checked_at=result.checked_at,
            logger=logger,
        )
        return result

    @staticmethod
    def _sanitize_query_error(
        provider_result: ProviderQueryResult,
        *,
        checked_at: datetime | None,
    ) -> CodeIndexLastError:
        sanitized = sanitize_code_index_last_error(
            provider_result.last_error
            or CodeIndexLastError(
                code=_PROVIDER_QUERY_FAILED_REASON,
                summary="Code graph intelligence query failed.",
                occurred_at=checked_at,
            ),
            status=CodeIndexStatus.FAILED,
            occurred_at=checked_at,
        )
        return sanitized.model_copy(update={"code": _PROVIDER_QUERY_FAILED_REASON})

    def _map_provider_nodes(
        self,
        request: CodeOperationRequest,
        provider_nodes: list[ProviderCodeNode],
        *,
        active_workspace: Path,
        resource_uri: str,
    ) -> tuple[list[CodeOperationNode], int, dict[str, int]]:
        mapper = CodeEvidencePathMapper(
            active_workspace=active_workspace,
            resource_uri=resource_uri,
        )
        nodes: list[CodeOperationNode] = []
        filtered_count = 0
        snippet_truncated_count = 0
        for provider_node in provider_nodes:
            if not _safe_provider_node_scalars(provider_node):
                filtered_count += 1
                continue
            location = mapper.map_location(provider_node.location)
            if location is None:
                filtered_count += 1
                continue
            snippet = provider_node.snippet if request.include_snippets else None
            if not _safe_provider_snippet(snippet):
                filtered_count += 1
                continue
            snippet, was_truncated = truncate_snippet_lines(
                snippet,
                max_lines=self.budget_policy.max_snippet_lines,
            )
            if was_truncated:
                filtered_count += 1
                snippet_truncated_count += 1
            nodes.append(
                CodeOperationNode.from_provider(
                    provider_node,
                    location=location,
                    snippet=snippet,
                )
            )
        metadata: dict[str, int] = {}
        if snippet_truncated_count:
            metadata["snippet_truncated_count"] = snippet_truncated_count
        return nodes, filtered_count, metadata

    def _apply_node_budget(
        self,
        operation: CodeOperation,
        nodes: list[CodeOperationNode],
    ) -> tuple[list[CodeOperationNode], int, dict[str, int]]:
        max_nodes = None
        if operation in {CodeOperation.CALLERS, CodeOperation.CALLEES}:
            max_nodes = self.budget_policy.max_call_chain_nodes
        elif operation is CodeOperation.IMPACT:
            max_nodes = self.budget_policy.max_impact_nodes
        if max_nodes is None or len(nodes) <= max_nodes:
            return nodes, 0, {}
        removed = len(nodes) - max_nodes
        return nodes[:max_nodes], removed, {"node_budget_truncated_count": removed}

    @staticmethod
    def _map_provider_edges(
        provider_edges: list[ProviderCodeEdge],
        nodes: list[CodeOperationNode],
    ) -> tuple[list[CodeOperationEdge], int]:
        survivor_names = {node.qualified_name for node in nodes if node.qualified_name}
        edges: list[CodeOperationEdge] = []
        filtered_count = 0
        for provider_edge in provider_edges:
            if not _safe_provider_text_scalar(provider_edge.relationship, required=True):
                filtered_count += 1
                continue
            if (
                provider_edge.source_qualified_name in survivor_names
                and provider_edge.target_qualified_name in survivor_names
            ):
                edges.append(CodeOperationEdge.from_provider(provider_edge))
            else:
                filtered_count += 1
        return edges, filtered_count

    def _enforce_result_char_budget(self, result: CodeOperationResult) -> CodeOperationResult:
        removed_count = 0
        current = result
        while _serialized_result_len(current) > self.budget_policy.max_result_chars and current.nodes:
            removed_count += 1
            nodes = current.nodes[:-1]
            edges, removed_edges = self._filter_edges_for_nodes(current.edges, nodes)
            removed_count += removed_edges
            metadata = dict(current.provider_metadata)
            metadata["result_char_budget_truncated_count"] = removed_count
            current = current.model_copy(
                update={
                    "nodes": nodes,
                    "edges": edges,
                    "node_count": len(nodes),
                    "edge_count": len(edges),
                    "filtered_count": _merge_filtered_count(result.filtered_count, removed_count),
                    "provider_metadata": metadata,
                }
            )
        if _serialized_result_len(current) <= self.budget_policy.max_result_chars:
            return current
        metadata = {
            "result_char_budget_truncated_count": removed_count,
        }
        return current.model_copy(
            update={
                "nodes": [],
                "edges": [],
                "node_count": 0,
                "edge_count": 0,
                "filtered_count": _merge_filtered_count(result.filtered_count, removed_count),
                "provider_metadata": metadata,
            }
        )

    @staticmethod
    def _filter_edges_for_nodes(
        edges: list[CodeOperationEdge],
        nodes: list[CodeOperationNode],
    ) -> tuple[list[CodeOperationEdge], int]:
        survivor_names = {node.qualified_name for node in nodes if node.qualified_name}
        kept = [
            edge
            for edge in edges
            if edge.source_qualified_name in survivor_names
            and edge.target_qualified_name in survivor_names
        ]
        return kept, len(edges) - len(kept)


def _merge_filtered_count(provider_count: int | None, service_count: int) -> int | None:
    if provider_count is None and service_count == 0:
        return None
    return (provider_count or 0) + service_count


def _serialized_result_len(result: CodeOperationResult) -> int:
    payload = result.model_dump(mode="json", exclude_none=True)
    return len(json.dumps(payload, ensure_ascii=False))


def _safe_provider_metadata(
    metadata: dict[str, str | int | float | bool],
) -> dict[str, str | int | float | bool]:
    return {
        key: value
        for key, value in metadata.items()
        if _safe_metadata_key(key) and _safe_metadata_value(value)
    }


def _safe_metadata_key(key: str) -> bool:
    if re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", key) is None:
        return False
    lowered = key.lower()
    if any(token in lowered for token in _UNSAFE_PROVIDER_METADATA_KEY_TOKENS):
        return False
    return key in _SAFE_PROVIDER_METADATA_KEYS or key in _SERVICE_GENERATED_METADATA_KEYS


def _safe_metadata_value(value: str | int | float | bool) -> bool:
    if isinstance(value, bool | int | float):
        return True
    if not isinstance(value, str) or len(value) > _MAX_PROVIDER_METADATA_VALUE_CHARS:
        return False
    decoded = _decode_provider_text_repeated(value)
    if len(decoded) > _MAX_PROVIDER_METADATA_VALUE_CHARS:
        return False
    return not _contains_unsafe_provider_text(decoded)


def _safe_provider_node_scalars(node: ProviderCodeNode) -> bool:
    return (
        _safe_provider_text_scalar(node.name, required=True)
        and _safe_provider_text_scalar(node.qualified_name)
        and _safe_provider_text_scalar(node.kind)
        and _safe_provider_text_scalar(node.language)
    )


def _safe_provider_text_scalar(value: str | None, *, required: bool = False) -> bool:
    if value is None:
        return not required
    if not isinstance(value, str) or not value or len(value) > _MAX_PROVIDER_SCALAR_CHARS:
        return False
    decoded = _decode_provider_text_repeated(value)
    if (
        not decoded
        or len(decoded) > _MAX_PROVIDER_SCALAR_CHARS
        or decoded != decoded.strip()
    ):
        return False
    return not _contains_unsafe_provider_text(decoded)


def _safe_provider_snippet(snippet: str | None) -> bool:
    if snippet is None:
        return True
    if not isinstance(snippet, str):
        return False
    decoded = _decode_provider_text_repeated(snippet)
    return not _contains_unsafe_provider_snippet_text(decoded)


def _contains_unsafe_provider_text(value: str) -> bool:
    lowered = value.lower()
    if "/" in value or "\\" in value:
        return True
    if _WINDOWS_DRIVE_MARKER_RE.search(value):
        return True
    return any(token in lowered for token in _UNSAFE_PROVIDER_TEXT_TOKENS)


def _contains_unsafe_provider_snippet_text(value: str) -> bool:
    normalized = value.lower().replace("\\", "/")
    if _LOCAL_ABSOLUTE_PATH_RE.search(normalized):
        return True
    if _WINDOWS_DRIVE_MARKER_RE.search(value):
        return True
    return any(token in normalized for token in _UNSAFE_PROVIDER_SNIPPET_TOKENS)


def _decode_provider_text_repeated(value: str) -> str:
    decoded = value
    for _ in range(5):
        next_value = unquote(decoded)
        if next_value == decoded:
            return decoded
        decoded = next_value
    return decoded
