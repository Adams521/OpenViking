# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from __future__ import annotations

import json
from pathlib import Path
from random import Random
from typing import Any

import pytest

from openviking.codeint import ResourceSnapshotBuilder, SnapshotMaterializationError


class FakeVikingFS:
    def __init__(self, files: dict[str, bytes], *, shuffle: bool = False) -> None:
        self.files = files
        self.shuffle = shuffle
        self.ls_calls: list[dict[str, Any]] = []
        self.read_calls: list[str] = []

    async def ls(
        self,
        uri: str,
        *,
        node_limit: int,
        show_all_hidden: bool,
        ctx=None,
    ) -> list[dict[str, Any]]:
        del ctx
        self.ls_calls.append(
            {
                "uri": uri,
                "node_limit": node_limit,
                "show_all_hidden": show_all_hidden,
            }
        )
        prefix = uri.rstrip("/") + "/"
        children: dict[str, bool] = {}
        for file_uri in self.files:
            if not file_uri.startswith(prefix):
                continue
            rest = file_uri[len(prefix) :]
            name = rest.split("/", 1)[0]
            children[name] = "/" in rest
        entries = [
            {"name": name, "isDir": is_dir, "uri": prefix + name}
            for name, is_dir in children.items()
        ]
        if self.shuffle:
            Random(17).shuffle(entries)
        return entries[:node_limit]

    async def read_file_bytes(self, uri: str, *, ctx=None) -> bytes:
        del ctx
        self.read_calls.append(uri)
        return self.files[uri]


async def test_snapshot_materialization_filters_generated_files_and_is_deterministic(
    tmp_path: Path,
):
    source_uri = "viking://resources/demo"
    files = {
        f"{source_uri}/README.md": b"# demo\n",
        f"{source_uri}/src/main.py": b"print('main')\n",
        f"{source_uri}/src/util.py": b"def util(): pass\n",
        f"{source_uri}/.codegraph/codegraph.db": b"provider",
        f"{source_uri}/.abstract.md": b"abstract",
        f"{source_uri}/.overview.md": b"overview",
        f"{source_uri}/.relations.json": b"relations",
        f"{source_uri}/_system/internal.txt": b"internal",
        f"{source_uri}/tasks/task.json": b"task",
        f"{source_uri}/.path.ovlock": b"lock",
        f"{source_uri}/.exact.ovlock.123": b"lock",
        f"{source_uri}/.redirect.json": b"redirect",
        f"{source_uri}/.sync_log.json": b"sync",
        f"{source_uri}/metadata.json": b"metadata",
        f"{source_uri}/build.lock": b"build lock",
        f"{source_uri}/node_modules/pkg/index.js": b"dependency",
        f"{source_uri}/dist/bundle.js": b"bundle",
        f"{source_uri}/__pycache__/main.pyc": b"pyc",
    }
    builder = ResourceSnapshotBuilder(FakeVikingFS(files, shuffle=True))

    first = await builder.materialize(source_uri, tmp_path / "build-a" / "workspace")
    second = await builder.materialize(source_uri, tmp_path / "build-b" / "workspace")

    assert first.source_fingerprint == second.source_fingerprint
    assert json.loads(first.manifest_path.read_text(encoding="utf-8")) == json.loads(
        second.manifest_path.read_text(encoding="utf-8")
    )
    assert (tmp_path / "build-a" / "workspace" / "README.md").read_bytes() == b"# demo\n"
    assert (tmp_path / "build-a" / "workspace" / "src" / "main.py").read_bytes() == (
        b"print('main')\n"
    )
    assert not (tmp_path / "build-a" / "workspace" / ".codegraph").exists()
    assert not (tmp_path / "build-a" / "workspace" / "node_modules").exists()
    manifest = json.loads(first.manifest_path.read_text(encoding="utf-8"))
    assert [entry["relative_path"] for entry in manifest["entries"]] == [
        "README.md",
        "src/main.py",
        "src/util.py",
    ]
    assert all(set(entry) == {"classification", "relative_path", "sha256", "size"} for entry in manifest["entries"])
    assert manifest["filter_summary"]["provider_index"] == 1
    assert manifest["filter_summary"]["generated_metadata"] >= 7
    assert manifest["filter_summary"]["build_cache_output"] == 3


async def test_snapshot_uses_vikingfs_visibility_and_rejects_unsafe_relative_paths(tmp_path: Path):
    source_uri = "viking://resources/demo"
    fs = FakeVikingFS({f"{source_uri}/safe.py": b"ok"})

    class UnsafeNameFS(FakeVikingFS):
        async def ls(self, *args, **kwargs):  # noqa: ANN002, ANN003
            del args, kwargs
            return [{"name": "../evil.py", "isDir": False, "uri": f"{source_uri}/../evil.py"}]

    result = await ResourceSnapshotBuilder(fs).materialize(source_uri, tmp_path / "workspace")

    assert fs.ls_calls[0]["show_all_hidden"] is True
    assert fs.read_calls == [f"{source_uri}/safe.py"]
    assert result.manifest.entries[0].relative_path == "safe.py"
    unsafe_workspace = tmp_path / "unsafe" / "workspace"
    with pytest.raises(SnapshotMaterializationError):
        await ResourceSnapshotBuilder(UnsafeNameFS({})).materialize(
            source_uri,
            unsafe_workspace,
        )
    assert not unsafe_workspace.exists()


async def test_snapshot_rejects_listing_file_uri_outside_resource_tree(tmp_path: Path):
    source_uri = "viking://resources/demo"

    class OutsideFileURI(FakeVikingFS):
        async def ls(self, *args, **kwargs):  # noqa: ANN002, ANN003
            del args, kwargs
            return [
                {
                    "name": "safe.py",
                    "isDir": False,
                    "uri": "viking://user/default/private/secret.py",
                }
            ]

    fs = OutsideFileURI({"viking://user/default/private/secret.py": b"secret"})
    workspace = tmp_path / "outside-file" / "workspace"

    with pytest.raises(SnapshotMaterializationError):
        await ResourceSnapshotBuilder(fs).materialize(source_uri, workspace)

    assert fs.read_calls == []
    assert not workspace.exists()


async def test_snapshot_rejects_redirect_like_listing_directory_uri(tmp_path: Path):
    source_uri = "viking://resources/demo"

    class RedirectDirectoryURI(FakeVikingFS):
        async def ls(self, uri: str, **kwargs):  # noqa: ANN003
            del kwargs
            if uri == source_uri:
                return [
                    {
                        "name": "src",
                        "isDir": True,
                        "uri": "viking://resources/other/src",
                    }
                ]
            return []

    workspace = tmp_path / "redirect-dir" / "workspace"

    with pytest.raises(SnapshotMaterializationError):
        await ResourceSnapshotBuilder(RedirectDirectoryURI({})).materialize(source_uri, workspace)

    assert not workspace.exists()
