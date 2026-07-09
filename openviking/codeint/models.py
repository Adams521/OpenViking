"""Stable Code Intelligence V1 data models."""

from __future__ import annotations

import re
from datetime import datetime
from enum import Enum
from typing import Any, Mapping
from urllib.parse import unquote

from pydantic import BaseModel, ConfigDict, Field


class CodeIntelligenceProviderName(str, Enum):
    """Supported code intelligence provider names."""

    CODEGRAPH = "codegraph"


class CodeIndexStatus(str, Enum):
    """Lifecycle state for a per-resource code intelligence index."""

    MISSING = "missing"
    BUILDING = "building"
    READY = "ready"
    STALE = "stale"
    FAILED = "failed"
    INCOMPATIBLE = "incompatible"


class CodeIntelligenceConfig(BaseModel):
    """Provider-neutral code intelligence enablement options."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    provider: CodeIntelligenceProviderName = CodeIntelligenceProviderName.CODEGRAPH
    build_on_add_resource: bool = True
    wait: bool = True


class CodeIndexLastError(BaseModel):
    """Sanitized code index error summary safe for external status responses."""

    model_config = ConfigDict(extra="forbid")

    code: str
    summary: str
    occurred_at: datetime | None = None


class CodeIndexFallback(BaseModel):
    """Structured fallback summary safe for external status responses."""

    model_config = ConfigDict(extra="forbid")

    mode: str
    reason: str | None = None
    operation: str | None = None


class InternalCodeIndexMetadata(BaseModel):
    """Internal per-resource code index metadata.

    Internal paths may be stored here for service-side lifecycle use, but they must
    never be serialized directly to untrusted surfaces.
    """

    model_config = ConfigDict(extra="forbid")

    resource_uri: str
    account_id: str = "default"
    provider: CodeIntelligenceProviderName = CodeIntelligenceProviderName.CODEGRAPH
    provider_version: str | None = None
    schema_version: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    status: CodeIndexStatus = CodeIndexStatus.MISSING
    source_fingerprint: str | None = None
    resource_revision: str | None = None
    built_at: datetime | None = None
    checked_at: datetime | None = None
    last_error: CodeIndexLastError | None = None
    workspace_path: str | None = None
    index_path: str | None = None


class ExternalCodeIndexStatus(BaseModel):
    """Allowlist-based status DTO for HTTP, MCP, Bot, and stable CLI output."""

    model_config = ConfigDict(extra="forbid")

    resource_uri: str
    provider: CodeIntelligenceProviderName = CodeIntelligenceProviderName.CODEGRAPH
    provider_version: str | None = None
    schema_version: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    status: CodeIndexStatus = CodeIndexStatus.MISSING
    built_at: datetime | None = None
    checked_at: datetime | None = None
    last_error: CodeIndexLastError | None = None
    fallback: CodeIndexFallback | None = None
    warnings: list[str] = Field(default_factory=list)
    filtered_count: int | None = None

    @classmethod
    def from_internal(
        cls,
        metadata: InternalCodeIndexMetadata,
        *,
        fallback: CodeIndexFallback | Mapping[str, Any] | None = None,
        warnings: list[str] | None = None,
        filtered_count: int | None = None,
    ) -> "ExternalCodeIndexStatus":
        """Build external status from internal metadata using an explicit allowlist."""
        normalized_fallback = (
            fallback
            if fallback is None or isinstance(fallback, CodeIndexFallback)
            else CodeIndexFallback.model_validate(fallback)
        )

        return cls(
            resource_uri=metadata.resource_uri,
            provider=metadata.provider,
            provider_version=metadata.provider_version,
            schema_version=metadata.schema_version,
            capabilities=list(metadata.capabilities),
            status=metadata.status,
            built_at=metadata.built_at,
            checked_at=metadata.checked_at,
            last_error=metadata.last_error,
            fallback=normalized_fallback,
            warnings=list(warnings or []),
            filtered_count=filtered_count,
        )


_SAFE_ERROR_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,127}$")
_SAFE_PROVIDER_METADATA_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+-]{0,63}$")
_WINDOWS_ABSOLUTE_PATH_RE = re.compile(r"[A-Za-z]:[\\/][^\s]+")
_POSIX_SENSITIVE_PATH_RE = re.compile(
    r"(^|[\s=:\"'])/(home|tmp|var|private|users|root|mnt|opt|workspace|workspaces)\b",
    re.IGNORECASE,
)
_UNSAFE_TEXT_MARKERS = (
    ".codegraph",
    "active/workspace",
    "builds/",
    "metadata.json",
    "build.lock",
    "traceback",
    "stderr",
    "stdout",
    "stack trace",
    "stacktrace",
)
_CREDENTIAL_LIKE_TEXT_RE = re.compile(
    r"(sk-[a-z0-9][a-z0-9_-]{2,}|api[_-]?key|token|secret|password|bearer)",
    re.IGNORECASE,
)
_TERMINAL_CODE_INDEX_WARNING = (
    "Code graph intelligence is unavailable for this resource; "
    "OpenViking search/read remain available."
)
_DEFAULT_TERMINAL_ERROR_CODES = {
    CodeIndexStatus.FAILED: "provider_build_failed",
    CodeIndexStatus.INCOMPATIBLE: "provider_incompatible",
}
_STALE_CODE_INDEX_WARNING = (
    "Code graph intelligence is stale for this resource; "
    "OpenViking search/read remain available."
)
_STALE_ERROR_CODE_ALLOWLIST = frozenset(
    {
        "code_index_stale",
        "resource_revision_changed",
        "source_fingerprint_changed",
    }
)
_TERMINAL_ERROR_CODE_ALLOWLIST = frozenset(
    {
        "code_index_lifecycle_failed",
        "promotion_failed",
        "provider_binary_missing",
        "provider_build_failed",
        "provider_capability_missing",
        "provider_index_missing",
        "provider_incompatible",
        "provider_json_parse_failed",
        "provider_json_shape_invalid",
        "provider_not_found",
        "provider_query_failed",
        "provider_query_input_missing",
        "provider_schema_incompatible",
        "provider_schema_unsupported",
        "provider_status_failed",
        "provider_uninitialized",
        "provider_version_failed",
        "provider_version_unsupported",
        "provider_workspace_outside_ov",
        "provider_workspace_path_missing",
        "resource_uri_missing",
        "snapshot_materialization_failed",
    }
)


def sanitize_code_index_last_error(
    last_error: CodeIndexLastError | None,
    *,
    status: CodeIndexStatus,
    occurred_at: datetime | None = None,
) -> CodeIndexLastError:
    """Return a last_error safe for metadata, response, and warning-log surfaces."""
    default_code = _DEFAULT_TERMINAL_ERROR_CODES.get(status, "code_index_unavailable")
    raw_code = last_error.code if last_error is not None else None
    code = (
        raw_code
        if (
            isinstance(raw_code, str)
            and raw_code in _TERMINAL_ERROR_CODE_ALLOWLIST
            and _SAFE_ERROR_CODE_RE.fullmatch(raw_code)
        )
        else default_code
    )
    return CodeIndexLastError(
        code=code,
        summary=_TERMINAL_CODE_INDEX_WARNING,
        occurred_at=(last_error.occurred_at if last_error and last_error.occurred_at else occurred_at),
    )


def sanitize_code_index_metadata(
    metadata: InternalCodeIndexMetadata,
    *,
    occurred_at: datetime | None = None,
) -> InternalCodeIndexMetadata:
    """Normalize internal metadata before persistence on non-ready external surfaces."""
    if metadata.status not in {CodeIndexStatus.FAILED, CodeIndexStatus.INCOMPATIBLE}:
        if metadata.status is not CodeIndexStatus.STALE:
            return metadata
        return metadata.model_copy(
            update={
                "provider_version": _safe_provider_metadata_value(metadata.provider_version),
                "schema_version": _safe_provider_metadata_value(metadata.schema_version),
                "capabilities": _safe_provider_capabilities(metadata.capabilities),
                "last_error": _sanitize_stale_last_error(
                    metadata.last_error,
                    occurred_at=occurred_at,
                ),
                "workspace_path": None,
                "index_path": None,
            }
        )
    return metadata.model_copy(
        update={
            "provider_version": _safe_provider_metadata_value(metadata.provider_version),
            "schema_version": _safe_provider_metadata_value(metadata.schema_version),
            "capabilities": _safe_provider_capabilities(metadata.capabilities),
            "last_error": sanitize_code_index_last_error(
                metadata.last_error,
                status=metadata.status,
                occurred_at=occurred_at,
            ),
            "workspace_path": None,
            "index_path": None,
        }
    )


def sanitize_code_index_status(
    status: ExternalCodeIndexStatus | InternalCodeIndexMetadata,
) -> ExternalCodeIndexStatus:
    """Build a user-safe external code index status with terminal warnings."""
    external = (
        ExternalCodeIndexStatus.from_internal(status)
        if isinstance(status, InternalCodeIndexMetadata)
        else status
    )
    if external.status in {CodeIndexStatus.FAILED, CodeIndexStatus.INCOMPATIBLE}:
        return external.model_copy(
            update={
                "provider_version": _safe_provider_metadata_value(external.provider_version),
                "schema_version": _safe_provider_metadata_value(external.schema_version),
                "capabilities": _safe_provider_capabilities(external.capabilities),
                "last_error": sanitize_code_index_last_error(
                    external.last_error,
                    status=external.status,
                    occurred_at=external.checked_at,
                ),
                "warnings": [_TERMINAL_CODE_INDEX_WARNING],
            }
        )
    if external.status is CodeIndexStatus.STALE:
        return external.model_copy(
            update={
                "provider_version": _safe_provider_metadata_value(external.provider_version),
                "schema_version": _safe_provider_metadata_value(external.schema_version),
                "capabilities": _safe_provider_capabilities(external.capabilities),
                "last_error": _sanitize_stale_last_error(
                    external.last_error,
                    occurred_at=external.checked_at,
                ),
                "warnings": [
                    warning for warning in external.warnings if _is_safe_external_text(warning)
                ],
            }
        )
    return external.model_copy(
        update={
            "provider_version": _safe_provider_metadata_value(external.provider_version),
            "schema_version": _safe_provider_metadata_value(external.schema_version),
            "capabilities": _safe_provider_capabilities(external.capabilities),
            "warnings": [
                warning for warning in external.warnings if _is_safe_external_text(warning)
            ],
        }
    )


def is_safe_codeint_external_text(value: str) -> bool:
    """Return whether text is safe for external Code Intelligence surfaces."""
    return _is_safe_external_text(value)


def _is_safe_external_text(value: str) -> bool:
    redaction_view = _redaction_view(value)
    if _WINDOWS_ABSOLUTE_PATH_RE.search(value) or _WINDOWS_ABSOLUTE_PATH_RE.search(
        redaction_view
    ):
        return False
    if _POSIX_SENSITIVE_PATH_RE.search(value) or _POSIX_SENSITIVE_PATH_RE.search(
        redaction_view
    ):
        return False
    if _CREDENTIAL_LIKE_TEXT_RE.search(redaction_view):
        return False
    return not any(marker in redaction_view for marker in _UNSAFE_TEXT_MARKERS)


def _redaction_view(value: str) -> str:
    text = value
    for _ in range(4):
        decoded = unquote(text)
        if decoded == text:
            break
        text = decoded
    return text.casefold()


def _safe_provider_metadata_value(value: str | None) -> str | None:
    if value is None:
        return None
    if _SAFE_PROVIDER_METADATA_RE.fullmatch(value) and _is_safe_external_text(value):
        return value
    return None


def _safe_provider_capabilities(values: list[str]) -> list[str]:
    return [
        value
        for value in values
        if _SAFE_PROVIDER_METADATA_RE.fullmatch(value) and _is_safe_external_text(value)
    ]


def _sanitize_stale_last_error(
    last_error: CodeIndexLastError | None,
    *,
    occurred_at: datetime | None = None,
) -> CodeIndexLastError:
    raw_code = last_error.code if last_error is not None else None
    code = (
        raw_code
        if (
            isinstance(raw_code, str)
            and raw_code in _STALE_ERROR_CODE_ALLOWLIST
            and _SAFE_ERROR_CODE_RE.fullmatch(raw_code)
        )
        else "code_index_stale"
    )
    return CodeIndexLastError(
        code=code,
        summary=_STALE_CODE_INDEX_WARNING,
        occurred_at=(last_error.occurred_at if last_error and last_error.occurred_at else occurred_at),
    )


def normalize_code_intelligence_config(
    value: CodeIntelligenceConfig | Mapping[str, Any] | None,
) -> CodeIntelligenceConfig:
    """Normalize optional service-facing code intelligence options."""

    if value is None:
        return CodeIntelligenceConfig()
    if isinstance(value, CodeIntelligenceConfig):
        return value
    return CodeIntelligenceConfig.model_validate(value)
