"""Source snapshot materialization for OV-managed code index workspaces."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from openviking.storage.viking_fs import LS_ALL_NODES

GENERATED_FILE_NAMES = {
    ".abstract.md",
    ".overview.md",
    ".relations.json",
    ".path.ovlock",
    ".redirect.json",
    ".sync_log.json",
    "metadata.json",
    "build.lock",
}
GENERATED_DIR_NAMES = {"_system", "tasks"}
BUILD_CACHE_DIR_NAMES = {
    ".cache",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "coverage",
    "dist",
    "node_modules",
    "out",
    "target",
    "venv",
}


class SnapshotMaterializationError(RuntimeError):
    """Raised when a source snapshot cannot be safely materialized."""


class SourceManifestEntry(BaseModel):
    """Deterministic manifest entry for one copied source file."""

    model_config = ConfigDict(extra="forbid")

    classification: str = "source"
    relative_path: str
    sha256: str
    size: int


class SourceManifest(BaseModel):
    """Deterministic manifest for a filtered source snapshot."""

    model_config = ConfigDict(extra="forbid")

    version: int = 1
    source_root_uri: str
    entries: list[SourceManifestEntry] = Field(default_factory=list)
    filter_summary: dict[str, int] = Field(default_factory=dict)


@dataclass(frozen=True)
class SourceSnapshotResult:
    """Result from materializing source into a provider staging workspace."""

    manifest: SourceManifest
    manifest_path: Path
    source_fingerprint: str


class ResourceSnapshotBuilder:
    """Copy a filtered OpenViking resource tree into a staging workspace."""

    def __init__(self, viking_fs: Any) -> None:
        self._viking_fs = viking_fs

    async def materialize(
        self,
        resource_uri: str,
        staging_workspace: Path,
        *,
        ctx: Any | None = None,
        manifest_path: Path | None = None,
    ) -> SourceSnapshotResult:
        staging = staging_workspace.expanduser().resolve(strict=False)
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True, exist_ok=True)

        filter_summary: dict[str, int] = {}
        entries: list[SourceManifestEntry] = []
        try:
            await self._copy_tree(
                resource_uri.rstrip("/"),
                staging,
                PurePosixPath(),
                entries,
                filter_summary,
                ctx=ctx,
            )
            entries.sort(key=lambda item: item.relative_path)
            manifest = SourceManifest(
                source_root_uri=resource_uri,
                entries=entries,
                filter_summary=dict(sorted(filter_summary.items())),
            )
            fingerprint = _source_fingerprint(entries)
            output_path = manifest_path or staging.parent / "source_manifest.json"
            _write_manifest(output_path, manifest, fingerprint)
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        return SourceSnapshotResult(
            manifest=manifest,
            manifest_path=output_path,
            source_fingerprint=fingerprint,
        )

    async def _copy_tree(
        self,
        uri: str,
        staging: Path,
        parent_rel: PurePosixPath,
        entries: list[SourceManifestEntry],
        filter_summary: dict[str, int],
        *,
        ctx: Any | None,
    ) -> None:
        listing = await self._viking_fs.ls(
            uri,
            node_limit=LS_ALL_NODES,
            show_all_hidden=True,
            ctx=ctx,
        )
        for entry in listing:
            name = str(entry.get("name") or "")
            child_rel = _safe_child_path(parent_rel, name)
            reason = _filter_reason(child_rel)
            if reason is not None:
                filter_summary[reason] = filter_summary.get(reason, 0) + 1
                continue
            child_uri = _canonical_child_uri(uri, name)
            entry_uri = entry.get("uri")
            if entry_uri is not None and str(entry_uri).rstrip("/") != child_uri:
                raise SnapshotMaterializationError("listing entry URI escapes source tree")
            if bool(entry.get("isDir", False)):
                await self._copy_tree(
                    child_uri,
                    staging,
                    child_rel,
                    entries,
                    filter_summary,
                    ctx=ctx,
                )
                continue
            data = await self._viking_fs.read_file_bytes(child_uri, ctx=ctx)
            target = _target_path(staging, child_rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            entries.append(
                SourceManifestEntry(
                    relative_path=child_rel.as_posix(),
                    size=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                )
            )


def _safe_child_path(parent: PurePosixPath, name: str) -> PurePosixPath:
    if not name or "/" in name or "\\" in name or name in {".", ".."}:
        raise SnapshotMaterializationError("unsafe source path component")
    if "?" in name or "#" in name or PurePosixPath(name).is_absolute():
        raise SnapshotMaterializationError("unsafe source path component")
    child = parent / name
    if any(part in {"", ".", ".."} for part in child.parts):
        raise SnapshotMaterializationError("unsafe source path component")
    return child


def _canonical_child_uri(parent_uri: str, name: str) -> str:
    return f"{parent_uri.rstrip('/')}/{name}"


def _target_path(staging: Path, rel: PurePosixPath) -> Path:
    target = (staging / rel.as_posix()).resolve(strict=False)
    try:
        target.relative_to(staging)
    except ValueError:
        raise SnapshotMaterializationError("unsafe source path target")
    return target


def _filter_reason(rel: PurePosixPath) -> str | None:
    parts = rel.parts
    name = parts[-1]
    if ".codegraph" in parts:
        return "provider_index"
    if any(part in GENERATED_DIR_NAMES for part in parts):
        return "generated_metadata"
    if any(part in BUILD_CACHE_DIR_NAMES for part in parts):
        return "build_cache_output"
    if name in GENERATED_FILE_NAMES or name.startswith(".exact.ovlock."):
        return "generated_metadata"
    return None


def _source_fingerprint(entries: list[SourceManifestEntry]) -> str:
    payload = [
        entry.model_dump(mode="json")
        for entry in sorted(entries, key=lambda item: item.relative_path)
    ]
    data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _write_manifest(path: Path, manifest: SourceManifest, fingerprint: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = manifest.model_dump(mode="json")
    payload["source_fingerprint"] = fingerprint
    data = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    path.write_text(data + "\n", encoding="utf-8")
