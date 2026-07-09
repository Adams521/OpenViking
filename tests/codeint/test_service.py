# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from openviking.codeint import (
    CodeIndexFallback,
    CodeIndexLastError,
    CodeIndexService,
    CodeIndexStatus,
    CodeIndexWorkspaceLayout,
    CodeIntelligenceService,
    CodeOperation,
    CodeOperationLocation,
    CodeOperationRequest,
    CodeOperationResult,
    CodeOperationStatus,
    InternalCodeIndexMetadata,
)
from openviking.codeint import service as codeint_service_module
from openviking.codeint.providers import (
    ProviderCodeEdge,
    ProviderCodeLocation,
    ProviderCodeNode,
    ProviderQueryOperation,
    ProviderQueryRequest,
    ProviderQueryResult,
)
from openviking.telemetry.context import bind_telemetry
from openviking.telemetry.operation import OperationTelemetry

CHECKED_AT = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
UNSAFE_DIAGNOSTIC = (
    "Traceback: /home/adams/work/OpenViking/src/main.py failed; "
    "STDERR={\"native\":\"/tmp/openviking-upload/source.zip\"}; "
    "index=/var/lib/openviking/code_indexes/acct/resource/active/workspace/.codegraph; "
    "encoded=%252Ecodegraph%252Factive%252Fworkspace"
)
UNSAFE_PROVIDER_VERSION = "sk-live-SECRET123"
UNSAFE_SCHEMA_VERSION = "TOKEN-ABC"
UNSAFE_CAPABILITY = "SECRET_CAP"
UNSAFE_UPPER_MARKER_CAPABILITY = "X.CODEGRAPH"


class FakeProvider:
    def __init__(self, results: dict[CodeOperation, ProviderQueryResult] | None = None) -> None:
        self.results = dict(results or {})
        self.calls: list[tuple[str, ProviderQueryRequest]] = []

    def _result(self, method_name: str, request: ProviderQueryRequest) -> ProviderQueryResult:
        operation = CodeOperation(method_name)
        self.calls.append((method_name, request))
        return self.results.get(
            operation,
            ProviderQueryResult(
                operation=ProviderQueryOperation(method_name),
                status=CodeIndexStatus.READY,
                checked_at=CHECKED_AT,
            ),
        )

    def symbols(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        return self._result("symbols", request)

    def definition(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        return self._result("definition", request)

    def callers(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        return self._result("callers", request)

    def callees(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        return self._result("callees", request)

    def impact(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        return self._result("impact", request)


def _ready_index(tmp_path: Path) -> tuple[CodeIndexService, CodeIndexWorkspaceLayout]:
    index_service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = index_service.create_workspace_layout("viking://resources/demo", account_id="acct")
    layout.active_workspace.mkdir(parents=True, exist_ok=True)
    (layout.active_workspace / ".codegraph").mkdir()
    lock = index_service.acquire_build_lock(layout, blocking=False)
    try:
        index_service.write_metadata_atomic(
            layout,
            InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=CodeIndexStatus.READY,
                provider_version="1.2.0",
                schema_version="24",
                capabilities=["symbols", "definition", "callers", "callees", "impact"],
                source_fingerprint="sha256:source",
                checked_at=CHECKED_AT,
                workspace_path=str(layout.active_workspace),
                index_path=str(layout.active_workspace / ".codegraph"),
            ),
            lock=lock,
        )
    finally:
        lock.release()
    return index_service, layout


def _write_status(
    index_service: CodeIndexService,
    layout: CodeIndexWorkspaceLayout,
    status: CodeIndexStatus,
) -> None:
    lock = index_service.acquire_build_lock(layout, blocking=False)
    try:
        index_service.write_metadata_atomic(
            layout,
            InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=status,
                provider_version=UNSAFE_PROVIDER_VERSION,
                schema_version=UNSAFE_SCHEMA_VERSION,
                capabilities=["symbols", UNSAFE_CAPABILITY, UNSAFE_UPPER_MARKER_CAPABILITY],
                checked_at=CHECKED_AT,
                last_error=CodeIndexLastError(
                    code="provider_query_failed",
                    summary=UNSAFE_DIAGNOSTIC,
                    occurred_at=CHECKED_AT,
                ),
            ),
            lock=lock,
        )
    finally:
        lock.release()


def _service_request(
    operation: CodeOperation,
    layout: CodeIndexWorkspaceLayout,
    **kwargs: object,
) -> CodeOperationRequest:
    return CodeOperationRequest(
        operation=operation,
        resource_uri=layout.resource_uri,
        account_id=layout.account_id,
        **kwargs,
    )


def _write_workspace_file(
    layout: CodeIndexWorkspaceLayout,
    relative_path: str,
    content: str = "pass\n",
) -> Path:
    path = layout.active_workspace / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _provider_result(operation: CodeOperation, **kwargs: object) -> ProviderQueryResult:
    return ProviderQueryResult(
        operation=ProviderQueryOperation(operation.value),
        status=CodeIndexStatus.READY,
        checked_at=CHECKED_AT,
        **kwargs,
    )


def _assert_no_unsafe_strings(value: object, tmp_path: Path) -> None:
    dumped = str(value)
    folded = dumped.casefold()
    for unsafe in [
        str(tmp_path),
        "/home/adams",
        "/tmp/openviking-upload",
        "/var/lib/openviking",
        "/opt/source-checkout",
        "/workspace/source-checkout",
        "/workspaces/source-checkout",
        "active/workspace",
        ".codegraph",
        "metadata.json",
        "build.lock",
        "stdout",
        "stderr",
        "Traceback",
    ]:
        assert unsafe not in dumped
    for unsafe in [
        "sk-live",
        "secret",
        "token",
        "password",
        "bearer",
        "api_key",
        "api-key",
        "x.codegraph",
        "%2ecodegraph",
        "active/workspace",
        ".codegraph",
        "traceback",
        "stdout",
        "stderr",
    ]:
        assert unsafe not in folded


def _query_fallback_records(caplog: pytest.LogCaptureFixture):
    return [
        record
        for record in caplog.records
        if getattr(record, "event", None) == "code_intelligence_query_fallback"
    ]


def _assert_query_fallback_record_is_safe(record, *, tmp_path: Path, reason: str) -> None:
    assert record.operation in {operation.value for operation in CodeOperation}
    assert record.resource_uri == "viking://resources/demo"
    assert record.account_id == "acct"
    assert record.provider == "codegraph"
    assert record.index_status in {status.value for status in CodeIndexStatus}
    assert record.fallback["mode"] == "openviking_search_read"
    assert record.fallback["reason"] == reason
    assert record.telemetry_id.startswith("tm_")
    selected = {
        "message": record.getMessage(),
        "event": getattr(record, "event", None),
        "operation": getattr(record, "operation", None),
        "resource_uri": getattr(record, "resource_uri", None),
        "account_id": getattr(record, "account_id", None),
        "provider": getattr(record, "provider", None),
        "provider_version": getattr(record, "provider_version", None),
        "schema_version": getattr(record, "schema_version", None),
        "index_status": getattr(record, "index_status", None),
        "fallback": getattr(record, "fallback", None),
        "error_code": getattr(record, "error_code", None),
        "error_summary": getattr(record, "error_summary", None),
        "telemetry_id": getattr(record, "telemetry_id", None),
        "request_id": getattr(record, "request_id", None),
    }
    _assert_no_unsafe_strings(selected, tmp_path)


@pytest.fixture
def codeint_warning_caplog(caplog: pytest.LogCaptureFixture):
    caplog.set_level("WARNING", logger=codeint_service_module.logger.name)
    codeint_service_module.logger.addHandler(caplog.handler)
    try:
        yield caplog
    finally:
        codeint_service_module.logger.removeHandler(caplog.handler)


def test_service_dtos_are_strict_and_do_not_expose_raw_provider_fields():
    with pytest.raises(ValidationError, match="unexpected"):
        CodeOperationRequest.model_validate(
            {
                "operation": "symbols",
                "resource_uri": "viking://resources/demo",
                "unexpected": True,
            }
        )
    with pytest.raises(ValidationError, match="raw"):
        CodeOperationResult.model_validate(
            {
                "operation": "symbols",
                "provider": "codegraph",
                "resource_uri": "viking://resources/demo",
                "index_status": "ready",
                "status": "ok",
                "raw": {"stdout": "native"},
            }
        )

    assert set(CodeOperation) == {
        CodeOperation.SYMBOLS,
        CodeOperation.DEFINITION,
        CodeOperation.CALLERS,
        CodeOperation.CALLEES,
        CodeOperation.IMPACT,
    }
    assert CodeOperationStatus.FALLBACK.value == "fallback"
    assert "internal_path" not in CodeOperationLocation.model_fields
    safe_location = CodeOperationLocation(
        uri="viking://resources/demo/src/demo.py",
        relative_path="src/demo.py",
        line_start=1,
        line_end=1,
    )
    assert safe_location.external_user_safe is True


@pytest.mark.parametrize(
    ("operation", "request_kwargs"),
    [
        (CodeOperation.SYMBOLS, {"query": "CodeIntelligenceService", "kind": "class", "limit": 5}),
        (CodeOperation.DEFINITION, {"symbol": "CodeIntelligenceService"}),
        (CodeOperation.CALLERS, {"symbol": "CodeIntelligenceService", "limit": 3}),
        (CodeOperation.CALLEES, {"symbol": "CodeIntelligenceService", "limit": 4}),
        (CodeOperation.IMPACT, {"symbol": "CodeIntelligenceService", "depth": 2}),
    ],
)
def test_ready_operations_call_one_matching_provider_method_and_map_dtos(
    tmp_path: Path,
    operation: CodeOperation,
    request_kwargs: dict[str, object],
):
    index_service, layout = _ready_index(tmp_path)
    _write_workspace_file(layout, "openviking/codeint/service.py")
    _write_workspace_file(layout, "tests/demo.py")
    provider_result = _provider_result(
        operation,
        nodes=[
            ProviderCodeNode(
                name="tests.demo",
                qualified_name="tests.demo",
                kind="function",
                language="python",
                location=ProviderCodeLocation(
                    internal_path="tests/demo.py",
                    line_start=1,
                    line_end=3,
                ),
                snippet="def demo(): ...",
                score=0.88,
            ),
            ProviderCodeNode(
                name="CodeIntelligenceService",
                qualified_name="openviking.codeint.service.CodeIntelligenceService",
                kind="class",
                language="python",
                location=ProviderCodeLocation(
                    internal_path="openviking/codeint/service.py",
                    line_start=42,
                    line_end=80,
                ),
                snippet="class CodeIntelligenceService:",
                score=0.98,
            )
        ],
        edges=[
            ProviderCodeEdge(
                source_qualified_name="tests.demo",
                target_qualified_name="openviking.codeint.service.CodeIntelligenceService",
                relationship="calls",
            )
        ],
        filtered_count=7,
        node_count=2,
        edge_count=1,
        provider_metadata={"depth": 2, "schema": "stable"},
    )
    provider = FakeProvider({operation: provider_result})
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(
        _service_request(
            operation,
            layout,
            include_snippets=False,
            **request_kwargs,
        )
    )

    assert len(provider.calls) == 1
    assert provider.calls[0][0] == operation.value
    provider_request = provider.calls[0][1]
    assert provider_request.code_index_root == index_service.code_index_root
    assert provider_request.workspace_path == layout.active_workspace
    assert provider_request.include_snippets is False
    for key, value in request_kwargs.items():
        assert getattr(provider_request, key) == value
    assert result.operation is operation
    assert result.index_status is CodeIndexStatus.READY
    assert result.status is CodeOperationStatus.OK
    assert result.resource_uri == layout.resource_uri
    assert result.node_count == 2
    assert result.edge_count == 1
    assert result.filtered_count == 7
    assert result.checked_at == CHECKED_AT
    assert result.provider_metadata == {"depth": 2, "schema": "stable"}
    assert result.last_error is None
    assert result.readiness is None
    assert result.nodes[0].location is not None
    assert result.nodes[0].location.uri == "viking://resources/demo/tests/demo.py"
    assert result.nodes[0].location.relative_path == "tests/demo.py"
    assert result.nodes[0].location.external_user_safe is True
    assert result.nodes[1].location is not None
    assert result.nodes[1].location.uri == (
        "viking://resources/demo/openviking/codeint/service.py"
    )
    assert result.nodes[1].location.relative_path == "openviking/codeint/service.py"
    assert result.edges[0].relationship == "calls"
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (CodeIndexStatus.MISSING, "code_index_missing"),
        (CodeIndexStatus.BUILDING, "code_index_building"),
        (CodeIndexStatus.STALE, "code_index_stale"),
        (CodeIndexStatus.FAILED, "code_index_failed"),
        (CodeIndexStatus.INCOMPATIBLE, "provider_incompatible"),
    ],
)
@pytest.mark.parametrize(
    ("operation", "request_kwargs"),
    [
        (CodeOperation.SYMBOLS, {"query": "Demo"}),
        (CodeOperation.DEFINITION, {"symbol": "Demo"}),
        (CodeOperation.CALLERS, {"symbol": "Demo"}),
        (CodeOperation.CALLEES, {"symbol": "Demo"}),
        (CodeOperation.IMPACT, {"symbol": "Demo"}),
    ],
)
def test_non_ready_statuses_return_operation_fallback_without_provider_call(
    tmp_path: Path,
    codeint_warning_caplog: pytest.LogCaptureFixture,
    status: CodeIndexStatus,
    reason: str,
    operation: CodeOperation,
    request_kwargs: dict[str, object],
):
    index_service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = index_service.create_workspace_layout("viking://resources/demo", account_id="acct")
    if status is not CodeIndexStatus.MISSING:
        _write_status(index_service, layout, status)
    before = layout.metadata_path.read_text(encoding="utf-8")
    provider = FakeProvider()
    service = CodeIntelligenceService(index_service=index_service, provider=provider)
    telemetry = OperationTelemetry(operation="code_intelligence.query", enabled=True)

    with bind_telemetry(telemetry):
        result = service.query(_service_request(operation, layout, **request_kwargs))

    assert provider.calls == []
    assert result.operation is operation
    assert result.status is CodeOperationStatus.FALLBACK
    assert result.index_status is status
    assert result.nodes == []
    assert result.edges == []
    assert result.node_count == 0
    assert result.edge_count == 0
    assert result.fallback == CodeIndexFallback(
        mode="openviking_search_read",
        reason=reason,
        operation=operation.value,
    )
    assert result.warnings == [
        "Code graph intelligence is unavailable for this resource; "
        "OpenViking search/read fallback is available."
    ]
    assert result.readiness is not None
    assert result.readiness.provider_version is None
    assert result.readiness.schema_version is None
    expected_capabilities = ["symbols"] if status in {
        CodeIndexStatus.STALE,
        CodeIndexStatus.FAILED,
        CodeIndexStatus.INCOMPATIBLE,
    } else []
    assert result.readiness.capabilities == expected_capabilities
    assert result.readiness.fallback is not None
    assert result.readiness.fallback.reason == reason
    assert result.readiness.fallback.operation == operation.value
    assert layout.metadata_path.read_text(encoding="utf-8") == before
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)
    records = _query_fallback_records(codeint_warning_caplog)
    assert len(records) == 1
    _assert_query_fallback_record_is_safe(records[0], tmp_path=tmp_path, reason=reason)
    assert records[0].provider_version is None
    assert records[0].schema_version is None
    summary = telemetry.finish().summary
    assert summary["code_intelligence"]["events"]["code_intelligence_query_fallback"] == 1
    assert summary["code_intelligence"]["statuses"][status.value] == 1
    assert summary["code_intelligence"]["reasons"][reason] == 1
    assert summary["code_intelligence"]["operations"][operation.value] == 1
    assert summary["code_intelligence"]["providers"]["codegraph"] == 1
    _assert_no_unsafe_strings(summary, tmp_path)


@pytest.mark.parametrize(
    ("operation", "request_kwargs", "provider_operation"),
    [
        (CodeOperation.SYMBOLS, {"query": "MissingSymbol"}, ProviderQueryOperation.SYMBOLS),
        (CodeOperation.DEFINITION, {"symbol": "MissingSymbol"}, ProviderQueryOperation.DEFINITION),
        (CodeOperation.CALLERS, {"symbol": "MissingSymbol"}, ProviderQueryOperation.CALLERS),
        (CodeOperation.CALLEES, {"symbol": "MissingSymbol"}, ProviderQueryOperation.CALLEES),
        (CodeOperation.IMPACT, {"symbol": "MissingSymbol"}, ProviderQueryOperation.IMPACT),
    ],
)
def test_provider_not_found_becomes_ok_empty_result(
    tmp_path: Path,
    codeint_warning_caplog: pytest.LogCaptureFixture,
    operation: CodeOperation,
    request_kwargs: dict[str, object],
    provider_operation: ProviderQueryOperation,
):
    index_service, layout = _ready_index(tmp_path)
    provider = FakeProvider(
        {
            operation: ProviderQueryResult(
                operation=provider_operation,
                status=CodeIndexStatus.FAILED,
                checked_at=CHECKED_AT,
                last_error=CodeIndexLastError(
                    code="provider_not_found",
                    summary=UNSAFE_DIAGNOSTIC,
                    occurred_at=CHECKED_AT,
                ),
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)
    telemetry = OperationTelemetry(operation="code_intelligence.query", enabled=True)

    with bind_telemetry(telemetry):
        result = service.query(_service_request(operation, layout, **request_kwargs))

    assert provider.calls and provider.calls[0][0] == operation.value
    assert result.status is CodeOperationStatus.OK
    assert result.index_status is CodeIndexStatus.READY
    assert result.nodes == []
    assert result.edges == []
    assert result.node_count == 0
    assert result.edge_count == 0
    assert result.last_error is None
    assert result.fallback is None
    assert result.warnings == []
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)
    assert _query_fallback_records(codeint_warning_caplog) == []
    assert "code_intelligence" not in telemetry.finish().summary


@pytest.mark.parametrize(
    "provider_result",
    [
        ProviderQueryResult(
            operation=ProviderQueryOperation.CALLERS,
            status=CodeIndexStatus.FAILED,
            checked_at=CHECKED_AT,
            last_error=CodeIndexLastError(
                code="provider_query_failed",
                summary=UNSAFE_DIAGNOSTIC,
                occurred_at=CHECKED_AT,
            ),
            provider_metadata={"raw_path": "/var/lib/openviking/code_indexes/demo/.codegraph"},
        ),
        ProviderQueryResult(
            operation=ProviderQueryOperation.CALLERS,
            status=CodeIndexStatus.INCOMPATIBLE,
            checked_at=CHECKED_AT,
            provider_metadata={
                "schema": "stable",
                "stderr": "Traceback: /home/adams/work/OpenViking",
            },
        ),
    ],
)
def test_provider_query_error_is_fallback_sanitized_and_does_not_mutate_metadata(
    tmp_path: Path,
    codeint_warning_caplog: pytest.LogCaptureFixture,
    provider_result: ProviderQueryResult,
):
    index_service, layout = _ready_index(tmp_path)
    before = index_service.read_metadata(layout).model_dump(mode="json")
    operation = CodeOperation.CALLERS
    provider = FakeProvider({operation: provider_result})
    service = CodeIntelligenceService(index_service=index_service, provider=provider)
    telemetry = OperationTelemetry(operation="code_intelligence.query", enabled=True)

    with bind_telemetry(telemetry):
        result = service.query(_service_request(operation, layout, symbol="Demo"))

    assert provider.calls and provider.calls[0][0] == "callers"
    assert result.status is CodeOperationStatus.FALLBACK
    assert result.index_status is CodeIndexStatus.READY
    assert result.nodes == []
    assert result.edges == []
    assert result.node_count == 0
    assert result.edge_count == 0
    assert result.fallback == CodeIndexFallback(
        mode="openviking_search_read",
        reason="provider_query_failed",
        operation="callers",
    )
    assert result.warnings == [
        "Code graph intelligence is unavailable for this resource; "
        "OpenViking search/read fallback is available."
    ]
    assert result.last_error is not None
    assert result.last_error.code == "provider_query_failed"
    assert result.last_error.summary == (
        "Code graph intelligence is unavailable for this resource; "
        "OpenViking search/read remain available."
    )
    assert result.provider_metadata == (
        {"schema": "stable"} if provider_result.provider_metadata.get("schema") else {}
    )
    assert index_service.read_metadata(layout).model_dump(mode="json") == before
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)
    records = _query_fallback_records(codeint_warning_caplog)
    assert len(records) == 1
    _assert_query_fallback_record_is_safe(
        records[0],
        tmp_path=tmp_path,
        reason="provider_query_failed",
    )
    assert records[0].error_code == "provider_query_failed"
    summary = telemetry.finish().summary
    assert summary["code_intelligence"]["events"]["code_intelligence_query_fallback"] == 1
    assert summary["code_intelligence"]["statuses"]["ready"] == 1
    assert summary["code_intelligence"]["reasons"]["provider_query_failed"] == 1
    assert summary["code_intelligence"]["operations"]["callers"] == 1
    assert summary["code_intelligence"]["providers"]["codegraph"] == 1
    _assert_no_unsafe_strings(summary, tmp_path)


@pytest.mark.parametrize(
    "resource_uri",
    [
        "resources/demo",
        "viking://resources/demo?x=/home/adams",
        "viking://resources/demo#frag",
        "viking://resources/demo%2Fsecret",
        "viking://resources/../demo",
        "viking://user/alice/resources/demo",
    ],
)
def test_invalid_resource_uri_rejected_before_provider_call(tmp_path: Path, resource_uri: str):
    index_service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    provider = FakeProvider()
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    with pytest.raises(ValueError, match="invalid code intelligence resource URI") as exc_info:
        service.query(
            CodeOperationRequest(
                operation=CodeOperation.SYMBOLS,
                resource_uri=resource_uri,
                query="Demo",
            )
        )

    assert provider.calls == []
    assert resource_uri not in str(exc_info.value)


def test_long_resource_uri_rejected_before_provider_call_even_with_no_nodes(tmp_path: Path):
    index_service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    provider = FakeProvider()
    service = CodeIntelligenceService(index_service=index_service, provider=provider)
    resource_uri = "viking://resources/" + ("a" * 30050)

    with pytest.raises(ValueError, match="invalid code intelligence resource URI") as exc_info:
        service.query(
            CodeOperationRequest(
                operation=CodeOperation.SYMBOLS,
                resource_uri=resource_uri,
                query="Demo",
            )
        )

    assert provider.calls == []
    assert resource_uri not in str(exc_info.value)


def test_service_filters_unmappable_nodes_and_edges_without_raw_paths(tmp_path: Path):
    index_service, layout = _ready_index(tmp_path)
    _write_workspace_file(layout, "src/safe.py")
    provider = FakeProvider(
        {
            CodeOperation.CALLERS: _provider_result(
                CodeOperation.CALLERS,
                nodes=[
                    ProviderCodeNode(
                        name="safe",
                        qualified_name="demo.safe",
                        location=ProviderCodeLocation(
                            internal_path="src/safe.py",
                            line_start=1,
                            line_end=2,
                        ),
                    ),
                    ProviderCodeNode(
                        name="secret",
                        qualified_name="demo.secret",
                        location=ProviderCodeLocation(
                            internal_path="/home/adams/project/secret.py",
                            line_start=1,
                            line_end=2,
                        ),
                    ),
                    ProviderCodeNode(
                        name="index",
                        qualified_name="demo.index",
                        location=ProviderCodeLocation(
                            internal_path=".codegraph/index.json",
                            line_start=1,
                            line_end=2,
                        ),
                    ),
                ],
                edges=[
                    ProviderCodeEdge(
                        source_qualified_name="demo.safe",
                        target_qualified_name="demo.safe",
                        relationship="calls",
                    ),
                    ProviderCodeEdge(
                        source_qualified_name="demo.safe",
                        target_qualified_name="demo.secret",
                        relationship="calls",
                    ),
                ],
                filtered_count=3,
                provider_metadata={
                    "schema": "stable",
                    "raw_path": str(layout.active_workspace / ".codegraph"),
                },
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(_service_request(CodeOperation.CALLERS, layout, symbol="safe"))

    assert [node.qualified_name for node in result.nodes] == ["demo.safe"]
    assert result.node_count == 1
    assert result.edge_count == 1
    assert result.filtered_count == 6
    assert result.edges[0].source_qualified_name == "demo.safe"
    assert result.edges[0].target_qualified_name == "demo.safe"
    assert result.edges[0].relationship == "calls"
    assert result.provider_metadata["schema"] == "stable"
    assert "raw_path" not in result.provider_metadata
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)


def test_service_filters_provider_controlled_node_scalars_without_raw_paths(tmp_path: Path):
    index_service, layout = _ready_index(tmp_path)
    _write_workspace_file(layout, "src/safe.py")
    provider = FakeProvider(
        {
            CodeOperation.SYMBOLS: _provider_result(
                CodeOperation.SYMBOLS,
                nodes=[
                    ProviderCodeNode(
                        name="safe",
                        qualified_name="demo.safe",
                        kind="function",
                        language="python",
                        location=ProviderCodeLocation(
                            internal_path="src/safe.py",
                            line_start=1,
                            line_end=2,
                        ),
                    ),
                    ProviderCodeNode(
                        name="/home/adams/project/secret.py",
                        qualified_name="demo.unsafe_name",
                        kind="function",
                        language="python",
                        location=ProviderCodeLocation(
                            internal_path="src/safe.py",
                            line_start=1,
                            line_end=2,
                        ),
                    ),
                    ProviderCodeNode(
                        name="unsafe_qualified",
                        qualified_name="%2Fhome%2Fadams%2FOpenViking%2Fsrc.py",
                        kind="function",
                        language="python",
                        location=ProviderCodeLocation(
                            internal_path="src/safe.py",
                            line_start=1,
                            line_end=2,
                        ),
                    ),
                    ProviderCodeNode(
                        name="unsafe_kind",
                        qualified_name="demo.unsafe_kind",
                        kind="active%2Fworkspace",
                        language="python",
                        location=ProviderCodeLocation(
                            internal_path="src/safe.py",
                            line_start=1,
                            line_end=2,
                        ),
                    ),
                ],
                edges=[
                    ProviderCodeEdge(
                        source_qualified_name="demo.safe",
                        target_qualified_name="demo.safe",
                        relationship="calls",
                    ),
                    ProviderCodeEdge(
                        source_qualified_name="demo.safe",
                        target_qualified_name="demo.unsafe_name",
                        relationship="calls",
                    ),
                    ProviderCodeEdge(
                        source_qualified_name="%2Fhome%2Fadams%2FOpenViking%2Fsrc.py",
                        target_qualified_name="demo.safe",
                        relationship="calls",
                    ),
                    ProviderCodeEdge(
                        source_qualified_name="demo.unsafe_kind",
                        target_qualified_name="demo.safe",
                        relationship="calls",
                    ),
                ],
                filtered_count=1,
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(_service_request(CodeOperation.SYMBOLS, layout, query="safe"))

    assert [node.qualified_name for node in result.nodes] == ["demo.safe"]
    assert result.node_count == 1
    assert result.edge_count == 1
    assert result.filtered_count == 7
    assert result.edges[0].relationship == "calls"
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)


def test_service_rejects_provider_controlled_edge_relationship_paths(tmp_path: Path):
    index_service, layout = _ready_index(tmp_path)
    _write_workspace_file(layout, "src/source.py")
    _write_workspace_file(layout, "src/target.py")
    provider = FakeProvider(
        {
            CodeOperation.CALLERS: _provider_result(
                CodeOperation.CALLERS,
                nodes=[
                    ProviderCodeNode(
                        name="source",
                        qualified_name="demo.source",
                        location=ProviderCodeLocation(
                            internal_path="src/source.py",
                            line_start=1,
                            line_end=1,
                        ),
                    ),
                    ProviderCodeNode(
                        name="target",
                        qualified_name="demo.target",
                        location=ProviderCodeLocation(
                            internal_path="src/target.py",
                            line_start=1,
                            line_end=1,
                        ),
                    ),
                ],
                edges=[
                    ProviderCodeEdge(
                        source_qualified_name="demo.source",
                        target_qualified_name="demo.target",
                        relationship="%2Fhome%2Fadams%2FOpenViking%2Fedge.py",
                    )
                ],
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(_service_request(CodeOperation.CALLERS, layout, symbol="source"))

    assert result.node_count == 2
    assert result.edge_count == 0
    assert result.filtered_count == 1
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)


def test_service_filters_nodes_with_unsafe_provider_snippets_and_edges(tmp_path: Path):
    index_service, layout = _ready_index(tmp_path)
    _write_workspace_file(layout, "src/safe.py")
    _write_workspace_file(layout, "src/leaky.py")
    provider = FakeProvider(
        {
            CodeOperation.CALLERS: _provider_result(
                CodeOperation.CALLERS,
                nodes=[
                    ProviderCodeNode(
                        name="safe",
                        qualified_name="demo.safe",
                        location=ProviderCodeLocation(
                            internal_path="src/safe.py",
                            line_start=1,
                            line_end=1,
                        ),
                        snippet="def safe():\n    return 1",
                    ),
                    ProviderCodeNode(
                        name="encoded_leak",
                        qualified_name="demo.encoded_leak",
                        location=ProviderCodeLocation(
                            internal_path="src/leaky.py",
                            line_start=1,
                            line_end=1,
                        ),
                        snippet="print('%252Fhome%252Fadams%252FOpenViking%252Fsecret.py')",
                    ),
                    ProviderCodeNode(
                        name="marker_leak",
                        qualified_name="demo.marker_leak",
                        location=ProviderCodeLocation(
                            internal_path="src/leaky.py",
                            line_start=2,
                            line_end=2,
                        ),
                        snippet="INDEX = 'active/workspace/.codegraph/index.json'",
                    ),
                ],
                edges=[
                    ProviderCodeEdge(
                        source_qualified_name="demo.safe",
                        target_qualified_name="demo.safe",
                        relationship="calls",
                    ),
                    ProviderCodeEdge(
                        source_qualified_name="demo.safe",
                        target_qualified_name="demo.encoded_leak",
                        relationship="calls",
                    ),
                    ProviderCodeEdge(
                        source_qualified_name="demo.marker_leak",
                        target_qualified_name="demo.safe",
                        relationship="calls",
                    ),
                ],
                filtered_count=1,
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(_service_request(CodeOperation.CALLERS, layout, symbol="safe"))

    assert provider.calls and provider.calls[0][0] == "callers"
    assert [node.qualified_name for node in result.nodes] == ["demo.safe"]
    assert result.nodes[0].snippet == "def safe():\n    return 1"
    assert result.node_count == 1
    assert result.edge_count == 1
    assert result.filtered_count == 5
    assert result.edges[0].source_qualified_name == "demo.safe"
    assert result.edges[0].target_qualified_name == "demo.safe"
    dumped = result.model_dump(mode="json", exclude_none=True)
    assert "%252Fhome" not in str(dumped)
    _assert_no_unsafe_strings(dumped, tmp_path)


def test_service_filters_snippets_with_source_checkout_absolute_paths(tmp_path: Path):
    index_service, layout = _ready_index(tmp_path)
    _write_workspace_file(layout, "src/safe.py")
    _write_workspace_file(layout, "src/leaky.py")
    provider = FakeProvider(
        {
            CodeOperation.CALLEES: _provider_result(
                CodeOperation.CALLEES,
                nodes=[
                    ProviderCodeNode(
                        name="safe",
                        qualified_name="demo.safe",
                        location=ProviderCodeLocation(
                            internal_path="src/safe.py",
                            line_start=1,
                            line_end=1,
                        ),
                        snippet="def safe():\n    return 1",
                    ),
                    ProviderCodeNode(
                        name="opt_checkout",
                        qualified_name="demo.opt_checkout",
                        location=ProviderCodeLocation(
                            internal_path="src/leaky.py",
                            line_start=1,
                            line_end=1,
                        ),
                        snippet="print('/opt/source-checkout/src/safe.py')",
                    ),
                    ProviderCodeNode(
                        name="workspace_checkout",
                        qualified_name="demo.workspace_checkout",
                        location=ProviderCodeLocation(
                            internal_path="src/leaky.py",
                            line_start=2,
                            line_end=2,
                        ),
                        snippet=(
                            "`%252Fworkspace%252Fsource-checkout%252Fsrc%252Fsafe.py`"
                        ),
                    ),
                ],
                edges=[
                    ProviderCodeEdge(
                        source_qualified_name="demo.safe",
                        target_qualified_name="demo.safe",
                        relationship="calls",
                    ),
                    ProviderCodeEdge(
                        source_qualified_name="demo.safe",
                        target_qualified_name="demo.opt_checkout",
                        relationship="calls",
                    ),
                    ProviderCodeEdge(
                        source_qualified_name="demo.workspace_checkout",
                        target_qualified_name="demo.safe",
                        relationship="calls",
                    ),
                ],
                filtered_count=1,
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(_service_request(CodeOperation.CALLEES, layout, symbol="safe"))

    assert provider.calls and provider.calls[0][0] == "callees"
    assert [node.qualified_name for node in result.nodes] == ["demo.safe"]
    assert result.node_count == 1
    assert result.edge_count == 1
    assert result.filtered_count == 5
    dumped = result.model_dump(mode="json", exclude_none=True)
    assert "/opt/source-checkout" not in str(dumped)
    assert "%252Fworkspace" not in str(dumped)
    _assert_no_unsafe_strings(dumped, tmp_path)


def test_provider_metadata_sanitizer_rejects_encoded_paths_and_raw_keys(tmp_path: Path):
    index_service, layout = _ready_index(tmp_path)
    provider = FakeProvider(
        {
            CodeOperation.SYMBOLS: _provider_result(
                CodeOperation.SYMBOLS,
                provider_metadata={
                    "depth": 2,
                    "schema": "stable",
                    "raw_path": "%252Fhome%252Fadams%252FOpenViking%252Fsrc.py",
                    "stdout": "ok",
                    "command": "codegraph query",
                    "workspace": "active%2Fworkspace",
                    "safe_label": "provider-native",
                },
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(_service_request(CodeOperation.SYMBOLS, layout, query="safe"))

    assert result.provider_metadata == {"depth": 2, "schema": "stable"}
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)


def test_service_enforces_snippet_budget_and_accumulates_filtered_count(tmp_path: Path):
    index_service, layout = _ready_index(tmp_path)
    _write_workspace_file(layout, "src/demo.py")
    snippet = "\n".join(f"line {index}" for index in range(130))
    provider = FakeProvider(
        {
            CodeOperation.DEFINITION: _provider_result(
                CodeOperation.DEFINITION,
                nodes=[
                    ProviderCodeNode(
                        name="demo",
                        qualified_name="demo.demo",
                        location=ProviderCodeLocation(
                            internal_path="src/demo.py",
                            line_start=1,
                            line_end=130,
                        ),
                        snippet=snippet,
                    )
                ],
                filtered_count=2,
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(_service_request(CodeOperation.DEFINITION, layout, symbol="demo"))

    assert result.nodes[0].snippet is not None
    assert len(result.nodes[0].snippet.splitlines()) == 120
    assert "line 120" not in result.nodes[0].snippet
    assert result.filtered_count == 3
    assert result.provider_metadata["snippet_truncated_count"] == 1


def test_service_enforces_call_chain_and_impact_node_budgets(tmp_path: Path):
    index_service, layout = _ready_index(tmp_path)
    caller_nodes: list[ProviderCodeNode] = []
    impact_nodes: list[ProviderCodeNode] = []
    caller_edges: list[ProviderCodeEdge] = []
    for index in range(35):
        rel = f"callers/node_{index}.py"
        _write_workspace_file(layout, rel)
        caller_nodes.append(
            ProviderCodeNode(
                name=f"caller_{index}",
                qualified_name=f"demo.caller_{index}",
                location=ProviderCodeLocation(internal_path=rel, line_start=1, line_end=1),
            )
        )
        if index:
            caller_edges.append(
                ProviderCodeEdge(
                    source_qualified_name=f"demo.caller_{index - 1}",
                    target_qualified_name=f"demo.caller_{index}",
                    relationship="calls",
                )
            )
    for index in range(55):
        rel = f"impact/node_{index}.py"
        _write_workspace_file(layout, rel)
        impact_nodes.append(
            ProviderCodeNode(
                name=f"impact_{index}",
                qualified_name=f"demo.impact_{index}",
                location=ProviderCodeLocation(internal_path=rel, line_start=1, line_end=1),
            )
        )
    provider = FakeProvider(
        {
            CodeOperation.CALLERS: _provider_result(
                CodeOperation.CALLERS,
                nodes=caller_nodes,
                edges=caller_edges,
            ),
            CodeOperation.IMPACT: _provider_result(
                CodeOperation.IMPACT,
                nodes=impact_nodes,
            ),
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    callers = service.query(_service_request(CodeOperation.CALLERS, layout, symbol="demo"))
    impact = service.query(_service_request(CodeOperation.IMPACT, layout, symbol="demo"))

    assert callers.node_count == 30
    assert callers.edge_count == 29
    assert callers.filtered_count == 10
    assert callers.provider_metadata["node_budget_truncated_count"] == 5
    assert impact.node_count == 50
    assert impact.filtered_count == 5
    assert impact.provider_metadata["node_budget_truncated_count"] == 5


def test_service_enforces_serialized_result_character_budget(tmp_path: Path):
    import json

    index_service, layout = _ready_index(tmp_path)
    nodes: list[ProviderCodeNode] = []
    oversized_snippet = "\n".join("x" * 500 for _ in range(120))
    for index in range(10):
        rel = f"large/node_{index}.py"
        _write_workspace_file(layout, rel)
        nodes.append(
            ProviderCodeNode(
                name=f"large_{index}",
                qualified_name=f"demo.large_{index}",
                location=ProviderCodeLocation(internal_path=rel, line_start=1, line_end=120),
                snippet=oversized_snippet,
            )
        )
    provider = FakeProvider(
        {
            CodeOperation.SYMBOLS: _provider_result(
                CodeOperation.SYMBOLS,
                nodes=nodes,
            )
        }
    )
    service = CodeIntelligenceService(index_service=index_service, provider=provider)

    result = service.query(_service_request(CodeOperation.SYMBOLS, layout, query="large"))
    dumped = json.dumps(result.model_dump(mode="json", exclude_none=True), ensure_ascii=False)

    assert len(dumped) <= 30000
    assert result.filtered_count is not None
    assert result.filtered_count > 0
    assert result.provider_metadata["result_char_budget_truncated_count"] > 0
    _assert_no_unsafe_strings(result.model_dump(mode="json", exclude_none=True), tmp_path)
