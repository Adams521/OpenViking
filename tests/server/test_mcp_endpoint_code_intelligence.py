# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

"""Focused tests for readonly Code Intelligence MCP tools."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import openviking.server.mcp_endpoint as mcp_endpoint
from openviking.codeint import (
    CodeIndexFallback,
    CodeIndexLastError,
    CodeIndexStatus,
    CodeOperation,
    CodeOperationEdge,
    CodeOperationNode,
    CodeOperationRequest,
    CodeOperationResult,
    CodeOperationStatus,
    ExternalCodeIndexStatus,
    MappedEvidenceLocation,
)
from openviking.server.dependencies import set_service
from openviking.server.identity import RequestContext, Role
from openviking.server.mcp_endpoint import (
    _mcp_ctx,
    code_callees,
    code_callers,
    code_definition,
    code_impact,
    code_status,
    code_symbols,
)
from openviking_cli.session.user_id import UserIdentifier

RESOURCE_URI = "viking://resources/demo"
CHECKED_AT = datetime(2026, 7, 9, tzinfo=timezone.utc)
DEFAULT_CTX = RequestContext(
    user=UserIdentifier("acct-a", "test_user"),
    role=Role.ROOT,
)
UNSAFE_MARKERS = (
    "/home/",
    "/tmp/openviking-upload",
    "/var/lib/openviking",
    ".codegraph",
    "active/workspace",
    "metadata.json",
    "build.lock",
    "workspace_path",
    "index_path",
    "stderr",
    "stdout",
    "Traceback",
)


class FakeCodeIndexService:
    def __init__(self) -> None:
        self.status = CodeIndexStatus.READY
        self.resolve_calls: list[tuple[str, str]] = []
        self.readiness_calls: list[tuple[object, str | None]] = []

    def resolve_workspace(self, resource_uri: str, account_id: str = "default"):
        self.resolve_calls.append((resource_uri, account_id))
        return SimpleNamespace(resource_uri=resource_uri, account_id=account_id)

    def read_query_readiness(
        self,
        layout,
        *,
        operation: str | None = None,
    ) -> ExternalCodeIndexStatus:
        self.readiness_calls.append((layout, operation))
        fallback = None
        warnings: list[str] = []
        if self.status is not CodeIndexStatus.READY:
            reasons = {
                CodeIndexStatus.MISSING: "code_index_missing",
                CodeIndexStatus.BUILDING: "code_index_building",
                CodeIndexStatus.STALE: "code_index_stale",
                CodeIndexStatus.FAILED: "code_index_failed",
                CodeIndexStatus.INCOMPATIBLE: "provider_incompatible",
            }
            fallback = CodeIndexFallback(
                mode="openviking_search_read",
                reason=reasons[self.status],
                operation=operation,
            )
            warnings = ["Code graph intelligence is not ready for this resource."]
        return ExternalCodeIndexStatus(
            resource_uri=layout.resource_uri,
            status=self.status,
            checked_at=CHECKED_AT,
            fallback=fallback,
            warnings=warnings,
            filtered_count=2 if self.status is not CodeIndexStatus.READY else None,
        )


class FakeCodeIntelligenceService:
    def __init__(self) -> None:
        self.index_service = FakeCodeIndexService()
        self.calls: list[CodeOperationRequest] = []
        self.operation_status = CodeOperationStatus.OK
        self.operation_index_status = CodeIndexStatus.READY
        self.unsafe_result = False

    def _result(self, request: CodeOperationRequest) -> CodeOperationResult:
        self.calls.append(request)
        if self.unsafe_result:
            return CodeOperationResult(
                operation=request.operation,
                resource_uri=request.resource_uri,
                index_status=CodeIndexStatus.READY,
                status=CodeOperationStatus.OK,
                nodes=[
                    CodeOperationNode(
                        name="/home/adams/private.py",
                        qualified_name="demo.Traceback",
                        kind="function",
                        language="python",
                        location=MappedEvidenceLocation(
                            uri=f"{request.resource_uri}/src/safe.py",
                            relative_path="src/safe.py",
                            line_start=1,
                            line_end=2,
                        ),
                        snippet="Traceback stdout /tmp/openviking-upload/source.py",
                    )
                ],
                edges=[
                    CodeOperationEdge(
                        source_qualified_name="workspace_path",
                        target_qualified_name="metadata.json",
                        relationship="stderr",
                    )
                ],
                node_count=1,
                edge_count=1,
                filtered_count=1,
                last_error=CodeIndexLastError(
                    code="provider_query_failed",
                    summary="/var/lib/openviking/active/workspace/.codegraph/build.lock",
                ),
                provider_metadata={
                    "schema": "v1",
                    "workspace_path": "/var/lib/openviking/active/workspace",
                    "stderr": "Traceback",
                },
            )
        if self.operation_status is CodeOperationStatus.FALLBACK:
            reasons = {
                CodeIndexStatus.MISSING: "code_index_missing",
                CodeIndexStatus.BUILDING: "code_index_building",
                CodeIndexStatus.STALE: "code_index_stale",
                CodeIndexStatus.FAILED: "code_index_failed",
                CodeIndexStatus.INCOMPATIBLE: "provider_incompatible",
                CodeIndexStatus.READY: "provider_query_failed",
            }
            reason = reasons[self.operation_index_status]
            return CodeOperationResult(
                operation=request.operation,
                resource_uri=request.resource_uri,
                index_status=self.operation_index_status,
                status=CodeOperationStatus.FALLBACK,
                node_count=0,
                edge_count=0,
                filtered_count=3,
                checked_at=CHECKED_AT,
                fallback=CodeIndexFallback(
                    mode="openviking_search_read",
                    reason=reason,
                    operation=request.operation.value,
                ),
                warnings=[
                    "Code graph intelligence is unavailable for this resource; "
                    "OpenViking search/read fallback is available."
                ],
            )
        snippet = "def target():\n    return 1" if request.include_snippets else None
        return CodeOperationResult(
            operation=request.operation,
            resource_uri=request.resource_uri,
            index_status=self.operation_index_status,
            status=self.operation_status,
            nodes=[
                CodeOperationNode(
                    name="target",
                    qualified_name="demo.target",
                    kind="function",
                    language="python",
                    location=MappedEvidenceLocation(
                        uri=f"{request.resource_uri}/src/app.py",
                        relative_path="src/app.py",
                        line_start=10,
                        line_end=12,
                        column_start=1,
                        column_end=8,
                    ),
                    snippet=snippet,
                    score=0.98,
                )
            ],
            edges=[
                CodeOperationEdge(
                    source_qualified_name="demo.caller",
                    target_qualified_name="demo.target",
                    relationship="calls",
                )
            ],
            node_count=1,
            edge_count=1,
            filtered_count=2,
            checked_at=CHECKED_AT,
            provider_metadata={"schema": "v1", "depth": request.depth or 1},
        )

    def symbols(self, request: CodeOperationRequest) -> CodeOperationResult:
        return self._result(request)

    def definition(self, request: CodeOperationRequest) -> CodeOperationResult:
        return self._result(request)

    def callers(self, request: CodeOperationRequest) -> CodeOperationResult:
        return self._result(request)

    def callees(self, request: CodeOperationRequest) -> CodeOperationResult:
        return self._result(request)

    def impact(self, request: CodeOperationRequest) -> CodeOperationResult:
        return self._result(request)


@pytest.fixture(autouse=True)
def _set_mcp_identity(service):
    fake = FakeCodeIntelligenceService()
    service._code_intelligence_service = fake
    set_service(service)
    token = _mcp_ctx.set(DEFAULT_CTX)
    yield fake
    _mcp_ctx.reset(token)


@pytest.fixture
def fake_code_intelligence(_set_mcp_identity) -> FakeCodeIntelligenceService:
    return _set_mcp_identity


def _assert_no_unsafe_text(text: str) -> None:
    for marker in UNSAFE_MARKERS:
        assert marker not in text


async def test_code_status_uses_readiness_boundary_and_account_context(fake_code_intelligence):
    fake_code_intelligence.index_service.status = CodeIndexStatus.BUILDING

    out = await code_status(RESOURCE_URI)

    assert "operation: status" in out
    assert "resource_uri: viking://resources/demo" in out
    assert "index_status: building" in out
    assert "fallback.mode: openviking_search_read" in out
    assert "fallback.reason: code_index_building" in out
    assert fake_code_intelligence.calls == []
    assert fake_code_intelligence.index_service.resolve_calls == [(RESOURCE_URI, "acct-a")]
    assert [call[1] for call in fake_code_intelligence.index_service.readiness_calls] == [None]


@pytest.mark.parametrize(
    ("func_name", "operation", "kwargs", "expected"),
    [
        (
            "code_symbols",
            CodeOperation.SYMBOLS,
            {"query": "target", "kind": "function", "limit": 10, "include_snippets": False},
            {"query": "target", "symbol": None, "limit": 10, "depth": None},
        ),
        (
            "code_definition",
            CodeOperation.DEFINITION,
            {"symbol": "demo.target", "limit": 1},
            {"query": None, "symbol": "demo.target", "limit": 1, "depth": None},
        ),
        (
            "code_callers",
            CodeOperation.CALLERS,
            {"symbol": "demo.target", "depth": 2, "limit": 3},
            {"query": None, "symbol": "demo.target", "limit": 3, "depth": 2},
        ),
        (
            "code_callees",
            CodeOperation.CALLEES,
            {"symbol": "demo.target", "depth": 2, "limit": 3},
            {"query": None, "symbol": "demo.target", "limit": 3, "depth": 2},
        ),
        (
            "code_impact",
            CodeOperation.IMPACT,
            {"symbol": "demo.target", "depth": 3, "limit": 5},
            {"query": None, "symbol": "demo.target", "limit": 5, "depth": 3},
        ),
    ],
)
async def test_operation_tools_construct_code_operation_request(
    fake_code_intelligence,
    func_name: str,
    operation: CodeOperation,
    kwargs: dict[str, object],
    expected: dict[str, object],
):
    out = await getattr(mcp_endpoint, func_name)(RESOURCE_URI, **kwargs)

    assert "status: ok" in out
    assert f"operation: {operation.value}" in out
    assert "node_count: 1" in out
    assert "edge_count: 1" in out
    assert "name=target" in out
    assert f"uri={RESOURCE_URI}/src/app.py" in out
    if kwargs.get("include_snippets") is False:
        assert "snippet:" not in out

    assert len(fake_code_intelligence.calls) == 1
    request = fake_code_intelligence.calls[0]
    assert isinstance(request, CodeOperationRequest)
    assert request.operation is operation
    assert request.resource_uri == RESOURCE_URI
    assert request.account_id == "acct-a"
    assert request.query == expected["query"]
    assert request.symbol == expected["symbol"]
    assert request.limit == expected["limit"]
    assert request.depth == expected["depth"]
    assert request.kind == kwargs.get("kind")


@pytest.mark.parametrize(
    "resource_uri",
    [
        "/tmp/source",
        "https://example.com/source",
        "viking://",
        "viking://user/default/resources/demo",
        "viking://resources/demo?path=/tmp/source",
        "viking://resources/demo#fragment",
        "viking://resources/demo%2Fsecret",
        "",
        None,
        42,
    ],
)
async def test_invalid_resource_uris_are_rejected_before_service(
    fake_code_intelligence,
    resource_uri: object,
):
    out = await code_symbols(resource_uri, query="target")  # type: ignore[arg-type]

    assert out == "Error: Invalid code intelligence resource URI."
    assert fake_code_intelligence.calls == []
    assert fake_code_intelligence.index_service.resolve_calls == []
    if resource_uri not in ("", None):
        assert str(resource_uri) not in out


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda: code_symbols(RESOURCE_URI, query=""), "query"),
        (lambda: code_symbols(RESOURCE_URI, query=None), "query"),
        (lambda: code_definition(RESOURCE_URI, symbol=""), "symbol"),
        (lambda: code_callers(RESOURCE_URI, symbol=None), "symbol"),
        (lambda: code_callees(RESOURCE_URI, symbol=42), "symbol"),
        (lambda: code_impact(RESOURCE_URI, symbol=""), "symbol"),
    ],
)
async def test_required_query_and_symbol_are_rejected(
    fake_code_intelligence,
    call,
    message: str,
):
    out = await call()

    assert out.startswith("Error:")
    assert message in out
    assert fake_code_intelligence.calls == []


@pytest.mark.parametrize(
    "call",
    [
        lambda: code_symbols(RESOURCE_URI, query="x", limit=0),
        lambda: code_symbols(RESOURCE_URI, query="x", limit=101),
        lambda: code_definition(RESOURCE_URI, symbol="x", limit=51),
        lambda: code_callers(RESOURCE_URI, symbol="x", limit=31),
        lambda: code_callers(RESOURCE_URI, symbol="x", depth=11),
        lambda: code_callers(RESOURCE_URI, symbol="x", depth=0),
        lambda: code_impact(RESOURCE_URI, symbol="x", limit=51),
        lambda: code_impact(RESOURCE_URI, symbol="x", include_snippets="yes"),
    ],
)
async def test_limit_depth_and_boolean_bounds_match_http_contract(
    fake_code_intelligence,
    call,
):
    out = await call()

    assert out.startswith("Error:")
    assert fake_code_intelligence.calls == []


@pytest.mark.parametrize(
    ("index_status", "reason"),
    [
        (CodeIndexStatus.MISSING, "code_index_missing"),
        (CodeIndexStatus.BUILDING, "code_index_building"),
        (CodeIndexStatus.STALE, "code_index_stale"),
        (CodeIndexStatus.FAILED, "code_index_failed"),
        (CodeIndexStatus.INCOMPATIBLE, "provider_incompatible"),
        (CodeIndexStatus.READY, "provider_query_failed"),
    ],
)
async def test_fallback_results_are_handled_tool_outputs(
    fake_code_intelligence,
    index_status: CodeIndexStatus,
    reason: str,
):
    fake_code_intelligence.operation_status = CodeOperationStatus.FALLBACK
    fake_code_intelligence.operation_index_status = index_status

    out = await code_callers(RESOURCE_URI, symbol="demo.target")

    assert "status: fallback" in out
    assert f"index_status: {index_status.value}" in out
    assert "fallback.mode: openviking_search_read" in out
    assert f"fallback.reason: {reason}" in out
    assert "node_count: 0" in out
    assert "edge_count: 0" in out
    _assert_no_unsafe_text(out)


async def test_mcp_output_redacts_unsafe_result_fields(fake_code_intelligence):
    fake_code_intelligence.unsafe_result = True

    out = await code_symbols(RESOURCE_URI, query="target")

    assert "operation: symbols" in out
    assert "resource_uri: viking://resources/demo" in out
    _assert_no_unsafe_text(out)


async def test_tool_registration_discovery_includes_readonly_annotations():
    discovered_tools = await mcp_endpoint.mcp.list_tools()
    tool_names = [tool.name for tool in discovered_tools]
    tools = {tool.name: tool for tool in discovered_tools}
    new_names = {
        "code_status",
        "code_symbols",
        "code_definition",
        "code_callers",
        "code_callees",
        "code_impact",
    }

    assert tool_names == [
        "find",
        "search",
        "recall",
        "read",
        "list",
        "remember",
        "add_resource",
        "list_watches",
        "cancel_watch",
        "grep",
        "glob",
        "forget",
        "code_status",
        "code_symbols",
        "code_definition",
        "code_callers",
        "code_callees",
        "code_impact",
        "code_outline",
        "code_search",
        "code_expand",
        "health",
    ]
    assert new_names <= set(tools)
    assert {
        "find",
        "search",
        "read",
        "list",
        "recall",
        "remember",
        "add_resource",
        "list_watches",
        "cancel_watch",
        "grep",
        "glob",
        "forget",
        "code_outline",
        "code_search",
        "code_expand",
    } <= set(tools)
    assert not {
        "code_references",
        "code_outline_v1",
        "code_workspace",
        "code_exec",
        "code_reindex",
    } & set(tools)

    for name in new_names:
        tool = tools[name]
        assert tool.annotations is not None
        assert tool.annotations.readOnlyHint is True
        assert tool.annotations.destructiveHint is False
        assert tool.annotations.idempotentHint is True
        assert tool.annotations.openWorldHint is False
        assert "readonly" in (tool.description or "").lower()
        assert "viking://resources" in json.dumps(tool.inputSchema)

    assert "query" in tools["code_symbols"].inputSchema["required"]
    assert "symbol" in tools["code_definition"].inputSchema["required"]
