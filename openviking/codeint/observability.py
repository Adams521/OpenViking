"""Safe Code Intelligence observability helpers."""

from __future__ import annotations

import logging
import re
from typing import Any

from openviking.codeint.models import (
    CodeIndexLastError,
    CodeIndexStatus,
    ExternalCodeIndexStatus,
    is_safe_codeint_external_text,
    sanitize_code_index_last_error,
    sanitize_code_index_status,
)
from openviking.observability.context import get_root_observability_context
from openviking.telemetry.context import get_current_telemetry

CODE_INDEX_BUILD_FAILED_EVENT = "code_index_build_failed"
CODE_INTELLIGENCE_QUERY_FALLBACK_EVENT = "code_intelligence_query_fallback"

_SAFE_OBSERVABILITY_SCALAR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+-]{0,127}$")
_SAFE_METRIC_LABEL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_:-]{0,63}$")
_ALLOWED_EVENTS = frozenset(
    {
        CODE_INDEX_BUILD_FAILED_EVENT,
        CODE_INTELLIGENCE_QUERY_FALLBACK_EVENT,
    }
)
_ALLOWED_STATUSES = frozenset(status.value for status in CodeIndexStatus)
_ALLOWED_PROVIDERS = frozenset({"codegraph"})
_ALLOWED_OPERATIONS = frozenset({"symbols", "definition", "callers", "callees", "impact"})
_ALLOWED_REASONS = frozenset(
    {
        "code_index_missing",
        "code_index_building",
        "code_index_stale",
        "code_index_failed",
        "provider_incompatible",
        "provider_query_failed",
    }
)


def build_code_index_terminal_event_payload(
    status: ExternalCodeIndexStatus,
    *,
    account_id: str | None = None,
    duration_ms: float | None = None,
) -> dict[str, Any] | None:
    """Build the backward-compatible safe build terminal warning payload."""
    safe_status = sanitize_code_index_status(status)
    if safe_status.status not in {CodeIndexStatus.FAILED, CodeIndexStatus.INCOMPATIBLE}:
        return None
    last_error = _safe_last_error(
        safe_status.last_error,
        status=safe_status.status,
        occurred_at=safe_status.checked_at,
    )
    payload: dict[str, Any] = {
        "event": CODE_INDEX_BUILD_FAILED_EVENT,
        "resource_uri": safe_status.resource_uri,
        "account_id": account_id,
        "provider": _provider_value(safe_status.provider),
        "provider_version": _safe_observability_scalar(safe_status.provider_version),
        "schema_version": _safe_observability_scalar(safe_status.schema_version),
        "status": safe_status.status.value,
        "error_code": last_error.code,
        "error_summary": last_error.summary,
        "telemetry_id": _telemetry_id(),
        "request_id": _request_id(),
        "duration_ms": _safe_duration_ms(duration_ms),
    }
    return payload


def observe_code_index_build_terminal_failure(
    status: ExternalCodeIndexStatus,
    *,
    account_id: str | None = None,
    duration_ms: float | None = None,
    logger: logging.Logger | Any | None = None,
) -> dict[str, Any] | None:
    """Log and count a safe build terminal event if the status is terminal."""
    payload = build_code_index_terminal_event_payload(
        status,
        account_id=account_id,
        duration_ms=duration_ms,
    )
    if payload is None:
        return None
    record_code_intelligence_telemetry_event(
        event=CODE_INDEX_BUILD_FAILED_EVENT,
        status=payload["status"],
        reason=None,
        operation=None,
        provider=payload["provider"],
    )
    if logger is not None:
        logger.warning(
            "[ResourceService] Code index build terminal failure; import remains usable",
            extra=payload,
        )
    return payload


def build_code_query_fallback_event_payload(
    *,
    operation: str,
    resource_uri: str,
    account_id: str | None,
    readiness: ExternalCodeIndexStatus | None,
    index_status: CodeIndexStatus,
    provider: Any,
    fallback_mode: str | None,
    fallback_reason: str | None,
    last_error: CodeIndexLastError | None,
    checked_at: Any | None = None,
) -> dict[str, Any]:
    """Build a safe query fallback event payload."""
    safe_readiness = sanitize_code_index_status(readiness) if readiness is not None else None
    provider_version = safe_readiness.provider_version if safe_readiness is not None else None
    schema_version = safe_readiness.schema_version if safe_readiness is not None else None
    error = _query_fallback_error(
        last_error or (safe_readiness.last_error if safe_readiness is not None else None),
        index_status=index_status,
        fallback_reason=fallback_reason,
        occurred_at=checked_at,
    )
    payload: dict[str, Any] = {
        "event": CODE_INTELLIGENCE_QUERY_FALLBACK_EVENT,
        "operation": _metric_label(operation, allowed=_ALLOWED_OPERATIONS),
        "resource_uri": resource_uri,
        "account_id": account_id,
        "provider": _provider_value(provider),
        "provider_version": _safe_observability_scalar(provider_version),
        "schema_version": _safe_observability_scalar(schema_version),
        "index_status": index_status.value,
        "fallback": {
            "mode": _safe_observability_scalar(fallback_mode),
            "reason": _metric_label(fallback_reason, allowed=_ALLOWED_REASONS)
            if fallback_reason
            else None,
        },
        "error_code": error.code if error is not None else None,
        "error_summary": error.summary if error is not None else None,
        "telemetry_id": _telemetry_id(),
        "request_id": _request_id(),
    }
    return payload


def observe_code_query_fallback(
    *,
    operation: str,
    resource_uri: str,
    account_id: str | None,
    readiness: ExternalCodeIndexStatus | None,
    index_status: CodeIndexStatus,
    provider: Any,
    fallback_mode: str | None,
    fallback_reason: str | None,
    last_error: CodeIndexLastError | None,
    checked_at: Any | None = None,
    logger: logging.Logger | Any | None = None,
) -> dict[str, Any]:
    """Log and count a safe query fallback event."""
    payload = build_code_query_fallback_event_payload(
        operation=operation,
        resource_uri=resource_uri,
        account_id=account_id,
        readiness=readiness,
        index_status=index_status,
        provider=provider,
        fallback_mode=fallback_mode,
        fallback_reason=fallback_reason,
        last_error=last_error,
        checked_at=checked_at,
    )
    record_code_intelligence_telemetry_event(
        event=CODE_INTELLIGENCE_QUERY_FALLBACK_EVENT,
        status=payload["index_status"],
        reason=payload["fallback"]["reason"],
        operation=payload["operation"],
        provider=payload["provider"],
    )
    if logger is not None:
        logger.warning(
            "[CodeIntelligenceService] Code intelligence query fallback",
            extra=payload,
        )
    return payload


def record_code_intelligence_telemetry_event(
    *,
    event: str,
    status: str | None,
    reason: str | None,
    operation: str | None,
    provider: str | None,
) -> None:
    """Record bounded Code Intelligence counters into the active telemetry collector."""
    telemetry = get_current_telemetry()
    if not getattr(telemetry, "enabled", False):
        return
    labels = {
        "events": _metric_label(event, allowed=_ALLOWED_EVENTS),
        "statuses": _metric_label(status, allowed=_ALLOWED_STATUSES) if status else None,
        "reasons": _metric_label(reason, allowed=_ALLOWED_REASONS) if reason else None,
        "operations": _metric_label(operation, allowed=_ALLOWED_OPERATIONS) if operation else None,
        "providers": _metric_label(provider, allowed=_ALLOWED_PROVIDERS) if provider else None,
    }
    for group, label in labels.items():
        if label:
            telemetry.count(f"code_intelligence.{group}.{label}")


def _safe_last_error(
    last_error: CodeIndexLastError | None,
    *,
    status: CodeIndexStatus,
    occurred_at: Any | None,
) -> CodeIndexLastError:
    return sanitize_code_index_last_error(
        last_error,
        status=status,
        occurred_at=occurred_at,
    )


def _query_fallback_error(
    last_error: CodeIndexLastError | None,
    *,
    index_status: CodeIndexStatus,
    fallback_reason: str | None,
    occurred_at: Any | None,
) -> CodeIndexLastError | None:
    if last_error is None:
        return None
    status = index_status if index_status in {CodeIndexStatus.FAILED, CodeIndexStatus.INCOMPATIBLE} else CodeIndexStatus.FAILED
    sanitized = sanitize_code_index_last_error(
        last_error,
        status=status,
        occurred_at=occurred_at,
    )
    if fallback_reason == "provider_query_failed":
        return sanitized.model_copy(update={"code": "provider_query_failed"})
    return sanitized


def _safe_observability_scalar(value: Any | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or not _SAFE_OBSERVABILITY_SCALAR_RE.fullmatch(text):
        return None
    if _contains_unsafe_text(text):
        return None
    return text


def _metric_label(value: Any | None, *, allowed: frozenset[str]) -> str:
    if value is None:
        return "unknown"
    text = str(value).strip()
    if text in allowed and _SAFE_METRIC_LABEL_RE.fullmatch(text) and not _contains_unsafe_text(text):
        return text
    return "unknown"


def _provider_value(provider: Any) -> str:
    value = getattr(provider, "value", provider)
    return _metric_label(value, allowed=_ALLOWED_PROVIDERS)


def _telemetry_id() -> str | None:
    telemetry = get_current_telemetry()
    telemetry_id = getattr(telemetry, "telemetry_id", None)
    return _safe_observability_scalar(telemetry_id)


def _request_id() -> str | None:
    root = get_root_observability_context()
    if root is None:
        return None
    return _safe_observability_scalar(getattr(root, "request_id", None))


def _safe_duration_ms(duration_ms: float | None) -> float | None:
    if duration_ms is None:
        return None
    try:
        return round(max(float(duration_ms), 0.0), 3)
    except (TypeError, ValueError):
        return None


def _contains_unsafe_text(value: str) -> bool:
    return not is_safe_codeint_external_text(value)


__all__ = [
    "CODE_INDEX_BUILD_FAILED_EVENT",
    "CODE_INTELLIGENCE_QUERY_FALLBACK_EVENT",
    "build_code_index_terminal_event_payload",
    "build_code_query_fallback_event_payload",
    "observe_code_index_build_terminal_failure",
    "observe_code_query_fallback",
    "record_code_intelligence_telemetry_event",
]
