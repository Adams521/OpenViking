import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vikingbot.agent.tools import ov_file as ov_file_module
from vikingbot.agent.tools.base import ToolContext
from vikingbot.agent.tools.ov_file import (
    VikingGlobTool,
    VikingGrepTool,
    VikingListTool,
    VikingMultiReadTool,
    VikingReadTool,
    VikingSearchTool,
)
from vikingbot.channels.access_policy import RESOURCE_QA_ACCESS_MODE


def _readonly_context() -> ToolContext:
    return ToolContext(
        workspace_id="workspace",
        channel_metadata={"access_mode": RESOURCE_QA_ACCESS_MODE},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "uri",
    [
        "viking://",
        "viking://user/memories/profile.md",
        "viking://resources/../user/memories/profile.md",
        "viking://resources/%2e%2e/user/memories/profile.md",
    ],
)
async def test_readonly_read_rejects_non_resource_uris(monkeypatch, uri: str):
    read_calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **kwargs):
            return cls()

        async def read_content(self, read_uri, level="abstract"):
            read_calls.append((read_uri, level))
            return "should not read"

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingReadTool().execute(_readonly_context(), uri=uri)

    assert result == "Error: This channel can only read viking://resources/."
    assert read_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "uris",
    [
        [""],
        ["viking://user/memories/profile.md"],
        ["viking://resources/../user/memories/profile.md"],
    ],
)
async def test_readonly_multi_read_rejects_non_resource_uris(monkeypatch, uris: list[str]):
    read_calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **kwargs):
            return cls()

        async def read_content(self, read_uri, level="read"):
            read_calls.append((read_uri, level))
            return "should not read"

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingMultiReadTool().execute(_readonly_context(), uris=uris)

    assert result == "Error: This channel can only read viking://resources/."
    assert read_calls == []


@pytest.mark.asyncio
async def test_readonly_read_allows_strict_resource_uri(monkeypatch):
    read_calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **kwargs):
            return cls()

        async def read_content(self, read_uri, level="abstract"):
            read_calls.append((read_uri, level))
            return f"content: {read_uri}"

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingReadTool().execute(
        _readonly_context(),
        uri="viking://resources/doc.md",
        level="read",
    )

    assert result == "content: viking://resources/doc.md"
    assert read_calls == [("viking://resources/doc.md", "read")]


@pytest.mark.asyncio
@pytest.mark.parametrize("target_uri", ["", "viking://"])
async def test_readonly_search_normalizes_default_root_to_resources(monkeypatch, target_uri: str):
    search_calls = []

    class _FakeVikingClient:
        actor_peer_id = None

        @classmethod
        async def create(cls, workspace_id=None, **kwargs):
            return cls()

        def should_sender_fanout(self):
            return False

        async def search(self, query, **kwargs):
            search_calls.append((query, kwargs))
            return [
                {
                    "type": "resource",
                    "uri": "viking://resources/doc.md",
                    "abstract": "resource result",
                    "score": 0.9,
                    "is_leaf": True,
                }
            ]

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingSearchTool().execute(
        _readonly_context(),
        query="resource",
        target_uri=target_uri,
    )

    assert search_calls == [("resource", {"target_uri": "viking://resources/", "limit": 10})]
    assert "viking://resources/doc.md" in result


@pytest.mark.asyncio
async def test_readonly_search_rejects_non_resource_target(monkeypatch):
    search_calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **kwargs):
            return cls()

        async def search(self, query, **kwargs):
            search_calls.append((query, kwargs))
            return []

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingSearchTool().execute(
        _readonly_context(),
        query="profile",
        target_uri="viking://user/memories/profile.md",
    )

    assert result == "Error: This channel can only search viking://resources/."
    assert search_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target_uri",
    [
        "viking://resources/../user/memories/profile.md",
        "viking://resources/%2e%2e/user/memories/profile.md",
    ],
)
async def test_readonly_search_rejects_traversal_targets(monkeypatch, target_uri: str):
    search_calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **kwargs):
            return cls()

        async def search(self, query, **kwargs):
            search_calls.append((query, kwargs))
            return []

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingSearchTool().execute(
        _readonly_context(),
        query="profile",
        target_uri=target_uri,
    )

    assert result == "Error: This channel can only search viking://resources/."
    assert search_calls == []


@pytest.mark.asyncio
async def test_readonly_search_filters_non_resource_result_uris(monkeypatch):
    class _FakeVikingClient:
        actor_peer_id = None

        @classmethod
        async def create(cls, workspace_id=None, **kwargs):
            return cls()

        def should_sender_fanout(self):
            return False

        async def search(self, query, **kwargs):
            return [
                {
                    "uri": "viking://user/memories/profile.md",
                    "abstract": "private profile",
                    "score": 0.99,
                    "is_leaf": True,
                },
                {
                    "type": "memory",
                    "uri": "viking://resources/doc.md",
                    "abstract": "resource despite backend type",
                    "score": 0.98,
                    "is_leaf": True,
                },
                {
                    "type": "resource",
                    "uri": "viking://resources/../user/memories/profile.md",
                    "abstract": "traversal",
                    "score": 0.97,
                    "is_leaf": True,
                },
            ]

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingSearchTool().execute(
        _readonly_context(),
        query="profile",
    )

    assert "viking://resources/doc.md" in result
    assert "viking://user/memories/profile.md" not in result
    assert "../user/memories/profile.md" not in result


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "kwargs"),
    [
        (VikingListTool(), {"uri": "viking://resources/../user/memories", "recursive": True}),
        (VikingGrepTool(), {"uri": "viking://resources/../user/memories", "pattern": "secret"}),
        (VikingGlobTool(), {"uri": "viking://resources/../user/memories", "pattern": "*.md"}),
    ],
)
async def test_readonly_fs_retrieval_tools_reject_traversal_targets(monkeypatch, tool, kwargs):
    calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **client_kwargs):
            return cls()

        async def list_resources(self, *args, **client_kwargs):
            calls.append(("list", args, client_kwargs))
            return []

        async def grep(self, *args, **client_kwargs):
            calls.append(("grep", args, client_kwargs))
            return {"matches": []}

        async def glob(self, *args, **client_kwargs):
            calls.append(("glob", args, client_kwargs))
            return {"matches": [], "count": 0}

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    await tool.execute(_readonly_context(), **kwargs)

    assert calls == []


@pytest.mark.asyncio
async def test_readonly_list_filters_non_resource_result_uris(monkeypatch):
    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **client_kwargs):
            return cls()

        async def list_resources(self, *args, **client_kwargs):
            return [
                {
                    "name": "private.md",
                    "size": 1,
                    "uri": "viking://user/memories/private.md",
                    "isDir": False,
                },
                {
                    "name": "doc.md",
                    "size": 1,
                    "uri": "viking://resources/doc.md",
                    "isDir": False,
                },
            ]

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingListTool().execute(_readonly_context())

    assert "viking://resources/doc.md" in result
    assert "viking://user/memories/private.md" not in result


@pytest.mark.asyncio
async def test_readonly_grep_filters_non_resource_result_uris_and_content(monkeypatch):
    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **client_kwargs):
            return cls()

        async def grep(self, *args, **client_kwargs):
            return {
                "matches": [
                    {
                        "uri": "viking://user/memories/private.md",
                        "line": 1,
                        "content": "private secret",
                    },
                    {
                        "uri": "viking://resources/doc.md",
                        "line": 2,
                        "content": "public hit",
                    },
                ]
            }

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingGrepTool().execute(_readonly_context(), pattern="secret")

    assert "viking://resources/doc.md" in result
    assert "public hit" in result
    assert "viking://user/memories/private.md" not in result
    assert "private secret" not in result


@pytest.mark.asyncio
async def test_readonly_glob_filters_non_resource_result_uris(monkeypatch):
    class _FakeVikingClient:
        @classmethod
        async def create(cls, workspace_id=None, **client_kwargs):
            return cls()

        async def glob(self, *args, **client_kwargs):
            return {
                "matches": [
                    "viking://user/memories/private.md",
                    {"uri": "viking://resources/doc.md"},
                    "viking://resources/../user/memories/private.md",
                ],
                "count": 3,
            }

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingGlobTool().execute(_readonly_context(), pattern="*.md")

    assert "Found 1 file:" in result
    assert "viking://resources/doc.md" in result
    assert "viking://user/memories/private.md" not in result
    assert "../user/memories/private.md" not in result
