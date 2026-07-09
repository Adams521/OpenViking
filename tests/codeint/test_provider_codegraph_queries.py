# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, TypedDict

import pytest
from pydantic import ValidationError

from openviking.codeint import CodeIndexService, CodeIndexStatus
from openviking.codeint.providers import (
    CodegraphProvider,
    CodeIntelligenceProvider,
    ProviderQueryOperation,
    ProviderQueryRequest,
    ProviderQueryResult,
)
from openviking.codeint.providers.codegraph import CodegraphCommandResult

FIXTURE_DIR = Path(__file__).parent / "providers" / "fixtures"
UNSAFE_STRINGS = [
    "/home/adams",
    "/tmp/openviking-upload",
    "active/workspace",
    "builds/",
    "/.codegraph",
    "metadata.json",
    "build.lock",
    "stderr",
    "Traceback",
]


class QueryRequestKwargs(TypedDict, total=False):
    query: str
    symbol: str
    kind: str
    limit: int
    depth: int


class FakeRunner:
    def __init__(self, results: Iterable[CodegraphCommandResult]) -> None:
        self.results = list(results)
        self.commands: list[tuple[str, ...]] = []

    def __call__(self, args: tuple[str, ...]) -> CodegraphCommandResult:
        self.commands.append(args)
        assert self.results, f"unexpected command: {args}"
        return self.results.pop(0)


def make_workspace(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "code_indexes"
    workspace = root / "acct" / "res" / "active" / "workspace"
    workspace.mkdir(parents=True)
    return root, workspace


def make_staging_workspace(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "code_indexes"
    workspace = root / "acct" / "res" / "builds" / "build-1" / "workspace"
    workspace.mkdir(parents=True)
    return root, workspace


def result(stdout: str = "", *, returncode: int = 0, stderr: str = "") -> CodegraphCommandResult:
    return CodegraphCommandResult(returncode=returncode, stdout=stdout, stderr=stderr)


def fixture(name: str, **replacements: Path) -> str:
    text = (FIXTURE_DIR / name).read_text(encoding="utf-8")
    for key, value in replacements.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def query_request(
    root: Path,
    workspace: Path,
    *,
    query: str | None = None,
    symbol: str | None = None,
    kind: str | None = None,
    limit: int | None = None,
    depth: int | None = None,
) -> ProviderQueryRequest:
    return ProviderQueryRequest(
        code_index_root=root,
        workspace_path=workspace,
        query=query,
        symbol=symbol,
        kind=kind,
        limit=limit,
        depth=depth,
    )


def assert_no_unsafe_strings(value: object) -> None:
    dumped = str(value)
    for unsafe in UNSAFE_STRINGS:
        assert unsafe not in dumped


def test_provider_query_models_forbid_unknown_fields_and_status_uses_readiness_boundary(
    tmp_path: Path,
):
    root, workspace = make_workspace(tmp_path)

    with pytest.raises(ValidationError, match="unexpected"):
        ProviderQueryRequest.model_validate(
            {
                "code_index_root": root,
                "workspace_path": workspace,
                "query": "CodegraphProvider",
                "unexpected": True,
            }
        )
    with pytest.raises(ValidationError, match="raw"):
        ProviderQueryResult.model_validate(
            {
                "operation": "symbols",
                "status": "ready",
                "raw": {"provider": "payload"},
            }
        )

    protocol_members = CodeIntelligenceProvider.__dict__
    assert "probe" in protocol_members
    assert "build" in protocol_members
    assert "symbols" in protocol_members
    assert "definition" in protocol_members
    assert "callers" in protocol_members
    assert "callees" in protocol_members
    assert "impact" in protocol_members
    assert "status" not in protocol_members
    assert "read_query_readiness" in CodeIndexService.__dict__


def test_symbols_runs_json_query_and_returns_normalized_nodes(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner([result(fixture("query_symbols.json", workspace=workspace))])
    provider = CodegraphProvider(runner=runner)

    query = provider.symbols(
        query_request(
            root,
            workspace,
            query="CodegraphProvider",
            kind="class",
            limit=5,
        )
    )

    assert query.operation is ProviderQueryOperation.SYMBOLS
    assert query.status is CodeIndexStatus.READY
    assert query.last_error is None
    assert [node.qualified_name for node in query.nodes] == [
        "openviking.codeint.providers.codegraph.CodegraphProvider",
        "openviking.codeint.providers.base.CodeIntelligenceProvider",
    ]
    assert query.nodes[0].location is not None
    assert query.nodes[0].location.internal_path == "openviking/codeint/providers/codegraph.py"
    assert query.nodes[0].location.line_start == 71
    assert query.nodes[0].score == 0.98
    assert runner.commands == [
        (
            "codegraph",
            "query",
            "CodegraphProvider",
            "-p",
            str(workspace),
            "-j",
            "-k",
            "class",
            "-l",
            "5",
        )
    ]
    assert_no_unsafe_strings(query.model_dump(mode="json", exclude_none=True))


def test_symbols_accepts_zero_based_codegraph_columns(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result(
                f"""
                [
                  {{
                    "node": {{
                      "kind": "function",
                      "name": "main",
                      "qualifiedName": "main",
                      "filePath": "{workspace}/src/sample/__init__.py",
                      "language": "python",
                      "startLine": 1,
                      "endLine": 3,
                      "startColumn": 0,
                      "endColumn": 49
                    }},
                    "score": 79.98
                  }}
                ]
                """
            )
        ]
    )
    provider = CodegraphProvider(runner=runner)

    query = provider.symbols(query_request(root, workspace, query="main"))

    assert query.status is CodeIndexStatus.READY
    assert query.last_error is None
    assert query.nodes[0].location is not None
    assert query.nodes[0].location.column_start == 1
    assert query.nodes[0].location.column_end == 49


def test_symbols_parses_success_json_before_text_error_classification(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    snippet = "not found and uninitialized are source text, not provider errors"
    runner = FakeRunner(
        [
            result(
                json.dumps(
                    [
                        {
                            "node": {
                                "kind": "function",
                                "name": "contains_error_words",
                                "qualifiedName": "demo.contains_error_words",
                                "filePath": str(workspace / "src" / "demo.py"),
                                "language": "python",
                                "lineStart": 3,
                                "lineEnd": 5,
                                "snippet": snippet,
                            },
                            "score": 0.91,
                        }
                    ]
                )
            )
        ]
    )
    provider = CodegraphProvider(runner=runner)

    query = provider.symbols(query_request(root, workspace, query="contains_error_words"))

    assert query.status is CodeIndexStatus.READY
    assert query.last_error is None
    assert query.nodes[0].snippet == snippet


def test_definition_uses_query_json_and_keeps_exact_candidates(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner([result(fixture("query_definition.json", workspace=workspace))])
    provider = CodegraphProvider(runner=runner)

    query = provider.definition(query_request(root, workspace, symbol="CodegraphProvider"))

    assert query.operation is ProviderQueryOperation.DEFINITION
    assert query.status is CodeIndexStatus.READY
    assert [node.name for node in query.nodes] == ["CodegraphProvider"]
    assert query.nodes[0].qualified_name == "openviking.codeint.providers.codegraph.CodegraphProvider"
    assert runner.commands == [
        ("codegraph", "query", "CodegraphProvider", "-p", str(workspace), "-j")
    ]


def test_callers_and_callees_parse_nodes_and_edges(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result(fixture("callers.json", workspace=workspace)),
            result(fixture("callees.json", workspace=workspace)),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    callers = provider.callers(query_request(root, workspace, symbol="CodegraphProvider", limit=3))
    callees = provider.callees(query_request(root, workspace, symbol="build_for_resource", limit=4))

    assert callers.operation is ProviderQueryOperation.CALLERS
    assert callers.nodes[0].qualified_name == "tests.codeint.test_provider_codegraph.test_build_runs_init_only_for_canonical_staging_workspace"
    assert callers.edges[0].relationship == "calls"
    assert callers.edges[0].target_qualified_name == "openviking.codeint.providers.codegraph.CodegraphProvider"
    assert callees.operation is ProviderQueryOperation.CALLEES
    assert callees.nodes[0].qualified_name == "openviking.codeint.providers.codegraph.CodegraphProvider.build"
    assert callees.edges[0].source_qualified_name == "openviking.codeint.lifecycle.CodeIndexBuildLifecycle.build_for_resource"
    assert runner.commands == [
        ("codegraph", "callers", "CodegraphProvider", "-p", str(workspace), "-j", "-l", "3"),
        ("codegraph", "callees", "build_for_resource", "-p", str(workspace), "-j", "-l", "4"),
    ]


def test_impact_passes_depth_and_retains_counts(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner([result(fixture("impact.json", workspace=workspace))])
    provider = CodegraphProvider(runner=runner)

    query = provider.impact(query_request(root, workspace, symbol="CodegraphProvider", depth=2))

    assert query.operation is ProviderQueryOperation.IMPACT
    assert query.status is CodeIndexStatus.READY
    assert query.node_count == 3
    assert query.edge_count == 2
    assert query.provider_metadata == {"depth": 2}
    assert [node.qualified_name for node in query.nodes] == [
        "openviking.codeint.providers.codegraph.CodegraphProvider",
        "tests.codeint.test_provider_codegraph.test_provider_package_exports_only_stable_boundary_names",
    ]
    assert runner.commands == [
        ("codegraph", "impact", "CodegraphProvider", "-p", str(workspace), "-j", "-d", "2")
    ]


@pytest.mark.parametrize(
    ("method_name", "request_kwargs", "fixture_name"),
    [
        ("symbols", {"query": "CodegraphProvider"}, "query_symbols.json"),
        ("definition", {"symbol": "CodegraphProvider"}, "query_definition.json"),
        ("callers", {"symbol": "CodegraphProvider"}, "callers.json"),
        ("callees", {"symbol": "build_for_resource"}, "callees.json"),
        ("impact", {"symbol": "CodegraphProvider"}, "impact.json"),
    ],
)
def test_query_methods_sanitize_non_json_text_errors(
    tmp_path: Path,
    method_name: str,
    request_kwargs: QueryRequestKwargs,
    fixture_name: str,
):
    del fixture_name
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result(
                "Traceback: failed in /home/adams/.openviking/code_indexes/acct/res/active/workspace/.codegraph\n",
                returncode=1,
                stderr="stderr: /tmp/openviking-upload/build.lock",
            )
        ]
    )
    provider = CodegraphProvider(runner=runner)

    query = getattr(provider, method_name)(query_request(root, workspace, **request_kwargs))

    assert query.status is CodeIndexStatus.FAILED
    assert query.last_error is not None
    assert query.last_error.code == "provider_query_failed"
    assert_no_unsafe_strings(query.last_error.model_dump(mode="json", exclude_none=True))


@pytest.mark.parametrize(
    ("method_name", "request_kwargs"),
    [
        ("symbols", {"query": "CodegraphProvider"}),
        ("definition", {"symbol": "CodegraphProvider"}),
        ("callers", {"symbol": "CodegraphProvider"}),
        ("callees", {"symbol": "build_for_resource"}),
        ("impact", {"symbol": "CodegraphProvider"}),
    ],
)
def test_query_methods_sanitize_zero_exit_non_json(
    tmp_path: Path,
    method_name: str,
    request_kwargs: QueryRequestKwargs,
):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner([result(fixture("malformed_json.txt"))])
    provider = CodegraphProvider(runner=runner)

    query = getattr(provider, method_name)(query_request(root, workspace, **request_kwargs))

    assert query.status is CodeIndexStatus.FAILED
    assert query.last_error is not None
    assert query.last_error.code == "provider_json_parse_failed"
    assert_no_unsafe_strings(query.last_error.model_dump(mode="json", exclude_none=True))


@pytest.mark.parametrize(
    ("method_name", "request_kwargs"),
    [
        ("symbols", {"query": "MissingSymbol"}),
        ("definition", {"symbol": "MissingSymbol"}),
        ("callers", {"symbol": "MissingSymbol"}),
        ("callees", {"symbol": "MissingSymbol"}),
        ("impact", {"symbol": "MissingSymbol"}),
    ],
)
def test_query_methods_normalize_not_found_text(
    tmp_path: Path,
    method_name: str,
    request_kwargs: QueryRequestKwargs,
):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result(
                fixture("not_found.txt"),
                returncode=1,
                stderr=f"stderr: Traceback at {workspace}/.codegraph/codegraph.db",
            )
        ]
    )
    provider = CodegraphProvider(runner=runner)

    query = getattr(provider, method_name)(query_request(root, workspace, **request_kwargs))

    assert query.status is CodeIndexStatus.FAILED
    assert query.last_error is not None
    assert query.last_error.code == "provider_not_found"
    assert_no_unsafe_strings(query.last_error.model_dump(mode="json", exclude_none=True))


def test_query_methods_reject_unsupported_json_shapes(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner([result('{"results": [{"node": {"name": "MissingPath"}}]}')])
    provider = CodegraphProvider(runner=runner)

    query = provider.symbols(query_request(root, workspace, query="MissingPath"))

    assert query.status is CodeIndexStatus.FAILED
    assert query.last_error is not None
    assert query.last_error.code == "provider_json_shape_invalid"


def test_query_methods_normalize_invalid_location_numbers(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result(
                f"""
                [
                  {{
                    "node": {{
                      "kind": "function",
                      "name": "InvalidLocation",
                      "qualifiedName": "demo.InvalidLocation",
                      "filePath": "{workspace}/src/demo.py",
                      "lineStart": 0,
                      "lineEnd": -2,
                      "columnStart": -1,
                      "columnEnd": 0
                    }}
                  }}
                ]
                """
            )
        ]
    )
    provider = CodegraphProvider(runner=runner)

    query = provider.symbols(query_request(root, workspace, query="InvalidLocation"))

    assert query.status is CodeIndexStatus.FAILED
    assert query.last_error is not None
    assert query.last_error.code == "provider_json_shape_invalid"


def test_query_methods_reject_staging_workspace_without_command(tmp_path: Path):
    root, workspace = make_staging_workspace(tmp_path)
    runner = FakeRunner([result(fixture("query_symbols.json", workspace=workspace))])
    provider = CodegraphProvider(runner=runner)

    query = provider.symbols(query_request(root, workspace, query="CodegraphProvider"))

    assert query.status is CodeIndexStatus.INCOMPATIBLE
    assert query.last_error is not None
    assert query.last_error.code == "provider_workspace_outside_ov"
    assert runner.commands == []


def test_query_methods_reject_paths_outside_ov_workspace(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner([result(fixture("query_outside_workspace.json", workspace=workspace))])
    provider = CodegraphProvider(runner=runner)

    query = provider.symbols(query_request(root, workspace, query="Unsafe"))

    assert query.status is CodeIndexStatus.INCOMPATIBLE
    assert query.last_error is not None
    assert query.last_error.code == "provider_workspace_outside_ov"
    assert_no_unsafe_strings(query.last_error.model_dump(mode="json", exclude_none=True))
