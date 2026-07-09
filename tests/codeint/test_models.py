# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

import inspect

import pytest
from pydantic import ValidationError

from openviking.codeint.models import (
    CodeIndexFallback,
    CodeIndexLastError,
    CodeIndexStatus,
    CodeIntelligenceConfig,
    CodeIntelligenceProviderName,
    ExternalCodeIndexStatus,
    InternalCodeIndexMetadata,
    normalize_code_intelligence_config,
    sanitize_code_index_metadata,
    sanitize_code_index_status,
)
from openviking.service.resource_service import ResourceService
from openviking_cli.exceptions import InvalidArgumentError


def test_code_intelligence_config_defaults_to_disabled_codegraph():
    config = CodeIntelligenceConfig()

    assert config.enabled is False
    assert config.provider is CodeIntelligenceProviderName.CODEGRAPH
    assert config.build_on_add_resource is True
    assert config.wait is True


def test_code_intelligence_config_rejects_unknown_fields_and_providers():
    with pytest_raises_validation("extra"):
        CodeIntelligenceConfig.model_validate({"enabled": True, "unknown": True})

    with pytest_raises_validation("provider"):
        CodeIntelligenceConfig.model_validate({"enabled": True, "provider": "other"})


def test_code_index_status_values_round_trip():
    for status in CodeIndexStatus:
        metadata = InternalCodeIndexMetadata(
            resource_uri="viking://resources/demo",
            status=status,
        )

        assert metadata.status is status
        assert metadata.model_dump(mode="json")["status"] == status.value


def test_external_status_is_allowlist_based():
    metadata = InternalCodeIndexMetadata(
        resource_uri="viking://resources/demo",
        provider_version="1.2.0",
        schema_version="6",
        capabilities=["symbols", "definition"],
        status=CodeIndexStatus.FAILED,
        last_error=CodeIndexLastError(
            code="provider_build_failed",
            summary="Codegraph index failed; OV search/read remain available.",
        ),
        workspace_path="/home/example/.openviking/code_indexes/demo/active/workspace",
        index_path="/home/example/.openviking/code_indexes/demo/active/.codegraph",
        source_fingerprint="sha256:internal",
        resource_revision="internal-rev",
    )

    external = ExternalCodeIndexStatus.from_internal(
        metadata,
        fallback={"mode": "ov_search"},
        warnings=["Codegraph unavailable; using OV search/read."],
        filtered_count=2,
    )
    data = external.model_dump(mode="json", exclude_none=True)

    assert data["resource_uri"] == "viking://resources/demo"
    assert data["provider"] == "codegraph"
    assert data["status"] == "failed"
    assert data["fallback"] == {"mode": "ov_search"}
    assert data["filtered_count"] == 2
    assert "workspace_path" not in data
    assert "index_path" not in data
    assert "source_fingerprint" not in data
    assert "resource_revision" not in data


def test_terminal_status_sanitizer_drops_unsafe_provider_metadata():
    metadata = InternalCodeIndexMetadata(
        resource_uri="viking://resources/demo",
        provider_version="sk-live-SECRET123",
        schema_version="TOKEN-ABC",
        capabilities=["status", "SECRET_CAP", "X.CODEGRAPH"],
        status=CodeIndexStatus.FAILED,
        last_error=CodeIndexLastError(
            code="/home/adams/raw-code",
            summary=(
                "Traceback: /tmp/openviking-upload/provider failed on STDERR "
                "%252Ecodegraph%252Factive%252Fworkspace"
            ),
        ),
        workspace_path="/home/adams/.openviking/code_indexes/demo/active/workspace",
        index_path="/home/adams/.openviking/code_indexes/demo/active/workspace/.codegraph",
    )

    sanitized_metadata = sanitize_code_index_metadata(metadata)
    external = sanitize_code_index_status(metadata)

    assert sanitized_metadata.provider_version is None
    assert sanitized_metadata.schema_version is None
    assert sanitized_metadata.capabilities == ["status"]
    assert sanitized_metadata.last_error is not None
    assert sanitized_metadata.last_error.code == "provider_build_failed"
    assert external.provider_version is None
    assert external.schema_version is None
    assert external.capabilities == ["status"]
    assert external.last_error is not None
    assert external.last_error.code == "provider_build_failed"
    dumped = str(
        {
            "metadata": sanitized_metadata.model_dump(mode="json", exclude_none=True),
            "external": external.model_dump(mode="json", exclude_none=True),
        }
    )
    folded = dumped.casefold()
    for forbidden in [
        "/home/adams",
        "/tmp/openviking-upload",
        ".codegraph",
        "Traceback",
        "stderr",
        '{"path"',
    ]:
        assert forbidden not in dumped
    for forbidden in [
        "sk-live",
        "secret",
        "token",
        "x.codegraph",
        "%2ecodegraph",
        "stderr",
    ]:
        assert forbidden not in folded


def test_external_status_fallback_rejects_internal_path_fields():
    metadata = InternalCodeIndexMetadata(resource_uri="viking://resources/demo")

    with pytest_raises_validation("workspace_path"):
        ExternalCodeIndexStatus.from_internal(
            metadata,
            fallback={
                "mode": "ov_search",
                "workspace_path": "/home/example/.openviking/code_indexes/demo",
            },
        )

    with pytest_raises_validation("index_path"):
        CodeIndexFallback.model_validate(
            {
                "mode": "ov_search",
                "index_path": "/home/example/.openviking/code_indexes/demo/.codegraph",
            }
        )


def test_normalize_code_intelligence_config_accepts_mapping_or_model():
    mapping = normalize_code_intelligence_config({"enabled": True})
    model = normalize_code_intelligence_config(mapping)
    omitted = normalize_code_intelligence_config(None)

    assert mapping.enabled is True
    assert model is mapping
    assert omitted.enabled is False


def test_resource_service_keeps_code_intelligence_separate_from_build_index():
    signature = inspect.signature(ResourceService.add_resource)

    assert signature.parameters["build_index"].default is True
    assert signature.parameters["code_intelligence"].default is None
    assert not hasattr(ResourceService, "_get_task_tracker")


def test_resource_service_rejects_code_intelligence_from_args():
    service = ResourceService()

    with pytest.raises(InvalidArgumentError, match="code_intelligence"):
        service._normalize_add_resource_args(
            {"code_intelligence": {"enabled": True}},
            watch_interval=0,
        )


class pytest_raises_validation:
    def __init__(self, expected: str) -> None:
        self.expected = expected

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        assert exc_type is ValidationError
        assert self.expected in str(exc)
        return True
