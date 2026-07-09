from typing import Any

import pytest
from vikingbot.agent.tools import factory as factory_module
from vikingbot.agent.tools import ov_file as ov_file_module
from vikingbot.agent.tools.base import ToolContext
from vikingbot.agent.tools.factory import register_default_tools
from vikingbot.agent.tools.ov_code import (
    VIKING_CODE_TOOL_NAMES,
    VikingCodeCallersTool,
    VikingCodeDefinitionTool,
    VikingCodeImpactTool,
    VikingCodeStatusTool,
    VikingCodeSymbolsTool,
)
from vikingbot.agent.tools.registry import ToolRegistry
from vikingbot.channels.access_policy import RESOURCE_QA_ACCESS_MODE
from vikingbot.config.schema import Config

from openviking.codeint import CodeEvidenceBudgetPolicy


def _context(**kwargs: Any) -> ToolContext:
    return ToolContext(
        workspace_id="workspace-1",
        sender_id=kwargs.pop("sender_id", "sender-1"),
        openviking_connection=kwargs.pop("openviking_connection", None),
        channel_metadata={"access_mode": RESOURCE_QA_ACCESS_MODE},
        **kwargs,
    )


class _DummyTool:
    def __init__(self, name: str):
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return "dummy"

    @property
    def parameters(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}

    def to_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def test_code_tools_register_readonly_surface(monkeypatch, temp_dir):
    config = Config(storage_workspace=str(temp_dir), mode="readonly")
    monkeypatch.setattr(factory_module, "load_config", lambda: config)
    monkeypatch.setattr(factory_module, "WebSearchTool", lambda *args, **kwargs: _DummyTool("web_search"))
    registry = ToolRegistry()

    register_default_tools(registry, config=config)

    names = set(registry.tool_names)
    assert set(VIKING_CODE_TOOL_NAMES).issubset(names)
    assert len([name for name in names if name.startswith("openviking_code_")]) == 6
    assert "openviking_code_references" not in names
    assert "openviking_code_outline" not in names
    assert "codegraph" not in names
    assert "exec" in names


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_uri",
    [
        "",
        None,
        123,
        "/home/adams/repo",
        "http://example.com/repo",
        "viking://",
        "viking://resources/",
        "viking://user/memories/profile.md",
        "viking://resources/repo?x=1",
        "viking://resources/repo#frag",
        "viking://resources/repo%2Fsecret",
        "viking://resources/repo/%2e%2e/secret",
    ],
)
async def test_code_status_rejects_invalid_resource_uri_before_client(monkeypatch, bad_uri):
    create_calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, *args, **kwargs):
            create_calls.append((args, kwargs))
            return cls()

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingCodeStatusTool().execute(_context(), resource_uri=bad_uri)

    assert result == "Error: Invalid code intelligence resource URI."
    assert create_calls == []


@pytest.mark.asyncio
async def test_code_symbols_maps_request_and_preserves_account_context(monkeypatch):
    class _FakeVikingClient:
        create_calls = []
        operation_calls = []

        @classmethod
        async def create(cls, workspace_id=None, **kwargs):
            cls.create_calls.append((workspace_id, kwargs))
            return cls()

        async def code_intelligence_operation(self, operation, payload):
            self.operation_calls.append((operation, payload))
            return {
                "operation": operation,
                "provider": "codegraph",
                "resource_uri": payload["resource_uri"],
                "index_status": "ready",
                "status": "ok",
                "node_count": 1,
                "edge_count": 0,
                "nodes": [
                    {
                        "name": "QueryRouter",
                        "qualified_name": "vikingbot.agent.query_router.QueryRouter",
                        "kind": "class",
                        "language": "python",
                        "location": {
                            "uri": "viking://resources/repo/bot/vikingbot/agent/query_router.py",
                            "relative_path": "bot/vikingbot/agent/query_router.py",
                            "external_user_safe": True,
                            "line_start": 10,
                            "line_end": 20,
                        },
                        "snippet": "class QueryRouter:\n    pass",
                        "score": 0.92,
                    }
                ],
            }

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingCodeSymbolsTool().execute(
        _context(openviking_connection={"api_key": "request-key", "account_id": "acct-1"}),
        resource_uri="viking://resources/repo",
        query="QueryRouter",
        kind="class",
        limit=5,
        include_snippets=False,
    )

    assert _FakeVikingClient.create_calls == [
        (
            "workspace-1",
            {
                "connection": {"api_key": "request-key", "account_id": "acct-1"},
                "actor_peer_id": "sender-1",
            },
        )
    ]
    assert _FakeVikingClient.operation_calls == [
        (
            "symbols",
            {
                "resource_uri": "viking://resources/repo",
                "query": "QueryRouter",
                "kind": "class",
                "limit": 5,
                "include_snippets": False,
            },
        )
    ]
    assert "operation: symbols" in result
    assert "status: ok" in result
    assert "QueryRouter" in result
    assert "bot/vikingbot/agent/query_router.py" in result


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "kwargs", "expected"),
    [
        (VikingCodeSymbolsTool(), {"query": ""}, "query must be a non-empty string"),
        (VikingCodeDefinitionTool(), {"symbol": ""}, "symbol must be a non-empty string"),
        (VikingCodeCallersTool(), {"symbol": ""}, "symbol must be a non-empty string"),
    ],
)
async def test_code_tools_require_non_empty_query_or_symbol(monkeypatch, tool, kwargs, expected):
    create_calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, *args, **client_kwargs):
            create_calls.append((args, client_kwargs))
            return cls()

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await tool.execute(
        _context(),
        resource_uri="viking://resources/repo",
        **kwargs,
    )

    assert expected in result
    assert create_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "kwargs", "expected"),
    [
        (
            VikingCodeSymbolsTool(),
            {"query": "x", "limit": 101},
            "limit must be an integer between 1 and 100",
        ),
        (
            VikingCodeDefinitionTool(),
            {"symbol": "x", "limit": 51},
            "limit must be an integer between 1 and 50",
        ),
        (
            VikingCodeCallersTool(),
            {"symbol": "x", "depth": 11},
            "depth must be an integer between 1 and 10",
        ),
        (
            VikingCodeImpactTool(),
            {"symbol": "x", "limit": CodeEvidenceBudgetPolicy().max_impact_nodes + 1},
            "limit must be an integer between 1 and 50",
        ),
        (
            VikingCodeImpactTool(),
            {"symbol": "x", "include_snippets": "yes"},
            "include_snippets must be a boolean",
        ),
    ],
)
async def test_code_tools_enforce_stable_bounds_before_client(monkeypatch, tool, kwargs, expected):
    create_calls = []

    class _FakeVikingClient:
        @classmethod
        async def create(cls, *args, **client_kwargs):
            create_calls.append((args, client_kwargs))
            return cls()

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await tool.execute(
        _context(),
        resource_uri="viking://resources/repo",
        **kwargs,
    )

    assert expected in result
    assert create_calls == []


@pytest.mark.asyncio
async def test_code_operation_fallback_is_handled_and_redacted(monkeypatch):
    class _FakeVikingClient:
        @classmethod
        async def create(cls, *args, **kwargs):
            return cls()

        async def code_intelligence_operation(self, operation, payload):
            return {
                "operation": operation,
                "provider": "codegraph",
                "resource_uri": payload["resource_uri"],
                "index_status": "failed",
                "status": "fallback",
                "node_count": 0,
                "edge_count": 0,
                "filtered_count": 2,
                "last_error": {
                    "code": "provider_query_failed",
                    "summary": "Traceback at /home/adams/project/.codegraph stderr",
                },
                "fallback": {
                    "mode": "openviking_search_read",
                    "reason": "provider_query_failed",
                    "operation": operation,
                },
                "warnings": [
                    "Code graph intelligence is unavailable; use OpenViking search/read fallback evidence.",
                    "raw stdout at /tmp/openviking-upload/secret",
                ],
            }

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingCodeDefinitionTool().execute(
        _context(),
        resource_uri="viking://resources/repo",
        symbol="Missing",
    )

    assert "status: fallback" in result
    assert "fallback.mode: openviking_search_read" in result
    assert "provider_query_failed" in result
    assert "Code graph intelligence is unavailable" in result
    for forbidden in ("/home/", "/tmp/openviking-upload", ".codegraph", "Traceback", "stderr", "stdout"):
        assert forbidden not in result


@pytest.mark.asyncio
async def test_code_status_uses_request_uri_and_filters_poisoned_response_text(monkeypatch):
    class _FakeVikingClient:
        @classmethod
        async def create(cls, *args, **kwargs):
            return cls()

        async def code_intelligence_status(self, resource_uri):
            return {
                "provider": "codegraph",
                "resource_uri": "viking://user/memories/private.md",
                "status": "failed",
                "last_error": {
                    "code": "provider_query_failed",
                    "summary": "Provider TRACEBACK included STDERR and STDOUT",
                },
                "warnings": [
                    "Uppercase STDERR and STDOUT should not be visible",
                    "Local path /home/adams/private should not be visible",
                    "Code graph intelligence is unavailable; use OpenViking search/read fallback evidence.",
                ],
            }

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingCodeStatusTool().execute(
        _context(),
        resource_uri="viking://resources/repo",
    )

    assert "resource_uri: viking://resources/repo" in result
    assert "viking://user/" not in result
    for forbidden in ("TRACEBACK", "STDERR", "STDOUT", "/home/"):
        assert forbidden not in result
    assert "Code graph intelligence is unavailable" in result


@pytest.mark.asyncio
async def test_code_operation_uses_request_uri_and_filters_uppercase_markers(monkeypatch):
    class _FakeVikingClient:
        @classmethod
        async def create(cls, *args, **kwargs):
            return cls()

        async def code_intelligence_operation(self, operation, payload):
            return {
                "operation": operation,
                "provider": "codegraph",
                "resource_uri": "/home/adams/repo/.codegraph/metadata.json",
                "index_status": "failed",
                "status": "fallback",
                "node_count": 0,
                "edge_count": 0,
                "last_error": {
                    "code": "provider_query_failed",
                    "summary": "UPPERCASE TRACEBACK with STDERR and STDOUT",
                },
                "warnings": [
                    "Provider emitted STDERR and STDOUT",
                    "Provider emitted TRACEBACK",
                    "Code graph intelligence is unavailable; use OpenViking search/read fallback evidence.",
                ],
            }

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingCodeDefinitionTool().execute(
        _context(),
        resource_uri="viking://resources/repo",
        symbol="Missing",
    )

    assert "resource_uri: viking://resources/repo" in result
    for forbidden in ("/home/", ".codegraph", "metadata.json", "TRACEBACK", "STDERR", "STDOUT"):
        assert forbidden not in result
    assert "Code graph intelligence is unavailable" in result


@pytest.mark.asyncio
async def test_code_provider_exception_is_handled_without_stack_or_local_path(monkeypatch):
    class _FakeVikingClient:
        @classmethod
        async def create(cls, *args, **kwargs):
            return cls()

        async def code_intelligence_operation(self, operation, payload):
            raise RuntimeError("Traceback in /home/adams/repo/.codegraph stdout")

    monkeypatch.setattr(ov_file_module, "VikingClient", _FakeVikingClient)

    result = await VikingCodeImpactTool().execute(
        _context(),
        resource_uri="viking://resources/repo",
        symbol="Foo",
    )

    assert "Code graph intelligence is unavailable" in result
    assert "OpenViking search/read/grep fallback" in result
    for forbidden in ("/home/", ".codegraph", "Traceback", "stdout"):
        assert forbidden not in result
