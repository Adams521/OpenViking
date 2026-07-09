# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0
"""Tests for /api/v1/code-intelligence/* endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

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

RESOURCE_URI = "viking://resources/demo"


class FakeCodeIndexService:
    def __init__(self) -> None:
        self.resolve_calls: list[tuple[str, str]] = []
        self.readiness_calls: list[tuple[object, str | None]] = []
        self.status = CodeIndexStatus.READY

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
            checked_at=datetime(2026, 7, 9, tzinfo=timezone.utc),
            fallback=fallback,
            warnings=warnings,
            filtered_count=3 if self.status is not CodeIndexStatus.READY else None,
        )


class FakeCodeIntelligenceService:
    def __init__(self) -> None:
        self.index_service = FakeCodeIndexService()
        self.calls: list[CodeOperationRequest] = []
        self.operation_status = CodeOperationStatus.OK
        self.operation_index_status = CodeIndexStatus.READY

    def _result(self, request: CodeOperationRequest) -> CodeOperationResult:
        self.calls.append(request)
        readiness = None
        last_error = None
        fallback = None
        warnings: list[str] = []
        if self.operation_status is CodeOperationStatus.FALLBACK:
            fallback = CodeIndexFallback(
                mode="openviking_search_read",
                reason=(
                    "provider_query_failed"
                    if self.operation_index_status is CodeIndexStatus.READY
                    else "code_index_stale"
                ),
                operation=request.operation.value,
            )
            warnings = [
                "Code graph intelligence is unavailable for this resource; "
                "OpenViking search/read fallback is available."
            ]
            readiness = ExternalCodeIndexStatus(
                resource_uri=request.resource_uri,
                status=self.operation_index_status,
                fallback=CodeIndexFallback(
                    mode="openviking_search_read",
                    reason="code_index_stale",
                    operation=request.operation.value,
                ),
                warnings=["Code graph intelligence is not ready for this resource."],
            )
        if self.operation_status is CodeOperationStatus.ERROR:
            last_error = CodeIndexLastError(
                code="provider_query_failed",
                summary="Code graph intelligence query failed.",
            )
        nodes = []
        edges = []
        if self.operation_status is CodeOperationStatus.OK:
            nodes = [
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
                    snippet="def target():\n    return 1",
                    score=0.98,
                )
            ]
            edges = [
                CodeOperationEdge(
                    source_qualified_name="demo.caller",
                    target_qualified_name="demo.target",
                    relationship="calls",
                )
            ]
        return CodeOperationResult(
            operation=request.operation,
            resource_uri=request.resource_uri,
            index_status=self.operation_index_status,
            status=self.operation_status,
            nodes=nodes,
            edges=edges,
            node_count=len(nodes),
            edge_count=len(edges),
            filtered_count=2,
            checked_at=datetime(2026, 7, 9, tzinfo=timezone.utc),
            last_error=last_error,
            readiness=readiness,
            fallback=fallback,
            warnings=warnings,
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


@pytest.fixture
def fake_code_intelligence(service) -> FakeCodeIntelligenceService:
    fake = FakeCodeIntelligenceService()
    service._code_intelligence_service = fake
    return fake


def _error_code(body: dict) -> str:
    return body["error"]["code"]


def _json_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


@pytest.mark.parametrize(
    ("path", "payload", "operation"),
    [
        (
            "/api/v1/code-intelligence/symbols",
            {"resource_uri": RESOURCE_URI, "query": "target", "limit": 10},
            CodeOperation.SYMBOLS,
        ),
        (
            "/api/v1/code-intelligence/definition",
            {"resource_uri": RESOURCE_URI, "symbol": "demo.target", "limit": 1},
            CodeOperation.DEFINITION,
        ),
        (
            "/api/v1/code-intelligence/callers",
            {"resource_uri": RESOURCE_URI, "symbol": "demo.target", "depth": 2, "limit": 3},
            CodeOperation.CALLERS,
        ),
        (
            "/api/v1/code-intelligence/callees",
            {"resource_uri": RESOURCE_URI, "symbol": "demo.target", "depth": 2, "limit": 3},
            CodeOperation.CALLEES,
        ),
        (
            "/api/v1/code-intelligence/impact",
            {"resource_uri": RESOURCE_URI, "symbol": "demo.target", "depth": 3, "limit": 5},
            CodeOperation.IMPACT,
        ),
    ],
)
async def test_operation_endpoints_call_shared_service_contract(
    client,
    fake_code_intelligence,
    path: str,
    payload: dict,
    operation: CodeOperation,
):
    resp = await client.post(path, json=payload)

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["result"]["operation"] == operation.value
    assert body["result"]["provider"] == "codegraph"
    assert body["result"]["resource_uri"] == RESOURCE_URI
    assert body["result"]["index_status"] == "ready"
    assert body["result"]["status"] == "ok"
    assert body["result"]["node_count"] == 1
    assert body["result"]["edge_count"] == 1
    assert body["result"]["filtered_count"] == 2
    assert body["result"]["nodes"][0]["location"]["uri"] == f"{RESOURCE_URI}/src/app.py"
    assert body["result"]["nodes"][0]["location"]["relative_path"] == "src/app.py"

    assert len(fake_code_intelligence.calls) == 1
    request = fake_code_intelligence.calls[0]
    assert isinstance(request, CodeOperationRequest)
    assert request.operation is operation
    assert request.resource_uri == RESOURCE_URI
    assert request.account_id == "default"


async def test_get_and_post_status_use_readiness_boundary(client, fake_code_intelligence):
    fake_code_intelligence.index_service.status = CodeIndexStatus.BUILDING

    get_resp = await client.get(
        "/api/v1/code-intelligence/status",
        params={"resource_uri": RESOURCE_URI},
    )
    post_resp = await client.post(
        "/api/v1/code-intelligence/status",
        json={"resource_uri": RESOURCE_URI},
    )

    for resp in (get_resp, post_resp):
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["result"]["resource_uri"] == RESOURCE_URI
        assert body["result"]["status"] == "building"
        assert body["result"]["fallback"]["mode"] == "openviking_search_read"
        assert body["result"]["fallback"]["reason"] == "code_index_building"
        assert body["result"]["filtered_count"] == 3

    assert fake_code_intelligence.calls == []
    assert fake_code_intelligence.index_service.resolve_calls == [
        (RESOURCE_URI, "default"),
        (RESOURCE_URI, "default"),
    ]
    assert [call[1] for call in fake_code_intelligence.index_service.readiness_calls] == [
        None,
        None,
    ]


async def test_get_status_rejects_unknown_query_fields(client, fake_code_intelligence):
    resp = await client.get(
        "/api/v1/code-intelligence/status",
        params={"resource_uri": RESOURCE_URI, "extra": "true"},
    )

    assert resp.status_code == 400
    body = resp.json()
    assert body["status"] == "error"
    assert _error_code(body) == "INVALID_ARGUMENT"
    assert fake_code_intelligence.index_service.resolve_calls == []
    assert fake_code_intelligence.calls == []


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/v1/code-intelligence/status", {"resource_uri": RESOURCE_URI, "extra": True}),
        ("/api/v1/code-intelligence/symbols", {"resource_uri": RESOURCE_URI}),
        (
            "/api/v1/code-intelligence/symbols",
            {"resource_uri": RESOURCE_URI, "query": "target", "limit": 0},
        ),
        (
            "/api/v1/code-intelligence/symbols",
            {"resource_uri": RESOURCE_URI, "query": "target", "limit": 101},
        ),
        ("/api/v1/code-intelligence/definition", {"resource_uri": RESOURCE_URI}),
        (
            "/api/v1/code-intelligence/callers",
            {"resource_uri": RESOURCE_URI, "symbol": "target", "depth": 0},
        ),
        (
            "/api/v1/code-intelligence/callers",
            {"resource_uri": RESOURCE_URI, "symbol": "target", "depth": 11},
        ),
        (
            "/api/v1/code-intelligence/callers",
            {"resource_uri": RESOURCE_URI, "symbol": "target", "limit": 31},
        ),
        (
            "/api/v1/code-intelligence/impact",
            {"resource_uri": RESOURCE_URI, "symbol": "target", "limit": 51},
        ),
    ],
)
async def test_invalid_request_models_return_invalid_argument(
    client,
    fake_code_intelligence,
    path: str,
    payload: dict,
):
    resp = await client.post(path, json=payload)

    assert resp.status_code == 400
    body = resp.json()
    assert body["status"] == "error"
    assert _error_code(body) == "INVALID_ARGUMENT"
    assert fake_code_intelligence.calls == []


@pytest.mark.parametrize(
    "resource_uri",
    [
        "/tmp/source",
        "viking://resources/demo%2Fsecret",
        "viking://resources/demo\\secret",
        "viking://resources/demo?path=/tmp/source",
        "viking://resources/demo#fragment",
        "viking://resources/../secret",
        "viking://resources/demo/%252e%252e/secret",
        "viking://user/default/resources/demo",
    ],
)
async def test_invalid_resource_uris_are_rejected_without_echo(
    client,
    fake_code_intelligence,
    resource_uri: str,
):
    resp = await client.post(
        "/api/v1/code-intelligence/symbols",
        json={"resource_uri": resource_uri, "query": "target"},
    )

    assert resp.status_code == 400
    body = resp.json()
    assert body["status"] == "error"
    assert _error_code(body) == "INVALID_ARGUMENT"
    assert resource_uri not in _json_text(body)
    assert fake_code_intelligence.calls == []


async def test_success_response_excludes_internal_and_provider_native_fields(
    client,
    fake_code_intelligence,
):
    resp = await client.post(
        "/api/v1/code-intelligence/symbols",
        json={"resource_uri": RESOURCE_URI, "query": "target"},
    )

    assert resp.status_code == 200
    body = resp.json()
    dump = _json_text(body)
    assert body["result"]["nodes"][0]["location"]["external_user_safe"] is True
    assert body["result"]["provider_metadata"] == {"depth": 1, "schema": "v1"}
    for forbidden in (
        "internal_path",
        "workspace_path",
        "index_path",
        ".codegraph",
        "stdout",
        "stderr",
        "/tmp/openviking-upload",
        "/home/",
        "active/workspace",
        "metadata.json",
    ):
        assert forbidden not in dump


async def test_operation_fallback_serializes_ok_envelope_and_inner_fallback(
    client,
    fake_code_intelligence,
):
    fake_code_intelligence.operation_status = CodeOperationStatus.FALLBACK
    fake_code_intelligence.operation_index_status = CodeIndexStatus.STALE

    resp = await client.post(
        "/api/v1/code-intelligence/callers",
        json={"resource_uri": RESOURCE_URI, "symbol": "demo.target"},
    )

    assert resp.status_code == 200
    body = resp.json()
    dump = _json_text(body)
    assert body["status"] == "ok"
    assert body["result"]["status"] == "fallback"
    assert body["result"]["index_status"] == "stale"
    assert body["result"]["fallback"] == {
        "mode": "openviking_search_read",
        "reason": "code_index_stale",
        "operation": "callers",
    }
    assert body["result"]["warnings"] == [
        "Code graph intelligence is unavailable for this resource; "
        "OpenViking search/read fallback is available."
    ]
    assert body["result"]["nodes"] == []
    assert body["result"]["edges"] == []
    assert body["result"]["node_count"] == 0
    assert body["result"]["edge_count"] == 0
    assert "suggested_tool" not in dump
    assert "telemetry" not in body
    for forbidden in (
        "internal_path",
        "workspace_path",
        "index_path",
        ".codegraph",
        "stdout",
        "stderr",
        "Traceback",
        "/tmp/openviking-upload",
        "/home/",
        "active/workspace",
        "metadata.json",
    ):
        assert forbidden not in dump


async def test_only_v1_code_intelligence_namespace_is_registered(client):
    resp = await client.post(
        "/api/v1/code-intelligence/references",
        json={"resource_uri": RESOURCE_URI, "symbol": "demo.target"},
    )

    assert resp.status_code == 404
    body = resp.json()
    assert body["status"] == "error"
    assert body["error"]["code"] == "NOT_FOUND"
