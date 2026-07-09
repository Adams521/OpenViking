"""OV-managed code index workspace and metadata lifecycle helpers."""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:  # pragma: no cover - exercised on non-POSIX platforms only.
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

from openviking.codeint.models import (
    CodeIndexFallback,
    CodeIndexLastError,
    CodeIndexStatus,
    ExternalCodeIndexStatus,
    InternalCodeIndexMetadata,
    sanitize_code_index_last_error,
    sanitize_code_index_metadata,
    sanitize_code_index_status,
)
from openviking.codeint.providers import ProviderBuildRequest, ProviderBuildResult

_SAFE_BUILD_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_QUERY_FALLBACK_REASONS = {
    CodeIndexStatus.MISSING: "code_index_missing",
    CodeIndexStatus.BUILDING: "code_index_building",
    CodeIndexStatus.STALE: "code_index_stale",
    CodeIndexStatus.FAILED: "code_index_failed",
    CodeIndexStatus.INCOMPATIBLE: "provider_incompatible",
}
_QUERY_READINESS_WARNING = (
    "Code graph intelligence is not ready for this resource; "
    "OpenViking search/read remain available."
)
_STALE_REASON_CODES = {
    "code_index_stale",
    "resource_revision_changed",
    "source_fingerprint_changed",
}


class CodeIndexLifecycleError(RuntimeError):
    """Base class for internal code index lifecycle errors."""


class CodeIndexLockRequiredError(CodeIndexLifecycleError):
    """Raised when a mutating lifecycle operation is attempted without lock ownership."""


class CodeIndexPromotionError(CodeIndexLifecycleError):
    """Raised when a staging workspace cannot be safely promoted."""


@dataclass(frozen=True)
class CodeIndexWorkspaceLayout:
    """Resolved OV-managed workspace layout for one account/resource pair."""

    root: Path
    account_id: str
    account_key: str
    resource_uri: str
    resource_key: str
    resource_root: Path
    active_workspace: Path
    builds_dir: Path
    metadata_path: Path
    lock_path: Path


class CodeIndexBuildLock:
    """Advisory per-resource file lock backed by ``build.lock``."""

    def __init__(self, path: Path) -> None:
        self.path = path.expanduser().resolve(strict=False)
        self._handle: Any | None = None
        self.acquired = False

    def acquire(self, *, blocking: bool = False) -> bool:
        if self.acquired:
            return True
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+", encoding="utf-8")
        if fcntl is None:  # pragma: no cover - POSIX flock is available in CI.
            handle.close()
            raise CodeIndexLifecycleError("file locking is unavailable on this platform")
        flags = fcntl.LOCK_EX
        if not blocking:
            flags |= fcntl.LOCK_NB
        try:
            fcntl.flock(handle.fileno(), flags)
        except BlockingIOError:
            handle.close()
            self.acquired = False
            return False
        self._handle = handle
        self.acquired = True
        return True

    def release(self) -> None:
        if self._handle is None:
            self.acquired = False
            return
        if fcntl is not None:
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        self._handle.close()
        self._handle = None
        self.acquired = False

    def __enter__(self) -> "CodeIndexBuildLock":
        if not self.acquired:
            self.acquire(blocking=True)
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:  # noqa: ANN001
        del exc_type, exc, traceback
        self.release()


class CodeIndexService:
    """Foundation for OV-owned code index workspace lifecycle operations."""

    def __init__(self, config: Any | None = None, *, code_index_root: Path | str | None = None) -> None:
        if code_index_root is None:
            if config is None:
                raise ValueError("config or code_index_root is required")
            code_index_root = Path(config.storage.workspace) / "code_indexes"
        self.code_index_root = Path(code_index_root).expanduser().resolve(strict=False)

    def resolve_workspace(self, resource_uri: str, account_id: str = "default") -> CodeIndexWorkspaceLayout:
        account = account_id or "default"
        account_key = _slug_plus_hash(account, fallback="account")
        resource_key = _slug_plus_hash(resource_uri, fallback="resource")
        resource_root = self.code_index_root / account_key / resource_key
        return CodeIndexWorkspaceLayout(
            root=self.code_index_root,
            account_id=account,
            account_key=account_key,
            resource_uri=resource_uri,
            resource_key=resource_key,
            resource_root=resource_root,
            active_workspace=resource_root / "active" / "workspace",
            builds_dir=resource_root / "builds",
            metadata_path=resource_root / "metadata.json",
            lock_path=resource_root / "build.lock",
        )

    def create_workspace_layout(
        self,
        resource_uri: str,
        *,
        account_id: str = "default",
    ) -> CodeIndexWorkspaceLayout:
        layout = self.resolve_workspace(resource_uri, account_id)
        layout.active_workspace.mkdir(parents=True, exist_ok=True)
        layout.builds_dir.mkdir(parents=True, exist_ok=True)
        layout.lock_path.touch(exist_ok=True)
        if not layout.metadata_path.exists():
            metadata = InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                status=CodeIndexStatus.MISSING,
                checked_at=_utc_now(),
            )
            _write_json_atomic(layout.metadata_path, metadata.model_dump(mode="json", exclude_none=True))
        return layout

    def create_staging_workspace(
        self,
        layout: CodeIndexWorkspaceLayout,
        *,
        build_id: str,
        lock: CodeIndexBuildLock,
    ) -> Path:
        _require_lock(layout, lock)
        staging = layout.builds_dir / _safe_build_id(build_id) / "workspace"
        staging.mkdir(parents=True, exist_ok=True)
        return staging

    def provider_build_request(
        self,
        layout: CodeIndexWorkspaceLayout,
        *,
        staging_workspace: Path,
        rebuild_existing: bool = False,
    ) -> ProviderBuildRequest:
        return ProviderBuildRequest(
            code_index_root=layout.root,
            staging_workspace=staging_workspace,
            rebuild_existing=rebuild_existing,
        )

    def acquire_build_lock(
        self,
        layout: CodeIndexWorkspaceLayout,
        *,
        blocking: bool = False,
    ) -> CodeIndexBuildLock:
        lock = CodeIndexBuildLock(layout.lock_path)
        lock.acquire(blocking=blocking)
        return lock

    def read_metadata(self, layout: CodeIndexWorkspaceLayout) -> InternalCodeIndexMetadata:
        try:
            raw = layout.metadata_path.read_text(encoding="utf-8")
            metadata = InternalCodeIndexMetadata.model_validate_json(raw)
        except Exception:
            return self._missing_metadata(layout)
        if metadata.resource_uri != layout.resource_uri or metadata.account_id != layout.account_id:
            return self._missing_metadata(layout)
        if metadata.status is CodeIndexStatus.READY and self._ready_metadata_error(
            layout,
            metadata,
        ):
            return self._missing_metadata(layout)
        return metadata

    def write_metadata_atomic(
        self,
        layout: CodeIndexWorkspaceLayout,
        metadata: InternalCodeIndexMetadata,
        *,
        lock: CodeIndexBuildLock,
    ) -> None:
        _require_lock(layout, lock)
        if metadata.resource_uri != layout.resource_uri or metadata.account_id != layout.account_id:
            raise ValueError("metadata identity does not match workspace layout")
        if metadata.status is CodeIndexStatus.READY:
            ready_error = self._ready_metadata_error(layout, metadata)
            if ready_error is not None:
                raise ValueError(ready_error)
        metadata = sanitize_code_index_metadata(metadata, occurred_at=_utc_now())
        _write_json_atomic(layout.metadata_path, metadata.model_dump(mode="json", exclude_none=True))

    def record_provider_terminal_metadata(
        self,
        layout: CodeIndexWorkspaceLayout,
        provider_result: ProviderBuildResult,
        *,
        source_fingerprint: str | None = None,
        resource_revision: str | None = None,
        lock: CodeIndexBuildLock,
    ) -> InternalCodeIndexMetadata:
        _require_lock(layout, lock)
        status = (
            provider_result.status
            if provider_result.status
            in {CodeIndexStatus.FAILED, CodeIndexStatus.INCOMPATIBLE}
            else CodeIndexStatus.FAILED
        )
        now = _utc_now()
        metadata = InternalCodeIndexMetadata(
            resource_uri=layout.resource_uri,
            account_id=layout.account_id,
            provider=provider_result.provider,
            provider_version=provider_result.provider_version,
            schema_version=provider_result.schema_version,
            capabilities=list(provider_result.capabilities),
            status=status,
            source_fingerprint=source_fingerprint,
            resource_revision=resource_revision,
            built_at=provider_result.built_at,
            checked_at=provider_result.checked_at or now,
            last_error=sanitize_code_index_last_error(
                provider_result.last_error
                or _promotion_error("provider_build_failed", occurred_at=now),
                status=status,
                occurred_at=now,
            ),
        )
        metadata = sanitize_code_index_metadata(metadata, occurred_at=now)
        self.write_metadata_atomic(layout, metadata, lock=lock)
        return metadata

    def mark_stale(
        self,
        layout: CodeIndexWorkspaceLayout,
        metadata: InternalCodeIndexMetadata | None = None,
        *,
        reason: str = "code_index_stale",
        lock: CodeIndexBuildLock,
    ) -> InternalCodeIndexMetadata:
        """Persist a safe stale marker for a previously ready index."""
        _require_lock(layout, lock)
        existing = metadata or self.read_metadata(layout)
        now = _utc_now()
        code = reason if reason in _STALE_REASON_CODES else "code_index_stale"
        stale = InternalCodeIndexMetadata(
            resource_uri=layout.resource_uri,
            account_id=layout.account_id,
            provider=existing.provider,
            provider_version=existing.provider_version,
            schema_version=existing.schema_version,
            capabilities=list(existing.capabilities),
            status=CodeIndexStatus.STALE,
            source_fingerprint=existing.source_fingerprint,
            resource_revision=existing.resource_revision,
            built_at=existing.built_at,
            checked_at=now,
            last_error=CodeIndexLastError(
                code=code,
                summary=(
                    "Code graph intelligence is stale for this resource; "
                    "OpenViking search/read remain available."
                ),
                occurred_at=now,
            ),
        )
        self.write_metadata_atomic(layout, stale, lock=lock)
        return self.read_metadata(layout)

    @staticmethod
    def needs_rebuild(
        existing_metadata: InternalCodeIndexMetadata,
        source_fingerprint: str | None,
        *,
        resource_revision: str | None = None,
    ) -> bool:
        """Return whether metadata is not reusable for the filtered source snapshot."""
        if existing_metadata.status is not CodeIndexStatus.READY:
            return True
        if not existing_metadata.source_fingerprint or not source_fingerprint:
            return True
        if existing_metadata.source_fingerprint != source_fingerprint:
            return True
        if (
            resource_revision is not None
            and existing_metadata.resource_revision != resource_revision
        ):
            return True
        return False

    def read_query_readiness(
        self,
        layout: CodeIndexWorkspaceLayout,
        *,
        operation: str | None = None,
    ) -> ExternalCodeIndexStatus:
        """Read-only code index query readiness for future stable query services."""
        metadata = self.read_metadata(layout)
        if metadata.status is CodeIndexStatus.READY:
            return sanitize_code_index_status(metadata)
        reason = _QUERY_FALLBACK_REASONS.get(metadata.status, "code_index_missing")
        fallback = CodeIndexFallback(
            mode="openviking_search_read",
            reason=reason,
            operation=operation,
        )
        if metadata.status in {CodeIndexStatus.MISSING, CodeIndexStatus.BUILDING}:
            return ExternalCodeIndexStatus(
                resource_uri=metadata.resource_uri,
                provider=metadata.provider,
                status=metadata.status,
                checked_at=metadata.checked_at,
                fallback=fallback,
                warnings=[_QUERY_READINESS_WARNING],
            )
        return sanitize_code_index_status(
            ExternalCodeIndexStatus.from_internal(
                metadata,
                fallback=fallback,
                warnings=[_QUERY_READINESS_WARNING],
            )
        )

    def promote_staging_to_active(
        self,
        layout: CodeIndexWorkspaceLayout,
        *,
        staging_workspace: Path,
        provider_result: ProviderBuildResult,
        source_fingerprint: str,
        resource_revision: str | None = None,
        lock: CodeIndexBuildLock,
    ) -> InternalCodeIndexMetadata:
        _require_lock(layout, lock)
        staging = staging_workspace.expanduser().resolve(strict=False)
        self._validate_staging_workspace(layout, staging)
        if provider_result.status is not CodeIndexStatus.READY or not provider_result.promotable:
            self.record_provider_terminal_metadata(
                layout,
                provider_result,
                source_fingerprint=source_fingerprint,
                resource_revision=resource_revision,
                lock=lock,
            )
            self._cleanup_build_dir(staging)
            raise CodeIndexPromotionError("provider result is not promotable")
        if not (staging / ".codegraph").is_dir():
            self.record_provider_terminal_metadata(
                layout,
                ProviderBuildResult(
                    provider=provider_result.provider,
                    provider_version=provider_result.provider_version,
                    schema_version=provider_result.schema_version,
                    capabilities=list(provider_result.capabilities),
                    status=CodeIndexStatus.FAILED,
                    promotable=False,
                    built_at=provider_result.built_at,
                    checked_at=provider_result.checked_at or _utc_now(),
                    last_error=provider_result.last_error
                    or _promotion_error("provider_index_missing", occurred_at=_utc_now()),
                ),
                source_fingerprint=source_fingerprint,
                resource_revision=resource_revision,
                lock=lock,
            )
            self._cleanup_build_dir(staging)
            raise CodeIndexPromotionError("provider index is missing from staging workspace")

        active = layout.active_workspace.expanduser().resolve(strict=False)
        active.parent.mkdir(parents=True, exist_ok=True)
        backup = layout.resource_root / f".active-backup-{uuid.uuid4().hex}"
        moved_backup = False
        staged_as_active = False
        staging_build_dir = staging.parent
        now = _utc_now()
        self.write_metadata_atomic(
            layout,
            InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                provider=provider_result.provider,
                provider_version=provider_result.provider_version,
                schema_version=provider_result.schema_version,
                capabilities=list(provider_result.capabilities),
                status=CodeIndexStatus.BUILDING,
                source_fingerprint=source_fingerprint,
                resource_revision=resource_revision,
                checked_at=now,
            ),
            lock=lock,
        )
        try:
            if active.exists():
                active.replace(backup)
                moved_backup = True
            staging.replace(active)
            staged_as_active = True
            metadata = InternalCodeIndexMetadata(
                resource_uri=layout.resource_uri,
                account_id=layout.account_id,
                provider=provider_result.provider,
                provider_version=provider_result.provider_version,
                schema_version=provider_result.schema_version,
                capabilities=list(provider_result.capabilities),
                status=CodeIndexStatus.READY,
                source_fingerprint=source_fingerprint,
                resource_revision=resource_revision,
                built_at=provider_result.built_at or now,
                checked_at=provider_result.checked_at or now,
                last_error=provider_result.last_error,
                workspace_path=str(active),
                index_path=str(active / ".codegraph"),
            )
            self.write_metadata_atomic(layout, metadata, lock=lock)
        except Exception as exc:
            if staged_as_active and active.exists():
                shutil.rmtree(active, ignore_errors=True)
            if moved_backup and backup.exists():
                backup.replace(active)
            failure_result = ProviderBuildResult(
                provider=provider_result.provider,
                provider_version=provider_result.provider_version,
                schema_version=provider_result.schema_version,
                capabilities=list(provider_result.capabilities),
                status=CodeIndexStatus.FAILED,
                promotable=False,
                built_at=provider_result.built_at,
                checked_at=_utc_now(),
                last_error=provider_result.last_error
                or _promotion_error("promotion_failed", occurred_at=_utc_now()),
            )
            self.record_provider_terminal_metadata(
                layout,
                failure_result,
                source_fingerprint=source_fingerprint,
                resource_revision=resource_revision,
                lock=lock,
            )
            shutil.rmtree(staging_build_dir, ignore_errors=True)
            raise CodeIndexPromotionError("code index promotion failed") from exc
        else:
            if backup.exists():
                shutil.rmtree(backup, ignore_errors=True)
            shutil.rmtree(staging_build_dir, ignore_errors=True)
            return metadata

    def _missing_metadata(self, layout: CodeIndexWorkspaceLayout) -> InternalCodeIndexMetadata:
        return InternalCodeIndexMetadata(
            resource_uri=layout.resource_uri,
            account_id=layout.account_id,
            status=CodeIndexStatus.MISSING,
            checked_at=_utc_now(),
        )

    def _ready_metadata_error(
        self,
        layout: CodeIndexWorkspaceLayout,
        metadata: InternalCodeIndexMetadata,
    ) -> str | None:
        if not (metadata.workspace_path and metadata.index_path and metadata.source_fingerprint):
            return "ready metadata requires workspace, index, and source fingerprint"
        active = layout.active_workspace.expanduser().resolve(strict=False)
        workspace = Path(metadata.workspace_path).expanduser().resolve(strict=False)
        if workspace != active:
            return "ready metadata workspace must be managed active/workspace"
        expected_index_root = active / ".codegraph"
        index_path = Path(metadata.index_path).expanduser().resolve(strict=False)
        if not (index_path == expected_index_root or _is_relative_to(index_path, expected_index_root)):
            return "ready metadata index must be under active/workspace/.codegraph"
        if not active.is_dir() or not expected_index_root.is_dir() or not index_path.exists():
            return "ready metadata requires active workspace and index evidence"
        return None

    def _validate_staging_workspace(self, layout: CodeIndexWorkspaceLayout, staging: Path) -> None:
        if not _is_relative_to(staging, layout.builds_dir):
            raise CodeIndexPromotionError("staging workspace is outside OV-managed builds")
        rel = staging.relative_to(layout.builds_dir)
        if len(rel.parts) != 2 or rel.parts[1] != "workspace" or not rel.parts[0]:
            raise CodeIndexPromotionError("staging workspace shape is invalid")
        if not staging.is_dir():
            raise CodeIndexPromotionError("staging workspace is missing")

    @staticmethod
    def _cleanup_build_dir(workspace: Path) -> None:
        build_dir = workspace.parent
        if build_dir.name and build_dir.parent.name == "builds":
            shutil.rmtree(build_dir, ignore_errors=True)


def _require_lock(layout: CodeIndexWorkspaceLayout, lock: CodeIndexBuildLock) -> None:
    if not lock.acquired or lock.path != layout.lock_path.resolve(strict=False):
        raise CodeIndexLockRequiredError("code index build.lock must be held")


def _promotion_error(code: str, *, occurred_at: datetime) -> CodeIndexLastError:
    summaries = {
        "provider_build_failed": "Codegraph build did not produce a promotable index; OV search/read remain available.",
        "provider_index_missing": "Codegraph build did not produce workspace-local index evidence; OV search/read remain available.",
        "promotion_failed": "Codegraph index promotion failed; OV search/read remain available.",
    }
    return CodeIndexLastError(code=code, summary=summaries[code], occurred_at=occurred_at)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    with tmp.open("wb") as handle:
        handle.write(data)
        handle.write(b"\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    try:
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def _safe_build_id(build_id: str) -> str:
    if _SAFE_BUILD_ID.fullmatch(build_id) and ".." not in build_id:
        return build_id
    return _slug_plus_hash(build_id, fallback="build")


def _slug_plus_hash(value: str, *, fallback: str) -> str:
    digest = _hash_text(value)[:12]
    slug = re.sub(r"[^A-Za-z0-9]+", "-", value.strip().lower()).strip("-")
    slug = slug[:64].strip("-") or fallback
    return f"{slug}-{digest}"


def _hash_text(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode("utf-8", errors="surrogatepass")).hexdigest()


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)
