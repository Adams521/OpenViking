# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace
from typing import Any

import pytest

from openviking.codeint import (
    CodeIndexBuildLifecycle,
    CodeIndexLastError,
    CodeIndexService,
    CodeIndexStatus,
    ExternalCodeIndexStatus,
    ResourceSnapshotBuilder,
)
from openviking.codeint.providers import ProviderBuildRequest, ProviderBuildResult
from openviking.server.identity import RequestContext, Role
from openviking.service import resource_service as resource_service_module
from openviking.service.resource_service import ResourceService
from openviking.telemetry.context import bind_telemetry
from openviking.telemetry.operation import OperationTelemetry
from openviking_cli.session.user_id import UserIdentifier

UNSAFE_DIAGNOSTIC = (
    "Traceback: /home/adams/work/OpenViking/src/main.py failed; "
    "STDERR={\"native\":\"/tmp/openviking-upload/source.zip\"}; "
    "workspace=/var/lib/openviking/code_indexes/acct/resource/active/workspace/.codegraph; "
    "encoded=%252Ecodegraph%252Factive%252Fworkspace"
)
UNSAFE_PROVIDER_VERSION = "sk-live-SECRET123"
UNSAFE_SCHEMA_VERSION = "TOKEN-ABC"
UNSAFE_CAPABILITY = "SECRET_CAP"
UNSAFE_UPPER_MARKER_CAPABILITY = "X.CODEGRAPH"


def _assert_sanitized(value: object) -> None:
    dumped = str(value)
    folded = dumped.casefold()
    for forbidden in [
        "/home/adams",
        "/tmp/openviking-upload",
        "/var/lib/openviking",
        "active/workspace",
        ".codegraph",
        "Traceback",
        "stderr",
        '{"native"',
    ]:
        assert forbidden not in dumped
    for forbidden in [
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
        assert forbidden not in folded


def _code_index_warning_records(caplog: pytest.LogCaptureFixture):
    return [
        record
        for record in caplog.records
        if getattr(record, "event", None) == "code_index_build_failed"
    ]


def _assert_warning_record_is_safe(record) -> None:
    assert record.resource_uri == "viking://resources/imported-root"
    assert record.account_id == "acct"
    assert record.provider == "codegraph"
    assert record.status in {"failed", "incompatible"}
    assert record.error_code
    assert record.error_summary
    assert hasattr(record, "telemetry_id")
    assert hasattr(record, "duration_ms")
    selected = {
        "message": record.getMessage(),
        "event": getattr(record, "event", None),
        "resource_uri": getattr(record, "resource_uri", None),
        "account_id": getattr(record, "account_id", None),
        "provider": getattr(record, "provider", None),
        "provider_version": getattr(record, "provider_version", None),
        "schema_version": getattr(record, "schema_version", None),
        "status": getattr(record, "status", None),
        "error_code": getattr(record, "error_code", None),
        "error_summary": getattr(record, "error_summary", None),
        "telemetry_id": getattr(record, "telemetry_id", None),
        "duration_ms": getattr(record, "duration_ms", None),
    }
    assert selected["provider_version"] is None
    assert selected["schema_version"] is None
    _assert_sanitized(selected)


class FakeResourceProcessor:
    def __init__(
        self,
        events: list[str],
        *,
        status: str = "success",
        result_extra: dict[str, Any] | None = None,
    ) -> None:
        self.events = events
        self.status = status
        self.result_extra = result_extra or {}
        self.calls: list[dict[str, Any]] = []

    async def process_resource(self, **kwargs) -> dict[str, Any]:
        self.events.append("process")
        self.calls.append(kwargs)
        if self.status == "error":
            return {"status": "error", "errors": ["parse failed"]}
        result = {
            "status": "success",
            "root_uri": kwargs.get("to") or "viking://resources/imported-root",
        }
        result.update(self.result_extra)
        return result


class FakeSkillProcessor:
    pass


class FakeVikingFS:
    pass


class FakeCodeIndexVikingFS:
    def __init__(self, resource_uri: str) -> None:
        self.resource_uri = resource_uri.rstrip("/")

    async def ls(
        self,
        uri: str,
        *,
        node_limit: int,
        show_all_hidden: bool,
        ctx: Any = None,
    ) -> list[dict[str, Any]]:
        del node_limit, show_all_hidden, ctx
        if uri.rstrip("/") == self.resource_uri:
            return [
                {
                    "name": "main.py",
                    "isDir": False,
                    "uri": f"{self.resource_uri}/main.py",
                }
            ]
        return []

    async def read_file_bytes(self, uri: str, *, ctx: Any = None) -> bytes:
        del ctx
        if uri == f"{self.resource_uri}/main.py":
            return b"print('ok')\n"
        raise FileNotFoundError(uri)


class FakeWaitTracker:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def register_request(self, telemetry_id: str) -> None:
        del telemetry_id

    async def wait_for_request(
        self,
        telemetry_id: str,
        *,
        timeout: float | None = None,
        poll_interval: float | None = None,
    ) -> None:
        del telemetry_id, timeout, poll_interval
        self.events.append("queue_wait")

    def build_queue_status(self, telemetry_id: str) -> dict[str, dict[str, Any]]:
        del telemetry_id
        return {}

    def cleanup(self, telemetry_id: str) -> None:
        del telemetry_id


class FakeTaskTracker:
    def __init__(self) -> None:
        self.created: list[dict[str, Any]] = []
        self.completed: list[dict[str, Any]] = []
        self.failed: list[str] = []

    async def create(self, kind: str, **kwargs) -> SimpleNamespace:
        self.created.append({"kind": kind, **kwargs})
        return SimpleNamespace(task_id=f"task-{len(self.created)}")

    async def update_stage(self, *args, **kwargs) -> None:
        del args, kwargs

    async def start(self, *args, **kwargs) -> None:
        del args, kwargs

    async def complete(self, task_id: str, result: dict[str, Any], **kwargs) -> None:
        del kwargs
        self.completed.append({"task_id": task_id, "result": result})

    async def fail(self, task_id: str, message: str, **kwargs) -> None:
        del kwargs
        self.failed.append(f"{task_id}: {message}")


class FakeLifecycle:
    def __init__(
        self,
        events: list[str],
        *,
        status: CodeIndexStatus = CodeIndexStatus.READY,
        last_error: CodeIndexLastError | None = None,
        warnings: list[str] | None = None,
        provider_version: str | None = "1.2.0",
        schema_version: str | None = "24",
        capabilities: list[str] | None = None,
        release_event: asyncio.Event | None = None,
    ) -> None:
        self.events = events
        self.status = status
        self.last_error = last_error
        self.warnings = warnings or []
        self.provider_version = provider_version
        self.schema_version = schema_version
        self.capabilities = capabilities or []
        self.release_event = release_event
        self.calls: list[dict[str, Any]] = []

    async def build_for_resource(
        self,
        resource_uri: str,
        *,
        ctx: RequestContext | None = None,
        account_id: str = "default",
        wait_for_terminal: bool = True,
        timeout: float | None = None,
    ) -> ExternalCodeIndexStatus:
        self.events.append("lifecycle")
        self.calls.append(
            {
                "resource_uri": resource_uri,
                "ctx": ctx,
                "account_id": account_id,
                "wait_for_terminal": wait_for_terminal,
                "timeout": timeout,
            }
        )
        if self.release_event is not None:
            await self.release_event.wait()
        return ExternalCodeIndexStatus(
            resource_uri=resource_uri,
            status=self.status,
            provider_version=self.provider_version,
            schema_version=self.schema_version,
            capabilities=list(self.capabilities),
            last_error=self.last_error,
            warnings=list(self.warnings),
        )


class BlockingProvider:
    def __init__(
        self,
        *,
        entered: threading.Event,
        release: threading.Event,
    ) -> None:
        self.entered = entered
        self.release = release
        self.requests: list[ProviderBuildRequest] = []

    def build(self, request: ProviderBuildRequest) -> ProviderBuildResult:
        self.requests.append(request)
        self.entered.set()
        self.release.wait()
        return ProviderBuildResult(status=CodeIndexStatus.FAILED, promotable=False)


@pytest.fixture
def request_context() -> RequestContext:
    return RequestContext(
        user=UserIdentifier("acct", "user"),
        role=Role.USER,
    )


@pytest.fixture
def resource_warning_caplog(caplog: pytest.LogCaptureFixture):
    caplog.set_level("WARNING", logger=resource_service_module.logger.name)
    resource_service_module.logger.addHandler(caplog.handler)
    try:
        yield caplog
    finally:
        resource_service_module.logger.removeHandler(caplog.handler)


@pytest.fixture
def service_setup(monkeypatch: pytest.MonkeyPatch):
    events: list[str] = []
    wait_tracker = FakeWaitTracker(events)
    task_tracker = FakeTaskTracker()

    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None)
    monkeypatch.setattr(resource_service_module, "get_request_wait_tracker", lambda: wait_tracker)
    monkeypatch.setattr(resource_service_module, "get_task_tracker", lambda: task_tracker)

    processor = FakeResourceProcessor(events, result_extra={"source_format": "repository"})
    lifecycle = FakeLifecycle(events)
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=processor,
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )
    return SimpleNamespace(
        events=events,
        processor=processor,
        lifecycle=lifecycle,
        task_tracker=task_tracker,
        service=service,
    )


async def test_disabled_code_intelligence_does_not_start_lifecycle_even_when_nested_wait_true(
    service_setup,
    request_context: RequestContext,
):
    result = await service_setup.service.add_resource(
        path="/repo",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": False, "build_on_add_resource": True, "wait": True},
    )

    assert result["status"] == "success"
    assert service_setup.lifecycle.calls == []
    assert "code_intelligence" not in result
    assert service_setup.events == ["process", "queue_wait"]


async def test_build_on_add_false_does_not_start_lifecycle_even_when_nested_wait_true(
    service_setup,
    request_context: RequestContext,
):
    result = await service_setup.service.add_resource(
        path="/repo",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": True, "build_on_add_resource": False, "wait": True},
    )

    assert result["status"] == "success"
    assert service_setup.lifecycle.calls == []
    assert "code_intelligence" not in result
    assert service_setup.events == ["process", "queue_wait"]


async def test_server_config_code_intelligence_default_runs_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    wait_tracker = FakeWaitTracker(events)
    lifecycle = FakeLifecycle(events)
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(resource_service_module, "get_request_wait_tracker", lambda: wait_tracker)
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(events, result_extra={"source_format": "repository"}),
        skill_processor=FakeSkillProcessor(),
        config=SimpleNamespace(
            code_intelligence={
                "enabled": True,
                "provider": "codegraph",
                "build_on_add_resource": True,
                "wait": True,
            }
        ),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="/repo",
        ctx=request_context,
        to="viking://resources/from-config",
        wait=True,
    )

    assert result["code_intelligence"]["status"] == "ready"
    assert lifecycle.calls[0]["resource_uri"] == "viking://resources/from-config"
    assert events == ["process", "queue_wait", "lifecycle"]


async def test_enabled_import_runs_lifecycle_after_successful_resource_processing(
    service_setup,
    request_context: RequestContext,
):
    result = await service_setup.service.add_resource(
        path="/repo",
        ctx=request_context,
        to="viking://resources/custom-root",
        wait=True,
        timeout=7.5,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": True},
    )

    assert result["code_intelligence"]["status"] == "ready"
    assert service_setup.lifecycle.calls == [
        {
            "resource_uri": "viking://resources/custom-root",
            "ctx": request_context,
            "account_id": "acct",
            "wait_for_terminal": True,
            "timeout": 7.5,
        }
    ]
    assert service_setup.events == ["process", "queue_wait", "lifecycle"]


async def test_explicit_code_index_supported_signal_runs_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    lifecycle = FakeLifecycle(events)
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(
        resource_service_module,
        "get_request_wait_tracker",
        lambda: FakeWaitTracker(events),
    )
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events,
            result_extra={"source_format": "file", "code_index_supported": True},
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="/repo",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": True},
    )

    assert result["code_intelligence"]["status"] == "ready"
    assert lifecycle.calls[0]["resource_uri"] == "viking://resources/imported-root"


async def test_normal_import_error_does_not_start_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(
        resource_service_module,
        "get_request_wait_tracker",
        lambda: FakeWaitTracker(events),
    )
    processor = FakeResourceProcessor(events, status="error")
    lifecycle = FakeLifecycle(events)
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=processor,
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="/repo",
        ctx=request_context,
        wait=False,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": True},
    )

    assert result["status"] == "error"
    assert lifecycle.calls == []


async def test_nested_wait_false_schedules_lifecycle_without_blocking_import(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    wait_tracker = FakeWaitTracker(events)
    task_tracker = FakeTaskTracker()
    release = asyncio.Event()
    lifecycle = FakeLifecycle(events, release_event=release)
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None)
    monkeypatch.setattr(resource_service_module, "get_request_wait_tracker", lambda: wait_tracker)
    monkeypatch.setattr(resource_service_module, "get_task_tracker", lambda: task_tracker)
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events, result_extra={"source_format": "repository"}
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="/repo",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": False},
    )

    assert result["status"] == "success"
    assert result["code_intelligence"]["status"] == "building"
    await asyncio.sleep(0)
    assert lifecycle.calls[0]["resource_uri"] == "viking://resources/imported-root"
    assert lifecycle.calls[0]["wait_for_terminal"] is False
    assert lifecycle.calls[0]["timeout"] is None
    assert service._background_tasks
    release.set()
    await asyncio.gather(*list(service._background_tasks))


async def test_nested_wait_false_with_top_level_wait_false_returns_before_lifecycle_finishes(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    task_tracker = FakeTaskTracker()
    release = asyncio.Event()
    lifecycle = FakeLifecycle(events, release_event=release)
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(
        resource_service_module,
        "get_request_wait_tracker",
        lambda: FakeWaitTracker(events),
    )
    monkeypatch.setattr(resource_service_module, "get_task_tracker", lambda: task_tracker)
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events, result_extra={"source_format": "repository"}
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    async def fake_monitor(*args, **kwargs):
        del args, kwargs
        events.append("queue_monitor")

    monkeypatch.setattr(service, "_monitor_resource_queue_then_link_memory", fake_monitor)

    result = await service.add_resource(
        path="/repo",
        ctx=request_context,
        wait=False,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": False},
    )

    assert result["status"] == "success"
    assert result["task_id"] == "task-1"
    assert result["code_intelligence"]["status"] == "building"
    assert lifecycle.calls == []
    await asyncio.sleep(0)
    assert lifecycle.calls[0]["resource_uri"] == "viking://resources/imported-root"
    assert lifecycle.calls[0]["wait_for_terminal"] is False
    assert lifecycle.calls[0]["timeout"] is None
    assert release.is_set() is False
    release.set()
    await asyncio.gather(*list(service._background_tasks))


async def test_wait_false_background_provider_build_does_not_block_add_resource_response(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    request_context: RequestContext,
):
    events: list[str] = []
    resource_uri = "viking://resources/imported-root"
    provider_entered = threading.Event()
    provider_release = threading.Event()
    provider = BlockingProvider(entered=provider_entered, release=provider_release)
    lifecycle = CodeIndexBuildLifecycle(
        index_service=CodeIndexService(code_index_root=tmp_path / "code_indexes"),
        snapshot_builder=ResourceSnapshotBuilder(FakeCodeIndexVikingFS(resource_uri)),
        provider=provider,
    )
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(
        resource_service_module,
        "get_request_wait_tracker",
        lambda: FakeWaitTracker(events),
    )
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events, result_extra={"source_format": "repository"}
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    async def yielding_watch_management(**kwargs) -> None:
        del kwargs
        await asyncio.sleep(0)

    monkeypatch.setattr(service, "_manage_watch_if_needed", yielding_watch_management)
    fallback_release = threading.Timer(1.0, provider_release.set)
    fallback_release.start()
    try:
        result = await service.add_resource(
            path="/repo",
            ctx=request_context,
            wait=True,
            code_intelligence={
                "enabled": True,
                "build_on_add_resource": True,
                "wait": False,
            },
        )

        assert result["status"] == "success"
        assert result["code_intelligence"]["status"] == "building"
        assert provider_release.is_set() is False
        assert await asyncio.to_thread(provider_entered.wait, 0.2)
    finally:
        fallback_release.cancel()
        provider_release.set()
        if service._background_tasks:
            await asyncio.gather(*list(service._background_tasks))


@pytest.mark.parametrize("status", [CodeIndexStatus.FAILED, CodeIndexStatus.INCOMPATIBLE])
async def test_lifecycle_terminal_failure_is_sanitized_warns_logs_and_does_not_fail_import(
    service_setup,
    request_context: RequestContext,
    resource_warning_caplog: pytest.LogCaptureFixture,
    status: CodeIndexStatus,
):
    service_setup.lifecycle.status = status
    service_setup.lifecycle.last_error = CodeIndexLastError(
        code="/home/adams/raw-error-code",
        summary=UNSAFE_DIAGNOSTIC,
    )
    service_setup.lifecycle.provider_version = UNSAFE_PROVIDER_VERSION
    service_setup.lifecycle.schema_version = UNSAFE_SCHEMA_VERSION
    service_setup.lifecycle.capabilities = [
        "status",
        UNSAFE_CAPABILITY,
        UNSAFE_UPPER_MARKER_CAPABILITY,
    ]
    telemetry = OperationTelemetry(operation="resources.add_resource", enabled=True)

    with bind_telemetry(telemetry):
        result = await service_setup.service.add_resource(
            path="/tmp/raw-checkout",
            ctx=request_context,
            wait=True,
            code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": True},
        )

    assert result["status"] == "success"
    assert result["code_intelligence"]["status"] == status.value
    assert result["code_intelligence"]["warnings"]
    assert "OpenViking search/read remain available" in str(result["code_intelligence"])
    _assert_sanitized(result["code_intelligence"])
    expected_error_code = (
        "provider_build_failed" if status is CodeIndexStatus.FAILED else "provider_incompatible"
    )
    assert result["code_intelligence"]["last_error"]["code"] == expected_error_code
    assert result["code_intelligence"].get("provider_version") is None
    assert result["code_intelligence"].get("schema_version") is None
    assert result["code_intelligence"]["capabilities"] == ["status"]
    records = _code_index_warning_records(resource_warning_caplog)
    assert len(records) == 1
    _assert_warning_record_is_safe(records[0])
    summary = telemetry.finish().summary
    assert summary["code_intelligence"]["events"]["code_index_build_failed"] == 1
    assert summary["code_intelligence"]["statuses"][status.value] == 1
    assert summary["code_intelligence"]["providers"]["codegraph"] == 1
    assert "viking://resources" not in str(summary)
    _assert_sanitized(summary)


async def test_wait_false_background_terminal_failure_is_logged_without_failing_resource_task(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
    resource_warning_caplog: pytest.LogCaptureFixture,
):
    events: list[str] = []
    wait_tracker = FakeWaitTracker(events)
    task_tracker = FakeTaskTracker()
    release = asyncio.Event()
    lifecycle = FakeLifecycle(
        events,
        status=CodeIndexStatus.FAILED,
        last_error=CodeIndexLastError(
            code="/home/adams/raw-error-code",
            summary=UNSAFE_DIAGNOSTIC,
        ),
        provider_version=UNSAFE_PROVIDER_VERSION,
        schema_version=UNSAFE_SCHEMA_VERSION,
        capabilities=[UNSAFE_CAPABILITY, UNSAFE_UPPER_MARKER_CAPABILITY],
        release_event=release,
    )
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None)
    monkeypatch.setattr(resource_service_module, "get_request_wait_tracker", lambda: wait_tracker)
    monkeypatch.setattr(resource_service_module, "get_task_tracker", lambda: task_tracker)
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events, result_extra={"source_format": "repository"}
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="/repo",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": False},
    )

    assert result["status"] == "success"
    assert result["code_intelligence"]["status"] == "building"
    assert result["code_intelligence"].get("warnings") in (None, [])
    await asyncio.sleep(0)
    release.set()
    await asyncio.gather(*list(service._background_tasks))

    assert task_tracker.failed == []
    records = _code_index_warning_records(resource_warning_caplog)
    assert len(records) == 1
    _assert_warning_record_is_safe(records[0])


async def test_single_file_import_marks_code_index_missing_without_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    lifecycle = FakeLifecycle(events)
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(
        resource_service_module,
        "get_request_wait_tracker",
        lambda: FakeWaitTracker(events),
    )
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events,
            result_extra={
                "source_format": "file",
                "source_path": "/tmp/openviking-upload/source.py",
            },
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="/tmp/openviking-upload/source.py",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": True},
    )

    assert result["status"] == "success"
    assert result["code_intelligence"]["status"] == "missing"
    assert lifecycle.calls == []
    assert "/tmp/openviking-upload" not in str(result["code_intelligence"])


async def test_non_code_directory_import_marks_code_index_missing_without_background_build(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    lifecycle = FakeLifecycle(events)
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(
        resource_service_module,
        "get_request_wait_tracker",
        lambda: FakeWaitTracker(events),
    )
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events,
            result_extra={"source_format": "directory", "source_path": "/tmp/docs"},
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="/tmp/docs",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": False},
    )

    assert result["status"] == "success"
    assert result["code_intelligence"]["status"] == "missing"
    assert lifecycle.calls == []
    assert service._background_tasks == set()


async def test_code_directory_import_meta_signal_runs_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    lifecycle = FakeLifecycle(events)
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(
        resource_service_module,
        "get_request_wait_tracker",
        lambda: FakeWaitTracker(events),
    )
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events,
            result_extra={
                "source_format": "directory",
                "source_path": "/tmp/repo",
                "meta": {"code_index_supported": True},
            },
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="/tmp/repo",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": True},
    )

    assert result["status"] == "success"
    assert result["code_intelligence"]["status"] == "ready"
    assert lifecycle.calls[0]["resource_uri"] == "viking://resources/imported-root"


async def test_temp_upload_import_marks_code_index_missing_without_raw_temp_path(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    lifecycle = FakeLifecycle(events)
    monkeypatch.setattr(resource_service_module, "register_wait_telemetry", lambda wait: "tid")
    monkeypatch.setattr(
        resource_service_module, "unregister_wait_telemetry", lambda telemetry_id: None
    )
    monkeypatch.setattr(
        resource_service_module,
        "get_request_wait_tracker",
        lambda: FakeWaitTracker(events),
    )
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(
            events,
            result_extra={
                "source_format": "archive",
                "source_path": "viking://temp/uploads/import.zip",
            },
        ),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    result = await service.add_resource(
        path="viking://temp/uploads/import.zip",
        ctx=request_context,
        wait=True,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": True},
    )

    assert result["status"] == "success"
    assert result["code_intelligence"]["status"] == "missing"
    assert lifecycle.calls == []
    assert "viking://temp" not in str(result["code_intelligence"])


async def test_external_parse_deferred_import_marks_missing_without_lifecycle(
    request_context: RequestContext,
):
    events: list[str] = []
    lifecycle = FakeLifecycle(events)
    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(events),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )
    result = {
        "status": "success",
        "root_uri": "viking://resources/external-parse",
        "task_id": "task-1",
    }

    service._mark_code_index_missing_for_deferred_import(
        result=result,
        code_intelligence=resource_service_module.normalize_code_intelligence_config(
            {"enabled": True, "build_on_add_resource": True, "wait": False}
        ),
    )

    assert result["code_intelligence"]["status"] == "missing"
    assert lifecycle.calls == []


async def test_enqueue_git_add_resource_passes_normalized_config_without_preflight_build(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    task_tracker = FakeTaskTracker()
    captured: dict[str, Any] = {}
    lifecycle = FakeLifecycle(events)
    monkeypatch.setattr(resource_service_module, "get_task_tracker", lambda: task_tracker)

    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(events),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    async def fake_preflight(source: str):
        assert source == "https://github.com/org/repo.git"
        return resource_service_module._ResourceSourceInfo(
            source_name="repo",
            source_path=source,
            source_format="repository",
        )

    async def fake_plan_resource_target(**kwargs):
        del kwargs
        return "viking://resources/repo", resource_service_module.NO_LOCK

    async def fake_run_add_resource_task(task_id: str, **kwargs):
        captured["task_id"] = task_id
        captured.update(kwargs)

    monkeypatch.setattr(service, "_preflight_git_source", fake_preflight)
    monkeypatch.setattr(service, "_plan_resource_target", fake_plan_resource_target)
    monkeypatch.setattr(service, "_run_add_resource_task", fake_run_add_resource_task)

    result = await service.enqueue_git_add_resource(
        path="https://github.com/org/repo.git",
        ctx=request_context,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": False},
    )
    await asyncio.gather(*list(service._background_tasks))

    assert result["status"] == "success"
    assert lifecycle.calls == []
    code_intelligence = captured["add_kwargs"]["code_intelligence"]
    assert code_intelligence.enabled is True
    assert code_intelligence.wait is False


async def test_git_url_wait_false_returns_building_code_index_status(
    monkeypatch: pytest.MonkeyPatch,
    request_context: RequestContext,
):
    events: list[str] = []
    task_tracker = FakeTaskTracker()
    captured: dict[str, Any] = {}
    lifecycle = FakeLifecycle(events)
    monkeypatch.setattr(resource_service_module, "get_task_tracker", lambda: task_tracker)
    monkeypatch.setattr(resource_service_module, "is_git_repo_url", lambda path: True)

    service = ResourceService(
        viking_fs=FakeVikingFS(),
        resource_processor=FakeResourceProcessor(events),
        skill_processor=FakeSkillProcessor(),
        code_index_lifecycle=lifecycle,
    )

    async def fake_preflight(source: str):
        assert source == "https://github.com/org/repo.git"
        return resource_service_module._ResourceSourceInfo(
            source_name="repo",
            source_path=source,
            source_format="repository",
        )

    async def fake_plan_resource_target(**kwargs):
        del kwargs
        return "viking://resources/repo", resource_service_module.NO_LOCK

    async def fake_run_add_resource_task(task_id: str, **kwargs):
        captured["task_id"] = task_id
        captured.update(kwargs)

    monkeypatch.setattr(service, "_preflight_git_source", fake_preflight)
    monkeypatch.setattr(service, "_plan_resource_target", fake_plan_resource_target)
    monkeypatch.setattr(service, "_run_add_resource_task", fake_run_add_resource_task)

    result = await service.add_resource(
        path="https://github.com/org/repo.git",
        ctx=request_context,
        wait=False,
        code_intelligence={"enabled": True, "build_on_add_resource": True, "wait": False},
    )
    await asyncio.gather(*list(service._background_tasks))

    assert result["status"] == "success"
    assert result["root_uri"] == "viking://resources/repo"
    assert result["code_intelligence"]["status"] == "building"
    assert lifecycle.calls == []
    assert captured["add_kwargs"]["code_intelligence"].wait is False
