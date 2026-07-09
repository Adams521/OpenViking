# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from openviking.codeint.path_mapping import (
    CodeEvidenceBudgetPolicy,
    CodeEvidencePathMapper,
    MappedEvidenceLocation,
    truncate_snippet_lines,
    validate_strict_resource_uri,
)
from openviking.codeint.providers import ProviderCodeLocation


def test_budget_policy_and_mapped_location_are_strict():
    policy = CodeEvidenceBudgetPolicy()

    assert policy.max_snippet_lines == 120
    assert policy.max_call_chain_nodes == 30
    assert policy.max_impact_nodes == 50
    assert policy.max_result_chars == 30000

    with pytest.raises(ValidationError, match="extra"):
        CodeEvidenceBudgetPolicy.model_validate({"unexpected": True})
    with pytest.raises(ValidationError, match="internal_path"):
        MappedEvidenceLocation.model_validate(
            {
                "uri": "viking://resources/demo/src/demo.py",
                "relative_path": "src/demo.py",
                "line_start": 1,
                "line_end": 1,
                "internal_path": "/home/adams/demo.py",
            }
        )


@pytest.mark.parametrize(
    "resource_uri",
    [
        "viking://resources/demo",
        "viking://resources/demo/src",
        "viking://resources/demo repo",
    ],
)
def test_validate_strict_resource_uri_accepts_resource_scope(resource_uri: str):
    assert validate_strict_resource_uri(resource_uri) == resource_uri


@pytest.mark.parametrize(
    "resource_uri",
    [
        "resources/demo",
        "viking://resources",
        "viking://resources/",
        "viking://user/alice/resources/demo",
        "viking://temp/demo",
        "viking://resources/demo?raw=/home/adams",
        "viking://resources/demo#frag",
        "viking://resources/demo%2Fsecret",
        "viking://resources/demo%252Fsecret",
        "viking://resources/demo%5Csecret",
        "viking://resources/../demo",
        "viking://resources/%2e%2e/demo",
        "viking://resources/%252e%252e/demo",
        "viking://resources/demo//src",
        "viking://resources/demo\\src",
        "viking://resources/" + ("a" * 2049),
    ],
)
def test_validate_strict_resource_uri_rejects_unsafe_shapes(resource_uri: str):
    with pytest.raises(ValueError, match="invalid code intelligence resource URI") as exc_info:
        validate_strict_resource_uri(resource_uri)

    assert resource_uri not in str(exc_info.value)


def test_mapper_maps_relative_and_absolute_workspace_files(tmp_path: Path):
    workspace = tmp_path / "code_indexes" / "acct" / "res" / "active" / "workspace"
    source = workspace / "src" / "demo.py"
    source.parent.mkdir(parents=True)
    source.write_text("print('demo')\n", encoding="utf-8")
    mapper = CodeEvidencePathMapper(
        active_workspace=workspace,
        resource_uri="viking://resources/demo",
    )

    relative = mapper.map_location(
        ProviderCodeLocation(internal_path="src/demo.py", line_start=3, line_end=5)
    )
    absolute = mapper.map_location(
        ProviderCodeLocation(internal_path=str(source), line_start=8, line_end=9)
    )

    assert relative == MappedEvidenceLocation(
        uri="viking://resources/demo/src/demo.py",
        relative_path="src/demo.py",
        line_start=3,
        line_end=5,
    )
    assert absolute is not None
    assert absolute.uri == "viking://resources/demo/src/demo.py"
    assert absolute.relative_path == "src/demo.py"
    assert absolute.external_user_safe is True


@pytest.mark.parametrize(
    "candidate",
    [
        "/home/adams/project/src/demo.py",
        "/tmp/openviking-upload/source/src/demo.py",
        "../demo.py",
        "src/../demo.py",
        "C:/Users/adams/demo.py",
        "src\\demo.py",
        "src/%2Fsecret.py",
        "src/%252Fsecret.py",
        "%2e%2e/demo.py",
        "%252e%252e/demo.py",
        ".codegraph/index.json",
        "metadata.json",
        "build.lock",
        ".abstract.md",
        ".overview.md",
        "node_modules/pkg/index.js",
        "dist/app.js",
        "missing.py",
    ],
)
def test_mapper_filters_unsafe_generated_and_unmapped_paths(
    tmp_path: Path,
    candidate: str,
):
    workspace = tmp_path / "code_indexes" / "acct" / "res" / "active" / "workspace"
    workspace.mkdir(parents=True)
    for rel in [
        ".codegraph/index.json",
        "metadata.json",
        "build.lock",
        ".abstract.md",
        ".overview.md",
        "node_modules/pkg/index.js",
        "dist/app.js",
    ]:
        path = workspace / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("unsafe\n", encoding="utf-8")
    mapper = CodeEvidencePathMapper(
        active_workspace=workspace,
        resource_uri="viking://resources/demo",
    )

    assert mapper.map_location(
        ProviderCodeLocation(internal_path=candidate, line_start=1, line_end=1)
    ) is None


def test_mapper_filters_symlink_escapes(tmp_path: Path):
    workspace = tmp_path / "code_indexes" / "acct" / "res" / "active" / "workspace"
    workspace.mkdir(parents=True)
    outside = tmp_path / "checkout" / "secret.py"
    outside.parent.mkdir()
    outside.write_text("secret\n", encoding="utf-8")
    (workspace / "linked.py").symlink_to(outside)
    mapper = CodeEvidencePathMapper(
        active_workspace=workspace,
        resource_uri="viking://resources/demo",
    )

    assert mapper.map_location(
        ProviderCodeLocation(internal_path="linked.py", line_start=1, line_end=1)
    ) is None


def test_truncate_snippet_lines_reports_truncation():
    snippet = "\n".join(f"line {index}" for index in range(130))

    truncated, was_truncated = truncate_snippet_lines(snippet, max_lines=120)

    assert was_truncated is True
    assert truncated is not None
    assert len(truncated.splitlines()) == 120
    assert "line 120" not in truncated
