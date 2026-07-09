# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

"""Code index build lifecycle orchestration for add-resource hooks."""

from __future__ import annotations

import asyncio
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openviking.codeint.index_service import (
    CodeIndexBuildLock,
    CodeIndexPromotionError,
    CodeIndexService,
    CodeIndexWorkspaceLayout,
)
from openviking.codeint.models import (
    CodeIndexLastError,
    CodeIndexStatus,
    ExternalCodeIndexStatus,
    InternalCodeIndexMetadata,
    sanitize_code_index_status,
)
from openviking.codeint.providers import CodeIntelligenceProvider
from openviking.codeint.snapshot import ResourceSnapshotBuilder, SnapshotMaterializationError

_TERMINAL_BUILD_STATUSES = {
    CodeIndexStatus.READY,
    CodeIndexStatus.FAILED,
    CodeIndexStatus.INCOMPATIBLE,
}
_BUILD_RUNNING_WARNING = (
    "Code intelligence build is already running; OV search/read remain available."
)


class CodeIndexBuildLifecycle:
    """Coordinate snapshot materialization, provider build, and active promotion."""

    def __init__(
        self,
        *,
        index_service: CodeIndexService,
        snapshot_builder: ResourceSnapshotBuilder,
        provider: CodeIntelligenceProvider,
    ) -> None:
        self._index_service = index_service
        self._snapshot_builder = snapshot_builder
        self._provider = provider

    async def build_for_resource(
        self,
        resource_uri: str,
        *,
        ctx: Any | None = None,
        account_id: str = "default",
        wait_for_terminal: bool = True,
        timeout: float | None = None,
    ) -> ExternalCodeIndexStatus:
        """Build code intelligence for an imported resource tree.

        Lifecycle failures are normalized into terminal metadata/status instead of
        raising to callers. Cancellation still propagates so service shutdown can
        stop in-flight work.
        """
        layout = self._index_service.create_workspace_layout(resource_uri, account_id=account_id)
        lock = self._index_service.acquire_build_lock(layout, blocking=False)
        if not lock.acquired:
            if wait_for_terminal:
                return await self._wait_for_terminal_status(layout, timeout=timeout)
            metadata = self._index_service.read_metadata(layout)
            if metadata.status is CodeIndexStatus.MISSING:
                metadata = InternalCodeIndexMetadata(
                    resource_uri=layout.resource_uri,
                    account_id=layout.account_id,
                    status=CodeIndexStatus.BUILDING,
                    checked_at=_utc_now(),
                )
            return sanitize_code_index_status(
                ExternalCodeIndexStatus.from_internal(
                    metadata,
                    warnings=[_BUILD_RUNNING_WARNING],
                )
            )

        staging_workspace: Path | None = None
        source_fingerprint: str | None = None
        try:
            existing_metadata = self._index_service.read_metadata(layout)
            building_written = False
            if existing_metadata.status is not CodeIndexStatus.READY:
                self._write_building(layout, lock)
                building_written = True
            staging_workspace = self._index_service.create_staging_workspace(
                layout,
                build_id=_new_build_id(),
                lock=lock,
            )
            snapshot = await self._snapshot_builder.materialize(
                resource_uri,
                staging_workspace,
                ctx=ctx,
            )
            source_fingerprint = snapshot.source_fingerprint
            if existing_metadata.status is CodeIndexStatus.READY:
                if not self._index_service.needs_rebuild(
                    existing_metadata,
                    source_fingerprint,
                ):
                    _cleanup_staging_build(layout, staging_workspace)
                    return sanitize_code_index_status(existing_metadata)
                self._index_service.mark_stale(
                    layout,
                    existing_metadata,
                    reason="source_fingerprint_changed",
                    lock=lock,
                )
            if not building_written:
                self._write_building(
                    layout,
                    lock,
                    source_fingerprint=source_fingerprint,
                )
            provider_result = await asyncio.to_thread(
                self._provider.build,
                self._index_service.provider_build_request(
                    layout,
                    staging_workspace=staging_workspace,
                    rebuild_existing=existing_metadata.status
                    in {CodeIndexStatus.READY, CodeIndexStatus.STALE},
                ),
            )
            if provider_result.status is CodeIndexStatus.READY and provider_result.promotable:
                try:
                    metadata = self._index_service.promote_staging_to_active(
                        layout,
                        staging_workspace=staging_workspace,
                        provider_result=provider_result,
                        source_fingerprint=source_fingerprint,
                        lock=lock,
                    )
                except CodeIndexPromotionError:
                    metadata = self._index_service.read_metadata(layout)
                    if metadata.status not in {
                        CodeIndexStatus.FAILED,
                        CodeIndexStatus.INCOMPATIBLE,
                    }:
                        metadata = self._record_failure(
                            layout,
                            lock,
                            code="promotion_failed",
                            source_fingerprint=source_fingerprint,
                        )
                return sanitize_code_index_status(metadata)

            metadata = self._index_service.record_provider_terminal_metadata(
                layout,
                provider_result,
                source_fingerprint=source_fingerprint,
                lock=lock,
            )
            _cleanup_staging_build(layout, staging_workspace)
            return sanitize_code_index_status(metadata)
        except SnapshotMaterializationError:
            metadata = self._record_failure(
                layout,
                lock,
                code="snapshot_materialization_failed",
                source_fingerprint=source_fingerprint,
            )
            _cleanup_staging_build(layout, staging_workspace)
            return sanitize_code_index_status(metadata)
        except Exception:
            metadata = self._record_failure(
                layout,
                lock,
                code="code_index_lifecycle_failed",
                source_fingerprint=source_fingerprint,
            )
            _cleanup_staging_build(layout, staging_workspace)
            return sanitize_code_index_status(metadata)
        finally:
            lock.release()

    def _write_building(
        self,
        layout: CodeIndexWorkspaceLayout,
        lock: CodeIndexBuildLock,
        *,
        source_fingerprint: str | None = None,
        resource_revision: str | None = None,
    ) -> None:
        self._index_service.write_metadata_atomic(
            layout,
            InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=CodeIndexStatus.BUILDING,
                source_fingerprint=source_fingerprint,
                resource_revision=resource_revision,
                checked_at=_utc_now(),
            ),
            lock=lock,
        )

    async def _wait_for_terminal_status(
        self,
        layout: CodeIndexWorkspaceLayout,
        *,
        timeout: float | None,
    ) -> ExternalCodeIndexStatus:
        async def _poll() -> ExternalCodeIndexStatus:
            while True:
                lock = self._index_service.acquire_build_lock(layout, blocking=False)
                try:
                    if lock.acquired:
                        metadata = self._index_service.read_metadata(layout)
                        if metadata.status in _TERMINAL_BUILD_STATUSES:
                            return sanitize_code_index_status(metadata)
                finally:
                    lock.release()
                await asyncio.sleep(0.05)

        if timeout is None:
            return await _poll()
        try:
            return await asyncio.wait_for(_poll(), timeout=timeout)
        except TimeoutError:
            now = _utc_now()
            return sanitize_code_index_status(
                ExternalCodeIndexStatus(
                    resource_uri=layout.resource_uri,
                    status=CodeIndexStatus.FAILED,
                    checked_at=now,
                    last_error=_lifecycle_error(
                        "code_index_lifecycle_failed",
                        occurred_at=now,
                    ),
                )
            )

    def _record_failure(
        self,
        layout: CodeIndexWorkspaceLayout,
        lock: CodeIndexBuildLock,
        *,
        code: str,
        source_fingerprint: str | None,
    ) -> InternalCodeIndexMetadata:
        now = _utc_now()
        metadata = InternalCodeIndexMetadata(
            resource_uri=layout.resource_uri,
            account_id=layout.account_id,
            status=CodeIndexStatus.FAILED,
            source_fingerprint=source_fingerprint,
            checked_at=now,
            last_error=_lifecycle_error(code, occurred_at=now),
        )
        self._index_service.write_metadata_atomic(layout, metadata, lock=lock)
        return metadata


def _cleanup_staging_build(
    layout: CodeIndexWorkspaceLayout,
    staging_workspace: Path | None,
) -> None:
    if staging_workspace is None:
        return
    try:
        staging = staging_workspace.expanduser().resolve(strict=False)
        builds_dir = layout.builds_dir.expanduser().resolve(strict=False)
        build_dir = staging.parent
        if staging.name == "workspace" and build_dir.parent == builds_dir:
            shutil.rmtree(build_dir, ignore_errors=True)
    except Exception:
        return


def _lifecycle_error(code: str, *, occurred_at: datetime) -> CodeIndexLastError:
    summaries = {
        "snapshot_materialization_failed": (
            "Source snapshot could not be materialized for code intelligence; "
            "OV search/read remain available."
        ),
        "promotion_failed": "Codegraph index promotion failed; OV search/read remain available.",
        "code_index_lifecycle_failed": (
            "Code intelligence build lifecycle failed; OV search/read remain available."
        ),
    }
    return CodeIndexLastError(code=code, summary=summaries[code], occurred_at=occurred_at)


def _new_build_id() -> str:
    return f"build-{_utc_now().strftime('%Y%m%dT%H%M%S%fZ')}-{uuid.uuid4().hex[:12]}"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)
