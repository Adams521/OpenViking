# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from pydantic import ValidationError

from openviking.codeint.models import CodeIndexStatus
from openviking.codeint.providers import (
    CodegraphProvider,
    ProviderBuildRequest,
    ProviderProbe,
)
from openviking.codeint.providers.codegraph import CodegraphCommandResult

FIXTURE_DIR = Path(__file__).parent / "providers" / "fixtures"
TOP_LEVEL_HELP = """Usage: codegraph [options] [command]

Commands:
  status [options] [path]        Show index status and statistics
  query [options] <search>       Search for symbols in the codebase
  callers [options] <symbol>     Find all functions/methods that call a symbol
  callees [options] <symbol>     Find all functions/methods called by a symbol
  impact [options] <symbol>      Analyze what code is affected by a symbol
"""


class FakeRunner:
    def __init__(self, results: Iterable[CodegraphCommandResult]) -> None:
        self.results = list(results)
        self.commands: list[tuple[str, ...]] = []

    def __call__(self, args: tuple[str, ...]) -> CodegraphCommandResult:
        self.commands.append(args)
        assert self.results, f"unexpected command: {args}"
        return self.results.pop(0)


def make_workspace(tmp_path: Path, *, staging: bool = False) -> tuple[Path, Path]:
    root = tmp_path / "code_indexes"
    workspace = (
        root / "acct" / "res" / "builds" / "build-1" / "workspace"
        if staging
        else root / "acct" / "res" / "active" / "workspace"
    )
    workspace.mkdir(parents=True)
    return root, workspace


def result(stdout: str = "", *, returncode: int = 0, stderr: str = "") -> CodegraphCommandResult:
    return CodegraphCommandResult(returncode=returncode, stdout=stdout, stderr=stderr)


def fixture(name: str, **replacements: Path) -> str:
    text = (FIXTURE_DIR / name).read_text(encoding="utf-8")
    for key, value in replacements.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def assert_safe_error(probe: ProviderProbe, *forbidden: str) -> None:
    assert probe.last_error is not None
    summary = probe.last_error.summary
    for value in forbidden:
        assert value not in summary
    assert "Traceback" not in summary


def command_help(command: str, *, json: bool = True) -> str:
    json_option = "  -j, --json            Output as JSON\n" if json else ""
    return f"""Usage: codegraph {command} [options] <symbol>

Options:
{json_option}  -h, --help            display help for command
"""


def test_provider_probe_model_forbids_unknown_fields():
    try:
        ProviderProbe.model_validate(
            {
                "provider": "codegraph",
                "status": "ready",
                "unexpected": True,
            }
        )
    except ValidationError as exc:
        assert "unexpected" in str(exc)
    else:  # pragma: no cover - defensive
        raise AssertionError("ProviderProbe accepted an unknown field")


def test_probe_missing_binary_returns_incompatible_without_command(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner([])
    provider = CodegraphProvider(binary=None, runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_binary_missing"
    assert runner.commands == []


def test_probe_rejects_unsupported_version_before_status(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner([result("codegraph 9.0.0\n")])
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.provider_version == "9.0.0"
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_version_unsupported"
    assert runner.commands == [("codegraph", "--version")]


def test_probe_rejects_missing_capability(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("missing_capability.json", workspace=workspace)),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_capability_missing"
    assert "impact" in probe.last_error.summary


def test_probe_accepts_real_status_shape_with_command_capability_probe(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("real_status_1_2_0.json", workspace=workspace)),
            result(command_help("status")),
            result(command_help("query")),
            result(command_help("callers")),
            result(command_help("callees")),
            result(command_help("impact")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.READY
    assert probe.schema_version == "24"
    assert set(probe.capabilities) == {
        "status",
        "symbols",
        "definition",
        "callers",
        "callees",
        "impact",
    }
    assert runner.commands == [
        ("codegraph", "--version"),
        ("codegraph", "status", str(workspace), "-j"),
        ("codegraph", "status", "--help"),
        ("codegraph", "query", "--help"),
        ("codegraph", "callers", "--help"),
        ("codegraph", "callees", "--help"),
        ("codegraph", "impact", "--help"),
    ]


def test_probe_rejects_missing_capability_evidence_when_command_probe_fails(
    tmp_path: Path,
):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("real_status_1_2_0.json", workspace=workspace)),
            result(command_help("status")),
            result("query unavailable\n", returncode=2),
            result(command_help("callers")),
            result(command_help("callees")),
            result(command_help("impact")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_capability_missing"
    assert "symbols" in probe.last_error.summary
    assert "definition" in probe.last_error.summary


def test_probe_rejects_top_level_help_when_command_probe_exits_zero(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("real_status_1_2_0.json", workspace=workspace)),
            result(command_help("status")),
            result(TOP_LEVEL_HELP),
            result(command_help("callers")),
            result(command_help("callees")),
            result(command_help("impact")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_capability_missing"
    assert "symbols" in probe.last_error.summary
    assert "definition" in probe.last_error.summary


def test_probe_rejects_command_help_without_json_option(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("real_status_1_2_0.json", workspace=workspace)),
            result(command_help("status")),
            result(command_help("query", json=False)),
            result(command_help("callers")),
            result(command_help("callees")),
            result(command_help("impact")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_capability_missing"
    assert "symbols" in probe.last_error.summary
    assert "definition" in probe.last_error.summary


def test_probe_rejects_unsupported_schema(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("unsupported_schema.json", workspace=workspace)),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.schema_version == "999"
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_schema_unsupported"


def test_probe_rejects_missing_workspace_or_index_path_evidence(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("missing_paths_status.json")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_workspace_path_missing"
    assert_safe_error(probe, str(workspace))


def test_probe_rejects_relative_provider_paths(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("relative_paths_status.json")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_workspace_path_missing"


def test_probe_rejects_non_json_output_even_with_zero_exit(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("malformed_json.txt")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.FAILED
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_json_parse_failed"
    assert_safe_error(probe, str(workspace), "not valid JSON")


def test_probe_normalizes_uninitialized_directory_output(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("uninitialized.txt")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.FAILED
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_uninitialized"
    assert_safe_error(probe, str(workspace))


def test_probe_normalizes_not_found_output(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("not_found.txt")),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.FAILED
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_not_found"
    assert_safe_error(probe, "MissingSymbol")


def test_probe_rejects_index_path_outside_ov_workspace(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    outside = tmp_path / "checkout"
    outside.mkdir()
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(fixture("outside_workspace_status.json", workspace=workspace, outside=outside)),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_workspace_outside_ov"
    assert_safe_error(probe, str(outside), str(workspace))


def test_probe_rejects_sibling_codegraph_index_path(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(
                fixture(
                    "sibling_index_status.json",
                    workspace=workspace,
                    workspace_parent=workspace.parent,
                )
            ),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.INCOMPATIBLE
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_workspace_outside_ov"


def test_probe_sanitizes_raw_stderr_and_paths(tmp_path: Path):
    root, workspace = make_workspace(tmp_path)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result(
                fixture("ansi_error.txt"),
                returncode=1,
                stderr=f"Traceback: failed at {workspace}/file.py",
            ),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    probe = provider.probe(workspace, code_index_root=root)

    assert probe.status is CodeIndexStatus.FAILED
    assert probe.last_error is not None
    assert probe.last_error.code == "provider_status_failed"
    assert_safe_error(probe, str(workspace), "failed at")


def test_build_runs_init_only_for_canonical_staging_workspace(tmp_path: Path):
    root, workspace = make_workspace(tmp_path, staging=True)
    runner = FakeRunner(
        [
            result("codegraph 1.2.0\n"),
            result("initialized\n"),
            result("codegraph 1.2.0\n"),
            result(fixture("valid_status.json", workspace=workspace)),
        ]
    )
    provider = CodegraphProvider(runner=runner)

    build = provider.build(
        ProviderBuildRequest(code_index_root=root, staging_workspace=workspace)
    )

    assert build.status is CodeIndexStatus.READY
    assert build.promotable is True
    assert build.last_error is None
    assert runner.commands == [
        ("codegraph", "--version"),
        ("codegraph", "init", str(workspace)),
        ("codegraph", "--version"),
        ("codegraph", "status", str(workspace), "-j"),
    ]


def test_build_rejects_user_checkout_paths_without_invoking_provider(tmp_path: Path):
    root = tmp_path / "code_indexes"
    user_checkout = tmp_path / "checkout"
    user_checkout.mkdir()
    runner = FakeRunner([])
    provider = CodegraphProvider(runner=runner)

    build = provider.build(
        ProviderBuildRequest(code_index_root=root, staging_workspace=user_checkout)
    )

    assert build.status is CodeIndexStatus.INCOMPATIBLE
    assert build.promotable is False
    assert build.last_error is not None
    assert build.last_error.code == "provider_workspace_outside_ov"
    assert runner.commands == []


def test_provider_package_exports_only_stable_boundary_names():
    import openviking.codeint.providers as providers

    assert "CodegraphCommandResult" not in providers.__all__
    assert "CodeIntelligenceProvider" in providers.__all__
