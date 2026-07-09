# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from pathlib import Path
from types import SimpleNamespace

import pytest

from openviking.codeint import (
    CodeIndexLockRequiredError,
    CodeIndexPromotionError,
    CodeIndexService,
    CodeIndexStatus,
    ExternalCodeIndexStatus,
    InternalCodeIndexMetadata,
)
from openviking.codeint.models import CodeIndexLastError
from openviking.codeint.providers import CodegraphProvider, ProviderBuildResult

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


def test_service_derives_code_index_root_from_storage_workspace(tmp_path: Path):
    config = SimpleNamespace(storage=SimpleNamespace(workspace=str(tmp_path / "ov-data")))

    service = CodeIndexService(config=config)

    assert service.code_index_root == (tmp_path / "ov-data" / "code_indexes").resolve()


def test_layout_uses_ov_managed_safe_paths_and_provider_staging_shape(tmp_path: Path):
    root = tmp_path / "ov-data" / "code_indexes"
    service = CodeIndexService(code_index_root=root)

    layout = service.create_workspace_layout(
        "viking://resources/demo repo?ignored#fragment",
        account_id="../acct/raw",
    )
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        staging = service.create_staging_workspace(layout, build_id="build-1", lock=lock)
    finally:
        lock.release()
    request = service.provider_build_request(layout, staging_workspace=staging)
    build = CodegraphProvider(binary=None).build(request)

    assert layout.root == root.resolve()
    assert layout.resource_root.parent.parent == root.resolve()
    assert layout.active_workspace == layout.resource_root / "active" / "workspace"
    assert staging == layout.resource_root / "builds" / "build-1" / "workspace"
    assert layout.active_workspace.is_dir()
    assert layout.builds_dir.is_dir()
    assert layout.metadata_path.is_file()
    assert layout.lock_path.is_file()
    assert build.last_error is not None
    assert build.last_error.code == "provider_binary_missing"
    assert ".." not in layout.account_key
    assert "/" not in layout.account_key
    assert ".." not in layout.resource_key
    assert "/" not in layout.resource_key


def test_metadata_atomic_read_write_and_external_status_redaction(tmp_path: Path):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    layout.active_workspace.mkdir(parents=True, exist_ok=True)
    (layout.active_workspace / ".codegraph").mkdir()
    layout.metadata_path.write_text('{"status": "ready"', encoding="utf-8")

    fallback = service.read_metadata(layout)

    assert fallback.status is CodeIndexStatus.MISSING
    assert fallback.resource_uri == "viking://resources/demo"
    layout.metadata_path.write_text(
        '{"resource_uri": "viking://resources/demo", "account_id": "acct", "status": "ready"}',
        encoding="utf-8",
    )
    assert service.read_metadata(layout).status is CodeIndexStatus.MISSING

    metadata = InternalCodeIndexMetadata(
        resource_uri=layout.resource_uri,
        account_id=layout.account_id,
        status=CodeIndexStatus.READY,
        provider_version="1.2.0",
        schema_version="24",
        capabilities=["status"],
        source_fingerprint="sha256:source",
        workspace_path=str(layout.active_workspace),
        index_path=str(layout.active_workspace / ".codegraph"),
    )
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        assert lock.acquired is True
        service.write_metadata_atomic(layout, metadata, lock=lock)
    finally:
        lock.release()

    read_back = service.read_metadata(layout)
    external = ExternalCodeIndexStatus.from_internal(read_back).model_dump(
        mode="json", exclude_none=True
    )

    assert read_back.status is CodeIndexStatus.READY
    assert read_back.workspace_path == str(layout.active_workspace)
    assert "workspace_path" not in external
    assert "index_path" not in external
    assert "source_fingerprint" not in external
    assert str(tmp_path) not in str(external)


def test_ready_metadata_rejects_external_checkout_and_sibling_index_paths(tmp_path: Path):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    layout.active_workspace.mkdir(parents=True, exist_ok=True)
    (layout.active_workspace / ".codegraph").mkdir()
    checkout = tmp_path / "checkout"
    (checkout / ".codegraph").mkdir(parents=True)
    sibling_index = layout.resource_root / "active" / ".codegraph"
    sibling_index.mkdir(parents=True)
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        for workspace_path, index_path in [
            (checkout, checkout / ".codegraph"),
            (layout.active_workspace, sibling_index),
        ]:
            metadata = InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=CodeIndexStatus.READY,
                source_fingerprint="sha256:source",
                workspace_path=str(workspace_path),
                index_path=str(index_path),
            )
            with pytest.raises(ValueError):
                service.write_metadata_atomic(layout, metadata, lock=lock)
            layout.metadata_path.write_text(metadata.model_dump_json(), encoding="utf-8")
            assert service.read_metadata(layout).status is CodeIndexStatus.MISSING
    finally:
        lock.release()


@pytest.mark.parametrize(
    "status",
    [CodeIndexStatus.BUILDING, CodeIndexStatus.FAILED, CodeIndexStatus.INCOMPATIBLE],
)
def test_non_ready_metadata_statuses_round_trip(tmp_path: Path, status: CodeIndexStatus):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        service.write_metadata_atomic(
            layout,
            InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=status,
            ),
            lock=lock,
        )
    finally:
        lock.release()

    assert service.read_metadata(layout).status is status


def test_mark_stale_writes_safe_metadata_and_external_payload(tmp_path: Path):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    layout.active_workspace.mkdir(parents=True, exist_ok=True)
    (layout.active_workspace / ".codegraph").mkdir()
    ready = InternalCodeIndexMetadata(
        resource_uri=layout.resource_uri,
        account_id=layout.account_id,
        status=CodeIndexStatus.READY,
        provider_version=UNSAFE_PROVIDER_VERSION,
        schema_version=UNSAFE_SCHEMA_VERSION,
        capabilities=["status", UNSAFE_CAPABILITY],
        source_fingerprint="sha256:old",
        workspace_path=str(layout.active_workspace),
        index_path=str(layout.active_workspace / ".codegraph"),
    )
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        service.write_metadata_atomic(layout, ready, lock=lock)
        stale = service.mark_stale(
            layout,
            ready,
            reason="source_fingerprint_changed",
            lock=lock,
        )
    finally:
        lock.release()

    read_back = service.read_metadata(layout)
    external = ExternalCodeIndexStatus.from_internal(read_back).model_dump(
        mode="json", exclude_none=True
    )
    assert stale.status is CodeIndexStatus.STALE
    assert read_back.status is CodeIndexStatus.STALE
    assert read_back.source_fingerprint == "sha256:old"
    assert read_back.workspace_path is None
    assert read_back.index_path is None
    assert read_back.last_error is not None
    assert read_back.last_error.code == "source_fingerprint_changed"
    _assert_sanitized(read_back.model_dump(mode="json", exclude_none=True))
    _assert_sanitized(external)


def test_needs_rebuild_treats_only_matching_ready_evidence_as_reusable(tmp_path: Path):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    layout.active_workspace.mkdir(parents=True, exist_ok=True)
    (layout.active_workspace / ".codegraph").mkdir()
    ready = InternalCodeIndexMetadata(
        resource_uri=layout.resource_uri,
        account_id=layout.account_id,
        status=CodeIndexStatus.READY,
        source_fingerprint="sha256:stable",
        resource_revision="rev-1",
        workspace_path=str(layout.active_workspace),
        index_path=str(layout.active_workspace / ".codegraph"),
    )

    assert service.needs_rebuild(ready, "sha256:stable") is False
    assert service.needs_rebuild(ready, "sha256:changed") is True
    assert service.needs_rebuild(ready, "sha256:stable", resource_revision="rev-2") is True
    assert service.needs_rebuild(ready.model_copy(update={"source_fingerprint": None}), "sha256:stable")
    assert service.needs_rebuild(
        InternalCodeIndexMetadata(
            resource_uri=layout.resource_uri,
            account_id=layout.account_id,
            status=CodeIndexStatus.MISSING,
        ),
        "sha256:stable",
    )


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
def test_query_readiness_maps_non_ready_statuses_to_safe_fallbacks(
    tmp_path: Path,
    status: CodeIndexStatus,
    reason: str,
):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        service.write_metadata_atomic(
            layout,
            InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=status,
                provider_version=UNSAFE_PROVIDER_VERSION,
                schema_version=UNSAFE_SCHEMA_VERSION,
                capabilities=[UNSAFE_CAPABILITY],
                last_error=CodeIndexLastError(
                    code="/home/adams/raw-error-code",
                    summary=UNSAFE_DIAGNOSTIC,
                ),
            ),
            lock=lock,
        )
    finally:
        lock.release()

    readiness = service.read_query_readiness(layout, operation="symbols")

    assert readiness.status is status
    assert readiness.fallback is not None
    assert readiness.fallback.reason == reason
    assert readiness.fallback.operation == "symbols"
    assert readiness.warnings
    _assert_sanitized(readiness.model_dump(mode="json", exclude_none=True))


def test_lock_contention_blocks_second_writer_and_unowned_metadata_write(tmp_path: Path):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    metadata = InternalCodeIndexMetadata(
        resource_uri=layout.resource_uri,
        account_id=layout.account_id,
        status=CodeIndexStatus.BUILDING,
    )
    first = service.acquire_build_lock(layout, blocking=False)
    second = service.acquire_build_lock(layout, blocking=False)
    try:
        assert first.acquired is True
        assert second.acquired is False
        with pytest.raises(CodeIndexLockRequiredError):
            service.create_staging_workspace(layout, build_id="build-1", lock=second)
        with pytest.raises(CodeIndexLockRequiredError):
            service.write_metadata_atomic(layout, metadata, lock=second)
    finally:
        second.release()
        first.release()


def test_promote_staging_writes_ready_only_after_workspace_index_is_active(tmp_path: Path):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    provider_result = ProviderBuildResult(
        status=CodeIndexStatus.READY,
        promotable=True,
        provider_version="1.2.0",
        schema_version="24",
        capabilities=["status", "symbols"],
    )
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        staging = service.create_staging_workspace(layout, build_id="build-1", lock=lock)
        (staging / "src").mkdir()
        (staging / "src" / "main.py").write_text("print('ok')\n", encoding="utf-8")
        (staging / ".codegraph").mkdir()
        (staging / ".codegraph" / "codegraph.db").write_bytes(b"db")
        service.write_metadata_atomic(
            layout,
            InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=CodeIndexStatus.BUILDING,
            ),
            lock=lock,
        )

        promoted = service.promote_staging_to_active(
            layout,
            staging_workspace=staging,
            provider_result=provider_result,
            source_fingerprint="sha256:stable",
            lock=lock,
        )
    finally:
        lock.release()

    assert promoted.status is CodeIndexStatus.READY
    assert (layout.active_workspace / "src" / "main.py").read_text(encoding="utf-8") == (
        "print('ok')\n"
    )
    assert (layout.active_workspace / ".codegraph" / "codegraph.db").read_bytes() == b"db"
    assert service.read_metadata(layout).status is CodeIndexStatus.READY
    assert not staging.exists()
    assert not staging.parent.exists()


def test_promotion_rolls_back_active_and_records_failed_metadata_on_ready_write_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    from openviking.codeint import index_service

    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    lock = service.acquire_build_lock(layout, blocking=False)
    original_writer = index_service._write_json_atomic
    try:
        layout.active_workspace.mkdir(parents=True, exist_ok=True)
        (layout.active_workspace / ".codegraph").mkdir()
        (layout.active_workspace / "old.py").write_text("old\n", encoding="utf-8")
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
        staging = service.create_staging_workspace(layout, build_id="build-rollback", lock=lock)
        (staging / ".codegraph").mkdir()
        (staging / "new.py").write_text("new\n", encoding="utf-8")

        def fail_ready_write(path: Path, payload: dict):
            if payload.get("status") == "ready" and payload.get("source_fingerprint") == "sha256:new":
                raise OSError("injected ready metadata write failure")
            original_writer(path, payload)

        monkeypatch.setattr(index_service, "_write_json_atomic", fail_ready_write)

        with pytest.raises(CodeIndexPromotionError):
            service.promote_staging_to_active(
                layout,
                staging_workspace=staging,
                provider_result=ProviderBuildResult(status=CodeIndexStatus.READY, promotable=True),
                source_fingerprint="sha256:new",
                lock=lock,
            )
    finally:
        lock.release()

    assert (layout.active_workspace / "old.py").read_text(encoding="utf-8") == "old\n"
    assert not (layout.active_workspace / "new.py").exists()
    assert service.read_metadata(layout).status is CodeIndexStatus.FAILED


@pytest.mark.parametrize("status", [CodeIndexStatus.FAILED, CodeIndexStatus.INCOMPATIBLE])
def test_non_promotable_provider_result_records_terminal_metadata_and_preserves_active(
    tmp_path: Path,
    status: CodeIndexStatus,
):
    service = CodeIndexService(code_index_root=tmp_path / "code_indexes")
    layout = service.create_workspace_layout("viking://resources/demo", account_id="acct")
    lock = service.acquire_build_lock(layout, blocking=False)
    try:
        layout.active_workspace.mkdir(parents=True, exist_ok=True)
        (layout.active_workspace / "old.py").write_text("old\n", encoding="utf-8")
        staging = service.create_staging_workspace(layout, build_id=f"build-{status.value}", lock=lock)
        staging.mkdir(parents=True, exist_ok=True)

        with pytest.raises(CodeIndexPromotionError):
            service.promote_staging_to_active(
                layout,
                staging_workspace=staging,
                provider_result=ProviderBuildResult(
                    status=status,
                    promotable=False,
                    last_error=CodeIndexLastError(
                        code="provider_build_failed",
                        summary="Codegraph build failed; OV search/read remain available.",
                    ),
                ),
                source_fingerprint="sha256:failed",
                lock=lock,
            )
    finally:
        lock.release()

    metadata = service.read_metadata(layout)
    assert metadata.status is status
    assert metadata.last_error is not None
    assert metadata.last_error.code == "provider_build_failed"
    assert (layout.active_workspace / "old.py").read_text(encoding="utf-8") == "old\n"
    assert not staging.exists()
    assert not staging.parent.exists()
