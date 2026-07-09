# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Any

import pytest

from openviking.codeint import (
    CodeIndexBuildLifecycle,
    CodeIndexLastError,
    CodeIndexService,
    CodeIndexStatus,
    InternalCodeIndexMetadata,
    ResourceSnapshotBuilder,
    SnapshotMaterializationError,
)
from openviking.codeint.providers import ProviderBuildRequest, ProviderBuildResult

UNSAFE_DIAGNOSTIC = (
    "Traceback: /home/adams/work/OpenViking/src/main.py failed; "
    "stderr={\"native\":\"/tmp/openviking-upload/source.zip\"}; "
    "index=/var/lib/openviking/code_indexes/acct/resource/active/workspace/.codegraph"
)
UNSAFE_PROVIDER_VERSION = "/home/adams/.codegraph stderr"
UNSAFE_SCHEMA_VERSION = '{"path":"/tmp/openviking-upload/provider.json"}'
UNSAFE_CAPABILITY = "/home/adams/.codegraph/index"


def _assert_sanitized(value: object) -> None:
    dumped = str(value)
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


class FakeVikingFS:
    def __init__(
        self,
        files: dict[str, bytes],
        *,
        fail_listing: bool = False,
        unsafe_message: str = "/tmp/raw-checkout should be redacted",
    ) -> None:
        self.files = files
        self.fail_listing = fail_listing
        self.unsafe_message = unsafe_message

    async def ls(
        self,
        uri: str,
        *,
        node_limit: int,
        show_all_hidden: bool,
        ctx: Any = None,
    ) -> list[dict[str, Any]]:
        del node_limit, show_all_hidden, ctx
        if self.fail_listing:
            raise SnapshotMaterializationError(self.unsafe_message)
        prefix = uri.rstrip("/") + "/"
        children: dict[str, bool] = {}
        for file_uri in self.files:
            if not file_uri.startswith(prefix):
                continue
            rest = file_uri[len(prefix) :]
            name = rest.split("/", 1)[0]
            children[name] = "/" in rest
        return [
            {"name": name, "isDir": is_dir, "uri": prefix + name}
            for name, is_dir in sorted(children.items())
        ]

    async def read_file_bytes(self, uri: str, *, ctx: Any = None) -> bytes:
        del ctx
        return self.files[uri]


class BlockingRootListVikingFS(FakeVikingFS):
    def __init__(
        self,
        files: dict[str, bytes],
        *,
        root_uri: str,
        entered: asyncio.Event,
        release: asyncio.Event,
    ) -> None:
        super().__init__(files)
        self.root_uri = root_uri.rstrip("/")
        self.entered = entered
        self.release = release

    async def ls(
        self,
        uri: str,
        *,
        node_limit: int,
        show_all_hidden: bool,
        ctx: Any = None,
    ) -> list[dict[str, Any]]:
        if uri.rstrip("/") == self.root_uri:
            self.entered.set()
            await self.release.wait()
        return await super().ls(
            uri,
            node_limit=node_limit,
            show_all_hidden=show_all_hidden,
            ctx=ctx,
        )


class FakeProvider:
    def __init__(
        self,
        result: ProviderBuildResult,
        *,
        create_index: bool = False,
    ) -> None:
        self.result = result
        self.create_index = create_index
        self.requests: list[ProviderBuildRequest] = []

    def build(self, request: ProviderBuildRequest) -> ProviderBuildResult:
        self.requests.append(request)
        if self.create_index:
            index = request.staging_workspace / ".codegraph"
            index.mkdir(parents=True)
            (index / "codegraph.db").write_bytes(b"db")
        return self.result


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


def _lifecycle(
    tmp_path: Path,
    fs: FakeVikingFS,
    provider: FakeProvider,
) -> tuple[CodeIndexBuildLifecycle, CodeIndexService]:
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    return (
        CodeIndexBuildLifecycle(
            index_service=service,
            snapshot_builder=ResourceSnapshotBuilder(fs),
            provider=provider,
        ),
        service,
    )


async def test_lifecycle_promotes_ready_provider_result(tmp_path: Path):
    resource_uri = "viking://resources/demo"
    provider = FakeProvider(
        ProviderBuildResult(
            status=CodeIndexStatus.READY,
            promotable=True,
            provider_version="1.2.0",
            schema_version="24",
            capabilities=["status", "symbols"],
        ),
        create_index=True,
    )
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({f"{resource_uri}/src/main.py": b"print('ok')\n"}),
        provider,
    )

    external = await lifecycle.build_for_resource(resource_uri, account_id="acct")

    layout = service.resolve_workspace(resource_uri, account_id="acct")
    metadata = service.read_metadata(layout)
    assert external.status is CodeIndexStatus.READY
    assert metadata.status is CodeIndexStatus.READY
    assert (layout.active_workspace / "src" / "main.py").read_bytes() == b"print('ok')\n"
    assert (layout.active_workspace / ".codegraph" / "codegraph.db").read_bytes() == b"db"
    assert provider.requests[0].staging_workspace == layout.builds_dir / (
        provider.requests[0].staging_workspace.parent.name
    ) / "workspace"
    assert not any(layout.builds_dir.iterdir())


async def test_lifecycle_records_provider_terminal_metadata_and_cleans_staging(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    provider = FakeProvider(
        ProviderBuildResult(
            status=CodeIndexStatus.INCOMPATIBLE,
            promotable=False,
            last_error=CodeIndexLastError(
                code="provider_version_unsupported",
                summary="Codegraph version is not supported; OV search/read remain available.",
            ),
        )
    )
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({f"{resource_uri}/src/main.py": b"print('ok')\n"}),
        provider,
    )

    external = await lifecycle.build_for_resource(resource_uri, account_id="acct")

    layout = service.resolve_workspace(resource_uri, account_id="acct")
    metadata = service.read_metadata(layout)
    assert external.status is CodeIndexStatus.INCOMPATIBLE
    assert metadata.status is CodeIndexStatus.INCOMPATIBLE
    assert metadata.last_error is not None
    assert metadata.last_error.code == "provider_version_unsupported"
    assert not any(layout.builds_dir.iterdir())


async def test_lifecycle_sanitizes_failed_provider_terminal_metadata_and_external_warning(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    provider = FakeProvider(
        ProviderBuildResult(
            status=CodeIndexStatus.FAILED,
            promotable=False,
            provider_version=UNSAFE_PROVIDER_VERSION,
            schema_version=UNSAFE_SCHEMA_VERSION,
            capabilities=["status", UNSAFE_CAPABILITY],
            last_error=CodeIndexLastError(
                code="/home/adams/raw-error-code",
                summary=UNSAFE_DIAGNOSTIC,
            ),
        )
    )
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({f"{resource_uri}/src/main.py": b"print('ok')\n"}),
        provider,
    )

    external = await lifecycle.build_for_resource(resource_uri, account_id="acct")

    layout = service.resolve_workspace(resource_uri, account_id="acct")
    metadata = service.read_metadata(layout)
    assert external.status is CodeIndexStatus.FAILED
    assert metadata.status is CodeIndexStatus.FAILED
    assert metadata.last_error is not None
    assert metadata.last_error.code == "provider_build_failed"
    assert "OpenViking search/read remain available" in metadata.last_error.summary
    assert external.warnings
    assert external.last_error is not None
    _assert_sanitized(metadata.model_dump(mode="json", exclude_none=True))
    _assert_sanitized(external.model_dump(mode="json", exclude_none=True))


async def test_lifecycle_sanitizes_incompatible_provider_terminal_metadata_and_external_warning(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    provider = FakeProvider(
        ProviderBuildResult(
            status=CodeIndexStatus.INCOMPATIBLE,
            promotable=False,
            provider_version=UNSAFE_PROVIDER_VERSION,
            schema_version=UNSAFE_SCHEMA_VERSION,
            capabilities=[UNSAFE_CAPABILITY],
            last_error=CodeIndexLastError(
                code='{"path":"/tmp/raw-code"}',
                summary=UNSAFE_DIAGNOSTIC,
            ),
        )
    )
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({f"{resource_uri}/src/main.py": b"print('ok')\n"}),
        provider,
    )

    external = await lifecycle.build_for_resource(resource_uri, account_id="acct")

    layout = service.resolve_workspace(resource_uri, account_id="acct")
    metadata = service.read_metadata(layout)
    assert external.status is CodeIndexStatus.INCOMPATIBLE
    assert metadata.status is CodeIndexStatus.INCOMPATIBLE
    assert metadata.last_error is not None
    assert metadata.last_error.code == "provider_incompatible"
    assert "OpenViking search/read remain available" in metadata.last_error.summary
    assert external.warnings
    _assert_sanitized(metadata.model_dump(mode="json", exclude_none=True))
    _assert_sanitized(external.model_dump(mode="json", exclude_none=True))


async def test_lifecycle_returns_building_without_second_writer_on_lock_contention(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    provider = FakeProvider(ProviderBuildResult(status=CodeIndexStatus.READY, promotable=True))
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({f"{resource_uri}/src/main.py": b"print('ok')\n"}),
        provider,
    )
    layout = service.create_workspace_layout(resource_uri, account_id="acct")
    first_lock = service.acquire_build_lock(layout, blocking=False)
    try:
        external = await lifecycle.build_for_resource(
            resource_uri,
            account_id="acct",
            wait_for_terminal=False,
        )
    finally:
        first_lock.release()

    assert external.status is CodeIndexStatus.BUILDING
    assert provider.requests == []


async def test_lifecycle_waits_for_terminal_status_under_lock_contention(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    provider_entered = threading.Event()
    provider_release = threading.Event()
    provider = BlockingProvider(entered=provider_entered, release=provider_release)
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({f"{resource_uri}/src/main.py": b"print('ok')\n"}),
        provider,
    )

    first = asyncio.create_task(lifecycle.build_for_resource(resource_uri, account_id="acct"))
    try:
        assert await asyncio.to_thread(provider_entered.wait, 1.0)
        second = asyncio.create_task(
            lifecycle.build_for_resource(
                resource_uri,
                account_id="acct",
                wait_for_terminal=True,
                timeout=2.0,
            )
        )
        await asyncio.sleep(0.05)
        assert second.done() is False
        provider_release.set()
        first_status, second_status = await asyncio.gather(first, second)
    finally:
        provider_release.set()
        if not first.done():
            first.cancel()
            await asyncio.gather(first, return_exceptions=True)

    layout = service.resolve_workspace(resource_uri, account_id="acct")
    assert first_status.status is CodeIndexStatus.FAILED
    assert second_status.status is CodeIndexStatus.FAILED
    assert service.read_metadata(layout).status is CodeIndexStatus.FAILED
    assert len(provider.requests) == 1


async def test_lifecycle_wait_contention_ignores_old_ready_until_writer_releases_lock(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    snapshot_entered = asyncio.Event()
    snapshot_release = asyncio.Event()
    provider = FakeProvider(
        ProviderBuildResult(status=CodeIndexStatus.FAILED, promotable=False)
    )
    lifecycle, service = _lifecycle(
        tmp_path,
        BlockingRootListVikingFS(
            {f"{resource_uri}/src/main.py": b"print('new')\n"},
            root_uri=resource_uri,
            entered=snapshot_entered,
            release=snapshot_release,
        ),
        provider,
    )
    layout = service.create_workspace_layout(resource_uri, account_id="acct")
    layout.active_workspace.mkdir(parents=True, exist_ok=True)
    (layout.active_workspace / ".codegraph").mkdir()
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        service.write_metadata_atomic(
            layout,
            InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=CodeIndexStatus.READY,
                source_fingerprint="sha256:old",
                workspace_path=str(layout.active_workspace),
                index_path=str(layout.active_workspace / ".codegraph"),
            ),
            lock=lock,
        )
    finally:
        lock.release()

    first = asyncio.create_task(lifecycle.build_for_resource(resource_uri, account_id="acct"))
    try:
        await asyncio.wait_for(snapshot_entered.wait(), timeout=1.0)
        second = asyncio.create_task(
            lifecycle.build_for_resource(
                resource_uri,
                account_id="acct",
                wait_for_terminal=True,
                timeout=2.0,
            )
        )
        await asyncio.sleep(0.05)
        assert second.done() is False
        snapshot_release.set()
        first_status, second_status = await asyncio.gather(first, second)
    finally:
        snapshot_release.set()
        if not first.done():
            first.cancel()
            await asyncio.gather(first, return_exceptions=True)

    assert first_status.status is CodeIndexStatus.FAILED
    assert second_status.status is CodeIndexStatus.FAILED
    assert service.read_metadata(layout).status is CodeIndexStatus.FAILED
    assert len(provider.requests) == 1


async def test_lifecycle_reuses_unchanged_ready_fingerprint_without_provider_rebuild(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    provider = FakeProvider(
        ProviderBuildResult(
            status=CodeIndexStatus.READY,
            promotable=True,
            provider_version="1.2.0",
            schema_version="24",
            capabilities=["status"],
        ),
        create_index=True,
    )
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({f"{resource_uri}/src/main.py": b"print('ok')\n"}),
        provider,
    )
    await lifecycle.build_for_resource(resource_uri, account_id="acct")
    layout = service.resolve_workspace(resource_uri, account_id="acct")
    metadata_before = service.read_metadata(layout)
    provider.requests.clear()

    external = await lifecycle.build_for_resource(resource_uri, account_id="acct")
    metadata_after = service.read_metadata(layout)

    assert external.status is CodeIndexStatus.READY
    assert provider.requests == []
    assert metadata_after == metadata_before


async def test_lifecycle_marks_stale_before_rebuild_on_changed_fingerprint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    resource_uri = "viking://resources/demo"
    fs = FakeVikingFS({f"{resource_uri}/src/main.py": b"print('old')\n"})
    provider = FakeProvider(
        ProviderBuildResult(status=CodeIndexStatus.READY, promotable=True),
        create_index=True,
    )
    lifecycle, service = _lifecycle(tmp_path, fs, provider)
    await lifecycle.build_for_resource(resource_uri, account_id="acct")
    layout = service.resolve_workspace(resource_uri, account_id="acct")
    old_fingerprint = service.read_metadata(layout).source_fingerprint
    provider.requests.clear()
    fs.files = {f"{resource_uri}/src/main.py": b"print('new')\n"}
    statuses: list[CodeIndexStatus] = []
    original_write = service.write_metadata_atomic

    def record_status(layout_arg, metadata, *, lock):
        statuses.append(metadata.status)
        return original_write(layout_arg, metadata, lock=lock)

    monkeypatch.setattr(service, "write_metadata_atomic", record_status)

    external = await lifecycle.build_for_resource(resource_uri, account_id="acct")

    metadata = service.read_metadata(layout)
    assert external.status is CodeIndexStatus.READY
    assert metadata.status is CodeIndexStatus.READY
    assert metadata.source_fingerprint != old_fingerprint
    assert len(provider.requests) == 1
    assert CodeIndexStatus.STALE in statuses
    assert statuses.index(CodeIndexStatus.STALE) < statuses.index(CodeIndexStatus.BUILDING)


async def test_lifecycle_snapshot_failure_is_terminal_sanitized_and_non_throwing(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    provider = FakeProvider(ProviderBuildResult(status=CodeIndexStatus.READY, promotable=True))
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({}, fail_listing=True),
        provider,
    )

    external = await lifecycle.build_for_resource(resource_uri, account_id="acct")

    layout = service.resolve_workspace(resource_uri, account_id="acct")
    metadata = service.read_metadata(layout)
    dumped = external.model_dump(mode="json", exclude_none=True)
    assert external.status is CodeIndexStatus.FAILED
    assert metadata.status is CodeIndexStatus.FAILED
    assert external.last_error is not None
    assert external.last_error.code == "snapshot_materialization_failed"
    assert "/tmp/raw-checkout" not in str(dumped)
    assert provider.requests == []
    assert not any(layout.builds_dir.iterdir())


async def test_lifecycle_promotion_failure_preserves_sanitized_terminal_metadata(
    tmp_path: Path,
):
    resource_uri = "viking://resources/demo"
    provider = FakeProvider(
        ProviderBuildResult(
            status=CodeIndexStatus.READY,
            promotable=True,
            last_error=CodeIndexLastError(
                code="provider_build_failed",
                summary="Codegraph build failed; OV search/read remain available.",
            ),
        ),
        create_index=False,
    )
    lifecycle, service = _lifecycle(
        tmp_path,
        FakeVikingFS({f"{resource_uri}/src/main.py": b"print('ok')\n"}),
        provider,
    )

    external = await lifecycle.build_for_resource(resource_uri, account_id="acct")

    layout = service.resolve_workspace(resource_uri, account_id="acct")
    metadata = service.read_metadata(layout)
    assert external.status is CodeIndexStatus.FAILED
    assert metadata.status is CodeIndexStatus.FAILED
    assert metadata.last_error is not None
    assert "Traceback" not in metadata.last_error.summary
    assert not any(layout.builds_dir.iterdir())
