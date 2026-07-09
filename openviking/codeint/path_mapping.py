"""Service-level path mapping and evidence budget enforcement primitives."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field

from openviking.codeint.providers.base import ProviderCodeLocation
from openviking.codeint.snapshot import (
    BUILD_CACHE_DIR_NAMES,
    GENERATED_DIR_NAMES,
    GENERATED_FILE_NAMES,
)
from openviking.utils.path_safety import safe_join_viking_uri

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_ENCODED_SEPARATOR_RE = re.compile(r"%(?:2[fF]|5[cC])")
MAX_RESOURCE_URI_LENGTH = 2048


class CodeEvidenceBudgetPolicy(BaseModel):
    """Default service budgets for user-safe code evidence."""

    model_config = ConfigDict(extra="forbid")

    max_snippet_lines: int = Field(default=120, ge=1)
    max_call_chain_nodes: int = Field(default=30, ge=1)
    max_impact_nodes: int = Field(default=50, ge=1)
    max_result_chars: int = Field(default=30000, ge=1)


class MappedEvidenceLocation(BaseModel):
    """User-safe evidence location mapped to a Viking resource URI."""

    model_config = ConfigDict(extra="forbid")

    uri: str
    relative_path: str
    external_user_safe: Literal[True] = True
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    column_start: int | None = Field(default=None, ge=1)
    column_end: int | None = Field(default=None, ge=1)


class CodeEvidencePathMapper:
    """Fail-closed mapper from provider path candidates to resource-relative evidence."""

    def __init__(self, *, active_workspace: Path, resource_uri: str) -> None:
        self._active_workspace = active_workspace.expanduser().resolve(strict=False)
        self._resource_uri = validate_strict_resource_uri(resource_uri)

    def map_location(self, location: ProviderCodeLocation | None) -> MappedEvidenceLocation | None:
        """Return a safe mapped location, or ``None`` when evidence must be filtered."""

        if location is None or not location.internal_path:
            return None
        relative_path = self.map_path(location.internal_path)
        if relative_path is None:
            return None
        line_start = location.line_start
        if line_start is None:
            return None
        line_end = location.line_end or line_start
        if line_end < line_start:
            return None
        return MappedEvidenceLocation(
            uri=safe_join_viking_uri(self._resource_uri, relative_path),
            relative_path=relative_path,
            line_start=line_start,
            line_end=line_end,
            column_start=location.column_start,
            column_end=location.column_end,
        )

    def map_path(self, raw_path: str) -> str | None:
        """Map a provider path candidate to a normalized workspace-relative path."""

        if _is_unsafe_path_text(raw_path):
            return None
        active = self._active_workspace
        if not active.is_dir():
            return None
        raw = raw_path.strip()
        if Path(raw).is_absolute():
            candidate = Path(raw).expanduser().resolve(strict=False)
        else:
            rel = _safe_relative_candidate(raw)
            if rel is None:
                return None
            candidate = (active / rel).resolve(strict=False)
        try:
            relative = candidate.relative_to(active)
        except ValueError:
            return None
        if not candidate.is_file():
            return None
        relative_path = relative.as_posix()
        if _is_filtered_snapshot_path(relative_path):
            return None
        return relative_path


def validate_strict_resource_uri(resource_uri: str) -> str:
    """Validate Story 3.3's strict ``viking://resources/...`` service boundary."""

    if (
        not isinstance(resource_uri, str)
        or not resource_uri
        or len(resource_uri) > MAX_RESOURCE_URI_LENGTH
    ):
        _raise_invalid_resource_uri()
    if "\\" in resource_uri or _contains_encoded_separator(resource_uri):
        _raise_invalid_resource_uri()
    parsed = urlsplit(resource_uri)
    if (
        parsed.scheme != "viking"
        or parsed.netloc != "resources"
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith("/")
        or parsed.path == "/"
    ):
        _raise_invalid_resource_uri()
    parts = parsed.path.split("/")[1:]
    if any(not part for part in parts):
        _raise_invalid_resource_uri()
    for part in parts:
        decoded = _decode_repeated(part)
        if (
            decoded in {"", ".", ".."}
            or _contains_encoded_separator(decoded)
            or "/" in decoded
            or "\\" in decoded
        ):
            _raise_invalid_resource_uri()
    return resource_uri


def truncate_snippet_lines(snippet: str | None, *, max_lines: int) -> tuple[str | None, bool]:
    """Bound a provider-normalized snippet by line count."""

    if snippet is None:
        return None, False
    lines = snippet.splitlines()
    if len(lines) <= max_lines:
        return snippet, False
    return "\n".join(lines[:max_lines]), True


def _safe_relative_candidate(raw_path: str) -> PurePosixPath | None:
    if raw_path.startswith(("/", "\\")) or _WINDOWS_DRIVE_RE.match(raw_path):
        return None
    if "?" in raw_path or "#" in raw_path:
        return None
    parts = PurePosixPath(raw_path).parts
    if any(part in {"", ".", ".."} for part in parts):
        return None
    for part in parts:
        decoded = _decode_repeated(part)
        if (
            decoded in {"", ".", ".."}
            or _contains_encoded_separator(decoded)
            or "/" in decoded
            or "\\" in decoded
        ):
            return None
    if _is_filtered_snapshot_parts(parts):
        return None
    return PurePosixPath(*parts)


def _is_unsafe_path_text(raw_path: str) -> bool:
    if not raw_path or raw_path != raw_path.strip():
        return True
    if "\\" in raw_path or _contains_encoded_separator(raw_path):
        return True
    return bool(_WINDOWS_DRIVE_RE.match(raw_path))


def _is_filtered_snapshot_path(relative_path: str) -> bool:
    return _is_filtered_snapshot_parts(PurePosixPath(relative_path).parts)


def _is_filtered_snapshot_parts(parts: tuple[str, ...]) -> bool:
    if not parts:
        return True
    name = parts[-1]
    if ".codegraph" in parts:
        return True
    if any(part in GENERATED_DIR_NAMES for part in parts):
        return True
    if any(part in BUILD_CACHE_DIR_NAMES for part in parts):
        return True
    return name in GENERATED_FILE_NAMES or name.startswith(".exact.ovlock.")


def _contains_encoded_separator(value: str) -> bool:
    text = value
    for _ in range(3):
        if _ENCODED_SEPARATOR_RE.search(text):
            return True
        decoded = unquote(text)
        if decoded == text:
            return False
        text = decoded
    return False


def _decode_repeated(value: str) -> str:
    decoded = value
    for _ in range(3):
        next_value = unquote(decoded)
        if next_value == decoded:
            return decoded
        decoded = next_value
    return decoded


def _raise_invalid_resource_uri() -> None:
    raise ValueError("invalid code intelligence resource URI")
