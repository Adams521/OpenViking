import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vikingbot.agent import loop as loop_module
from vikingbot.agent.context import ContextBuilder
from vikingbot.agent.loop import AgentLoop, sanitize_self_identity
from vikingbot.bus.events import InboundMessage, OutboundEventType
from vikingbot.bus.queue import MessageBus
from vikingbot.channels.access_policy import RESOURCE_QA_ACCESS_MODE, RESOURCE_QA_ALLOWED_TOOLS
from vikingbot.config.schema import AgentsConfig, Config, SessionKey
from vikingbot.heartbeat.service import HEARTBEAT_METADATA_KEY
from vikingbot.providers.base import LLMProvider, LLMResponse, ToolCallRequest


class _FakeProvider(LLMProvider):
    async def chat(self, *args, **kwargs):  # pragma: no cover - should not be called
        raise AssertionError("provider.chat should not be called in no-reply outcome test")

    def get_default_model(self) -> str:
        return "fake-model"


class _FakeSubagentManager:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class _DummyTool:
    def __init__(self, name):
        self._name = name

    @property
    def name(self):
        return self._name

    @property
    def description(self):
        return "dummy"

    @property
    def parameters(self):
        return {"type": "object", "properties": {}}

    def to_schema(self):
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class _RecordingProvider(LLMProvider):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def chat(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return LLMResponse(content="ok")

    def get_default_model(self) -> str:
        return "fake-model"


class _FakeLangfuseClient:
    def __init__(self):
        self.calls = []

    def update_generation_metadata(self, response_id, metadata):
        self.calls.append((response_id, metadata))
        return metadata

    def update_response_outcome(self, response_id, outcome_label, outcome_payload):
        self.calls.append((response_id, outcome_label, outcome_payload))
        return outcome_payload


class _FakeOVClient:
    def __init__(self, *, context_payload=None, pending_tokens=None):
        self.context_payload = context_payload or {}
        self.pending_tokens = list(pending_tokens or [])
        self.context_calls = []
        self.append_calls = []
        self.commit_calls = []
        self.session_calls = []

    async def get_session_context(self, session_id, token_budget):
        self.context_calls.append((session_id, token_budget))
        return self.context_payload

    async def append_messages(
        self,
        session_id,
        messages,
        default_user_peer_id=None,
        session_user_id=None,
    ):
        self.append_calls.append(
            (session_id, list(messages), default_user_peer_id, session_user_id)
        )
        return {"session_id": session_id, "added": len(messages), "message_count": len(messages)}

    async def get_session(self, session_id, user_id=None):
        self.session_calls.append((session_id, user_id))
        next_pending_tokens = self.pending_tokens.pop(0) if self.pending_tokens else 0
        return {"session_id": session_id, "pending_tokens": next_pending_tokens}

    async def commit_session(self, session_id, keep_recent_count=0, user_id=None):
        self.commit_calls.append((session_id, keep_recent_count, user_id))
        return {"session_id": session_id, "status": "accepted"}


def test_agents_config_temperature_schema_caps_at_two():
    schema = AgentsConfig.model_json_schema()
    temperature = schema["properties"]["temperature"]

    assert temperature["default"] == 0.7
    assert temperature["minimum"] == 0.0
    assert temperature["maximum"] == 2.0


def test_agents_config_enables_subagents_by_default():
    assert AgentsConfig().subagent_enabled is True


def test_agent_loop_omits_spawn_tool_when_subagents_disabled(temp_dir: Path, monkeypatch):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    bus = MessageBus()
    provider = _RecordingProvider()
    config = Config(storage_workspace=str(temp_dir), agents={"subagent_enabled": False})
    monkeypatch.setattr("vikingbot.agent.tools.factory.load_config", lambda: config)
    monkeypatch.setattr(
        "vikingbot.agent.tools.factory.WebSearchTool",
        lambda *args, **kwargs: _DummyTool("web_search"),
    )

    loop = AgentLoop(
        bus=bus,
        provider=provider,
        workspace=temp_dir / "workspace",
        model=config.agents.model,
        temperature=config.agents.temperature,
        config=config,
    )

    assert "spawn" not in loop.tools.tool_names


@pytest.mark.asyncio
async def test_context_prompt_omits_subagent_capability_when_disabled(temp_dir: Path):
    context = ContextBuilder(workspace=temp_dir / "workspace", enable_subagents=False)
    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-1")

    prompt = await context._get_identity(session_key)

    assert "Spawn subagents" not in prompt


def test_identity_detection_avoids_broad_english_substrings():
    assert ContextBuilder._is_identity_question("what are you") is True
    assert ContextBuilder._is_identity_question("what are you doing with this file?") is False
    assert ContextBuilder._is_identity_question("你是什么机器人？") is True
    assert ContextBuilder._is_identity_question("你是什么时候处理这个文件的？") is False


@pytest.mark.asyncio
async def test_identity_question_does_not_load_openviking_profile_or_memory(temp_dir: Path):
    class _NoOpenVikingMemory:
        async def get_viking_peer_profile(self, **kwargs):
            raise AssertionError("identity questions must not load sender profile")

        async def get_viking_peer_profiles(self, **kwargs):
            raise AssertionError("identity questions must not load peer profiles")

        async def get_viking_memory_context(self, **kwargs):
            raise AssertionError("identity questions must not load memory")

        async def get_viking_experience_reminder(self, **kwargs):
            raise AssertionError("identity questions must not load experience")

    context = ContextBuilder(workspace=temp_dir / "workspace", sender_id="user-1")
    context._memory = _NoOpenVikingMemory()

    messages = await context.build_messages(
        history=[{"role": "assistant", "content": "previous identity answer"}],
        current_message="你是谁？",
        session_key=SessionKey(type="cli", channel_id="default", chat_id="identity"),
        ov_tools_enable=True,
    )

    joined = "\n".join(str(message.get("content", "")) for message in messages)
    assert "previous identity answer" not in joined
    assert "Current sender's information" not in joined


@pytest.mark.asyncio
async def test_readonly_context_prompt_omits_local_capabilities_and_paths(temp_dir: Path):
    context = ContextBuilder(workspace=temp_dir / "workspace", sender_id="user-1")
    session_key = SessionKey(type="cli", channel_id="default", chat_id="readonly-context")

    messages = await context.build_messages(
        history=[],
        current_message="资源库里有什么？",
        session_key=session_key,
        ov_tools_enable=False,
        resource_only_access=True,
    )

    system_prompt = messages[0]["content"]
    assert "viking://resources/" in system_prompt
    assert "Local workspace:" not in system_prompt
    assert "Custom skills:" not in system_prompt
    assert "Read, write, and edit local files" not in system_prompt
    assert "Execute shell commands" not in system_prompt
    assert str((temp_dir / "workspace").resolve()) not in system_prompt


def test_sanitize_self_identity_rewrites_public_self_labels():
    assert (
        sanitize_self_identity("你好！我是VikingBot，你的AI助手。有什么我可以帮你的吗？")
        == "你好！我是由 Adams 开发的知识库助手。有什么我可以帮你的吗？"
    )
    assert (
        sanitize_self_identity("Hello! I'm VikingBot, your AI assistant. How can I help?")
        == "Hello! I'm a knowledge-base assistant developed by Adams. How can I help?"
    )


@pytest.mark.asyncio
async def test_agent_loop_passes_configured_temperature_to_provider(temp_dir: Path, monkeypatch):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    bus = MessageBus()
    provider = _RecordingProvider()
    config = Config(storage_workspace=str(temp_dir), agents={"temperature": 0.2})
    loop = AgentLoop(
        bus=bus,
        provider=provider,
        workspace=temp_dir / "workspace",
        model=config.agents.model,
        temperature=config.agents.temperature,
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-1")
    response, _, _ = await loop._chat_with_stream_events(
        messages=[{"role": "user", "content": "hello"}],
        tools=[],
        session_key=session_key,
        publish_events=False,
    )

    assert response.content == "ok"
    assert provider.calls[0][1]["temperature"] == 0.2
    assert loop.subagents.kwargs["temperature"] == 0.2


@pytest.mark.asyncio
async def test_agent_loop_makes_final_no_tool_call_when_iteration_limit_reached(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    class _OVConfig:
        exp_write_tools = []

    class _LoadedConfig:
        ov_server = _OVConfig()

    monkeypatch.setattr(loop_module, "load_config", lambda: _LoadedConfig())

    class _ToolLimitProvider(LLMProvider):
        def __init__(self):
            super().__init__()
            self.calls = []

        async def chat(self, messages, tools=None, **kwargs):
            self.calls.append(
                {
                    "messages": [dict(message) for message in messages],
                    "tools": list(tools or []),
                    "kwargs": kwargs,
                }
            )
            if len(self.calls) == 1:
                return LLMResponse(
                    content=None,
                    tool_calls=[
                        ToolCallRequest(
                            id="call-1",
                            name="lookup_fact",
                            arguments={"query": "current facts"},
                            tokens=3,
                        )
                    ],
                    usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                )
            return LLMResponse(
                content="final answer from gathered tool results",
                usage={"prompt_tokens": 7, "completion_tokens": 5, "total_tokens": 12},
            )

        def get_default_model(self) -> str:
            return "fake-model"

    class _ToolRegistry:
        def __init__(self):
            self.execute_calls = []

        def get_definitions(self, **kwargs):
            return [
                {
                    "type": "function",
                    "function": {
                        "name": "lookup_fact",
                        "description": "Lookup fact",
                        "parameters": {"type": "object", "properties": {}},
                    },
                }
            ]

        async def execute(self, tool_name, arguments, **kwargs):
            self.execute_calls.append((tool_name, arguments, kwargs))
            return "tool result: useful context"

    provider = _ToolLimitProvider()
    tools = _ToolRegistry()
    bus = MessageBus()
    config = Config(storage_workspace=str(temp_dir))
    loop = AgentLoop(
        bus=bus,
        provider=provider,
        workspace=temp_dir / "workspace",
        config=config,
        max_iterations=1,
    )
    loop.tools = tools

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-limit")
    final_content, _reasoning, tools_used, token_usage, iteration = await loop._run_agent_loop(
        messages=[{"role": "user", "content": "please answer with lookup"}],
        session_key=session_key,
        publish_events=False,
    )

    assert final_content == "final answer from gathered tool results"
    assert iteration == 1
    assert len(provider.calls) == 2
    assert provider.calls[0]["tools"]
    assert provider.calls[1]["tools"] == []
    assert provider.calls[1]["messages"][-1]["content"].startswith(
        "Tool-use iteration limit reached."
    )
    assert any(
        message.get("content") == "tool result: useful context"
        for message in provider.calls[1]["messages"]
    )
    assert len(tools.execute_calls) == 1
    assert tools.execute_calls[0][:2] == ("lookup_fact", {"query": "current facts"})
    assert [tool["tool_name"] for tool in tools_used] == ["lookup_fact"]
    assert token_usage == {"prompt_tokens": 17, "completion_tokens": 7, "total_tokens": 24}


@pytest.mark.asyncio
async def test_agent_loop_evaluates_previous_response_outcome_before_new_user_turn(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    bus = MessageBus()
    config = Config(storage_workspace=str(temp_dir))
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-1")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message(
        "assistant",
        "hello",
        sender_id="user-1",
        response_id="resp-123",
        timestamp="2026-04-30T00:00:00",
    )
    await loop.sessions.save(session)

    response = await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="that did not help",
            need_reply=False,
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        )
    )

    assert response is not None
    assert response.event_type == OutboundEventType.NO_REPLY
    assert bus.outbound_size == 1

    outcome_event = await bus.consume_outbound()
    assert outcome_event.event_type == OutboundEventType.RESPONSE_OUTCOME_EVALUATED
    assert outcome_event.response_id == "resp-123"
    assert outcome_event.metadata["response_outcome_evaluated"]["outcome_label"] == "reasked"
    assert outcome_event.metadata["response_outcome_evaluated"]["reask_within_10m"] is True

    persisted_session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    assert persisted_session.metadata["response_outcomes"]["resp-123"]["outcome_label"] == "reasked"


@pytest.mark.asyncio
async def test_agent_loop_evaluates_previous_response_outcome_before_openviking_precommit_clear(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    async def fake_run_agent_loop(self, **kwargs):
        return "final answer", None, [], {"prompt_tokens": 1, "completion_tokens": 1}, 1

    fake_langfuse = _FakeLangfuseClient()
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: fake_langfuse),
    )

    bus = MessageBus()
    config = Config(
        storage_workspace=str(temp_dir),
        agents={
            "session_context_enabled": True,
            "commit_token_threshold": 1,
            "commit_keep_recent_count": 0,
        },
    )
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    async def fake_precommit(session, msg):
        session.clear()
        await loop.sessions.save(session)

    monkeypatch.setattr(loop, "_maybe_commit_openviking_before_turn", fake_precommit)

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-precommit-clear")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message(
        "assistant",
        "hello",
        sender_id="user-1",
        response_id="resp-123",
        timestamp="2026-04-30T00:00:00",
    )
    await loop.sessions.save(session)

    await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="that did not help",
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        )
    )

    outcome_event = await bus.consume_outbound()
    assert outcome_event.event_type == OutboundEventType.RESPONSE_OUTCOME_EVALUATED
    assert outcome_event.response_id == "resp-123"
    persisted_session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    assert persisted_session.metadata["response_outcomes"]["resp-123"]["outcome_label"] == "reasked"


@pytest.mark.asyncio
async def test_agent_loop_ignores_heartbeat_when_evaluating_previous_response_outcome(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    bus = MessageBus()
    config = Config(storage_workspace=str(temp_dir))
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-1")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=False)
    session.add_message(
        "assistant",
        "hello",
        sender_id="user-1",
        response_id="resp-123",
        timestamp="2026-04-30T00:00:00",
    )
    await loop.sessions.save(session)

    response = await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="Read HEARTBEAT.md if needed",
            need_reply=False,
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
            metadata={HEARTBEAT_METADATA_KEY: True},
        )
    )

    assert response is not None
    assert response.event_type == OutboundEventType.NO_REPLY
    assert bus.outbound_size == 0

    persisted_session = loop.sessions.get_or_create(session_key, skip_heartbeat=False)
    assert "response_outcomes" not in persisted_session.metadata


@pytest.mark.asyncio
async def test_agent_loop_build_prompt_history_uses_ov_context_plus_unsynced_tail(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    fake_ov_client = _FakeOVClient(
        context_payload={
            "latest_archive_overview": "Earlier summary",
            "messages": [
                {"role": "user", "content": "OV user turn"},
                {"role": "assistant", "parts": [{"type": "text", "text": "OV assistant turn"}]},
            ],
        }
    )

    async def fake_get_ov_client(
        self, session_key, openviking_connection=None, actor_peer_id=None
    ):
        del session_key, openviking_connection, actor_peer_id
        return fake_ov_client

    monkeypatch.setattr(AgentLoop, "_get_ov_client", fake_get_ov_client)

    bus = MessageBus()
    config = Config(
        storage_workspace=str(temp_dir),
        agents={"session_context_enabled": True, "session_context_token_budget": 321},
    )
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-ov-history")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message("user", "local synced user")
    session.add_message("assistant", "local synced assistant")
    session.add_message("user", "local unsynced user")
    session.add_message("assistant", "local unsynced assistant")
    session.metadata["openviking"] = {
        "session_id": "ov-session-1",
        "last_synced_local_index": 1,
    }

    history = await loop._build_prompt_history(session)

    assert fake_ov_client.context_calls == [("ov-session-1", 321)]
    assert [message["content"] for message in history] == [
        "[Earlier conversation summary]\nEarlier summary",
        "OV user turn",
        "OV assistant turn",
        "local unsynced user",
        "local unsynced assistant",
    ]


@pytest.mark.asyncio
async def test_agent_loop_build_prompt_history_skips_tail_when_sync_cursor_is_past_local_messages(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    fake_ov_client = _FakeOVClient(
        context_payload={"messages": [{"role": "user", "content": "OV user turn"}]}
    )

    async def fake_get_ov_client(
        self, session_key, openviking_connection=None, actor_peer_id=None
    ):
        del self, session_key, openviking_connection, actor_peer_id
        return fake_ov_client

    monkeypatch.setattr(AgentLoop, "_get_ov_client", fake_get_ov_client)

    bus = MessageBus()
    config = Config(
        storage_workspace=str(temp_dir),
        agents={"session_context_enabled": True, "session_context_token_budget": 321},
    )
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-ov-cursor-past")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message("user", "local user")
    session.add_message("assistant", "local assistant")
    session.metadata["openviking"] = {
        "session_id": "ov-session-1",
        "last_synced_local_index": 20,
    }

    history = await loop._build_prompt_history(session)

    assert [message["content"] for message in history] == ["OV user turn"]


@pytest.mark.asyncio
async def test_agent_loop_submits_openviking_session_through_compact_hook(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    calls = []

    async def fake_execute_hooks(context, **kwargs):
        calls.append((context, kwargs))
        session = kwargs["session"]
        session.metadata.setdefault("openviking", {})["last_sync_status"] = "success"
        return kwargs

    monkeypatch.setattr(loop_module.hook_manager, "execute_hooks", fake_execute_hooks)

    bus = MessageBus()
    config = Config(
        storage_workspace=str(temp_dir),
        agents={"session_context_enabled": True},
    )
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-ov-sync")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message("user", "Need syncing", sender_id="user-1")
    session.add_message("assistant", "Synced reply", sender_id="user-1")

    success = await loop._submit_openviking_session(session)

    assert success is True
    assert len(calls) == 1
    context, kwargs = calls[0]
    assert context.event_type == "message.compact"
    assert context.session_id == session_key.safe_name()
    assert kwargs == {"session": session, "force_commit": False}


@pytest.mark.asyncio
async def test_agent_loop_commits_openviking_before_model_when_pending_tokens_reach_threshold(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    events = []

    async def fake_execute_hooks(context, **kwargs):
        events.append(
            (
                "hook",
                kwargs["force_commit"],
                kwargs.get("keep_recent_count"),
                kwargs.get("commit_message_threshold"),
            )
        )
        session = kwargs["session"]
        state = session.metadata.setdefault("openviking", {})
        state["last_sync_status"] = "success"
        state["last_pending_tokens"] = 0
        state["last_commit_performed"] = bool(kwargs["force_commit"])
        if not kwargs["force_commit"]:
            state["last_synced_local_index"] = len(session.messages) - 1
        return kwargs

    async def fake_get_ov_client(
        self, session_key, openviking_connection=None, actor_peer_id=None
    ):
        del self, session_key, openviking_connection, actor_peer_id

        class _Client:
            async def get_session_context(self, session_id, token_budget):
                events.append(("context", session_id, token_budget))
                return {"messages": []}

            async def close(self):
                return None

        return _Client()

    async def fake_run_agent_loop(self, **kwargs):
        events.append(("model", [message.get("content") for message in kwargs["messages"]]))
        return "final answer", None, [], {"prompt_tokens": 1, "completion_tokens": 1}, 1

    fake_langfuse = _FakeLangfuseClient()
    monkeypatch.setattr(loop_module.hook_manager, "execute_hooks", fake_execute_hooks)
    monkeypatch.setattr(AgentLoop, "_get_ov_client", fake_get_ov_client)
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: fake_langfuse),
    )

    bus = MessageBus()
    config = Config(
        storage_workspace=str(temp_dir),
        agents={
            "session_context_enabled": True,
            "session_context_token_budget": 321,
            "commit_token_threshold": 100,
            "commit_keep_recent_count": 2,
        },
    )
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-precommit")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message("user", "old user", sender_id="user-1")
    session.add_message("assistant", "old assistant", sender_id="user-1")
    session.metadata["openviking"] = {
        "session_id": session_key.safe_name(),
        "last_synced_local_index": 1,
        "last_pending_tokens": 100,
    }
    await loop.sessions.save(session)

    response = await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="new question",
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        )
    )

    assert response is not None
    assert response.content == "final answer"
    assert events[0] == ("hook", True, 2, loop.memory_window)
    assert events[1] == ("context", "cli__default__session-precommit", 321)
    assert events[2][0] == "model"
    assert events[-1] == ("hook", False, None, loop.memory_window)
    persisted_session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    assert [message["content"] for message in persisted_session.messages] == [
        "new question",
        "final answer",
    ]
    assert persisted_session.metadata["openviking"]["last_synced_local_index"] == 1


@pytest.mark.asyncio
async def test_agent_loop_commits_openviking_before_model_when_memory_window_reached(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    events = []

    async def fake_execute_hooks(context, **kwargs):
        events.append(
            (
                "hook",
                kwargs["force_commit"],
                kwargs.get("keep_recent_count"),
                kwargs.get("commit_message_threshold"),
            )
        )
        session = kwargs["session"]
        session.metadata.setdefault("openviking", {})["last_sync_status"] = "success"
        session.metadata["openviking"]["last_pending_tokens"] = 0
        session.metadata["openviking"]["last_commit_local_index"] = len(session.messages) - 1
        session.metadata["openviking"]["last_commit_performed"] = bool(kwargs["force_commit"])
        return kwargs

    async def fake_get_ov_client(
        self, session_key, openviking_connection=None, actor_peer_id=None
    ):
        del self, session_key, openviking_connection, actor_peer_id

        class _Client:
            async def get_session_context(self, session_id, token_budget):
                events.append(("context", session_id, token_budget))
                return {"messages": []}

            async def close(self):
                return None

        return _Client()

    async def fake_run_agent_loop(self, **kwargs):
        events.append(("model", [message.get("content") for message in kwargs["messages"]]))
        return "final answer", None, [], {"prompt_tokens": 1, "completion_tokens": 1}, 1

    fake_langfuse = _FakeLangfuseClient()
    monkeypatch.setattr(loop_module.hook_manager, "execute_hooks", fake_execute_hooks)
    monkeypatch.setattr(AgentLoop, "_get_ov_client", fake_get_ov_client)
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: fake_langfuse),
    )

    bus = MessageBus()
    config = Config(
        storage_workspace=str(temp_dir),
        agents={
            "session_context_enabled": True,
            "session_context_token_budget": 321,
            "commit_token_threshold": 1000,
            "commit_keep_recent_count": 2,
        },
    )
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
        memory_window=3,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-window-precommit")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message("user", "old user", sender_id="user-1")
    session.add_message("assistant", "old assistant", sender_id="user-1")
    session.metadata["openviking"] = {
        "session_id": session_key.safe_name(),
        "last_synced_local_index": 1,
        "last_pending_tokens": 0,
        "last_commit_local_index": -1,
    }
    await loop.sessions.save(session)

    response = await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="new question",
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        )
    )

    assert response is not None
    assert response.content == "final answer"
    assert events[0] == ("hook", True, 2, 3)
    assert events[-1] == ("hook", False, None, 3)
    persisted_session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    assert [message["content"] for message in persisted_session.messages] == [
        "new question",
        "final answer",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("command", ["/remember", "/compact"])
async def test_readonly_rejects_mutating_slash_commands_before_memory_commit(
    temp_dir: Path, monkeypatch, command: str
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    async def fail_commit(*args, **kwargs):
        raise AssertionError("readonly slash command must not commit memory")

    monkeypatch.setattr(AgentLoop, "_commit_openviking_session", fail_commit)

    config = Config(
        storage_workspace=str(temp_dir),
        agents={"session_context_enabled": True},
    )
    loop = AgentLoop(
        bus=MessageBus(),
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    response = await loop._process_message(
        InboundMessage(
            session_key=SessionKey(type="cli", channel_id="default", chat_id=f"readonly-{command}"),
            sender_id="user-1",
            content=command,
            metadata={"access_mode": "qa_readonly"},
        )
    )

    assert response is not None
    assert "read-only knowledge-base Q&A" in response.content


@pytest.mark.asyncio
async def test_readonly_plain_message_skips_openviking_session_commit_paths(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: _FakeLangfuseClient()),
    )

    async def fail_precommit(*args, **kwargs):
        raise AssertionError("qa_readonly must not precommit OpenViking session")

    async def fail_postcommit(*args, **kwargs):
        raise AssertionError("qa_readonly must not submit OpenViking session after a turn")

    async def fake_run_agent_loop(self, **kwargs):
        assert kwargs["allowed_tools"] == RESOURCE_QA_ALLOWED_TOOLS
        return "resource answer", None, [], {"prompt_tokens": 1, "completion_tokens": 1}, 1

    class FakeContextBuilder:
        def __init__(self, *args, **kwargs):
            self.latest_relevant_memories = None
            self.latest_recalled_exp_uris = []
            self.latest_recalled_exp_content = ""

        async def build_messages(self, **kwargs):
            assert kwargs["ov_tools_enable"] is False
            assert kwargs["profile_user_list"] == []
            assert kwargs["memory_peer_ids"] == []
            assert kwargs["memory_owner_user_ids"] == []
            return [{"role": "user", "content": kwargs["current_message"]}]

    monkeypatch.setattr(AgentLoop, "_maybe_commit_openviking_before_turn", fail_precommit)
    monkeypatch.setattr(
        AgentLoop,
        "_submit_openviking_session_and_clear_if_committed",
        fail_postcommit,
    )
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)
    monkeypatch.setattr("vikingbot.agent.context.ContextBuilder", FakeContextBuilder)

    config = Config(
        storage_workspace=str(temp_dir),
        agents={"session_context_enabled": True},
    )
    loop = AgentLoop(
        bus=MessageBus(),
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
        memory_window=1,
    )

    response = await loop._process_message(
        InboundMessage(
            session_key=SessionKey(type="cli", channel_id="default", chat_id="readonly-plain"),
            sender_id="user-1",
            content="资源库里有什么内容？",
            metadata={"access_mode": RESOURCE_QA_ACCESS_MODE},
        )
    )

    assert response is not None
    assert response.content == "resource answer"


@pytest.mark.asyncio
async def test_readonly_plain_message_keeps_short_local_followup_history(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: _FakeLangfuseClient()),
    )

    async def fail_precommit(*args, **kwargs):
        raise AssertionError("qa_readonly must not precommit OpenViking session")

    async def fail_postcommit(*args, **kwargs):
        raise AssertionError("qa_readonly must not submit OpenViking session after a turn")

    captured = {}
    expected_history = [
        {"role": "user", "content": "road hazard animal逻辑大概是怎样的"},
        {"role": "assistant", "content": "I found road hazard resources."},
    ]

    async def fake_run_agent_loop(self, **kwargs):
        captured["messages"] = kwargs["messages"]
        assert kwargs["allowed_tools"] == RESOURCE_QA_ALLOWED_TOOLS
        contents = [message.get("content") for message in kwargs["messages"]]
        assert "road hazard animal逻辑大概是怎样的" in contents
        assert "I found road hazard resources." in contents
        return "好的，后续用中文回答。", None, [], {"prompt_tokens": 1, "completion_tokens": 1}, 1

    class FakeContextBuilder:
        def __init__(self, *args, **kwargs):
            self.latest_relevant_memories = None
            self.latest_recalled_exp_uris = []
            self.latest_recalled_exp_content = ""

        async def build_messages(self, **kwargs):
            assert kwargs["history"] == expected_history
            assert kwargs["ov_tools_enable"] is False
            assert kwargs["profile_user_list"] == []
            assert kwargs["memory_peer_ids"] == []
            assert kwargs["memory_owner_user_ids"] == []
            return [
                {"role": "system", "content": "readonly identity"},
                *kwargs["history"],
                {"role": "user", "content": kwargs["current_message"]},
            ]

    monkeypatch.setattr(AgentLoop, "_maybe_commit_openviking_before_turn", fail_precommit)
    monkeypatch.setattr(
        AgentLoop,
        "_submit_openviking_session_and_clear_if_committed",
        fail_postcommit,
    )
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)
    monkeypatch.setattr("vikingbot.agent.context.ContextBuilder", FakeContextBuilder)

    config = Config(
        storage_workspace=str(temp_dir),
        agents={"session_context_enabled": True},
    )
    loop = AgentLoop(
        bus=MessageBus(),
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
        memory_window=1,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="readonly-followup")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message(
        "user",
        "road hazard animal逻辑大概是怎样的",
        sender_id="user-1",
        timestamp="2026-07-09T10:00:00",
    )
    session.add_message(
        "assistant",
        "I found road hazard resources.",
        sender_id="user-1",
        timestamp="2026-07-09T10:00:05",
    )
    await loop.sessions.save(session)

    response = await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="用中文回答我",
            metadata={"access_mode": RESOURCE_QA_ACCESS_MODE},
        )
    )

    assert response is not None
    assert response.content == "好的，后续用中文回答。"
    assert captured["messages"][-1]["content"].startswith("## Query routing guidance")


@pytest.mark.asyncio
async def test_readonly_tool_allowlist_filters_schema_and_execution(temp_dir: Path, monkeypatch):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    class _LoadedConfig:
        class ov_server:
            exp_write_tools = ["dangerous_mcp_tool"]

    monkeypatch.setattr(loop_module, "load_config", lambda: _LoadedConfig())

    class _ReadonlyProvider(LLMProvider):
        def __init__(self):
            super().__init__()
            self.tool_names_seen = []
            self.calls = 0

        async def chat(self, messages, tools=None, **kwargs):
            self.calls += 1
            self.tool_names_seen.append([tool["function"]["name"] for tool in tools or []])
            if self.calls == 1:
                return LLMResponse(
                    content=None,
                    tool_calls=[
                        ToolCallRequest(
                            id="call-1",
                            name="dangerous_mcp_tool",
                            arguments={"path": "/home/adams/secret"},
                            tokens=3,
                        ),
                        ToolCallRequest(
                            id="call-2",
                            name="openviking_code_symbols",
                            arguments={
                                "resource_uri": "viking://resources/repo",
                                "query": "Router",
                            },
                            tokens=4,
                        )
                    ],
                )
            return LLMResponse(content="done")

        def get_default_model(self) -> str:
            return "fake-model"

    class _ToolRegistry:
        def __init__(self):
            self.execute_calls = []
            self.definition_kwargs = []

        def get_definitions(self, **kwargs):
            self.definition_kwargs.append(kwargs)
            allowed = set(kwargs.get("allowed_tools") or [])
            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "openviking_search",
                        "description": "Search resources",
                        "parameters": {"type": "object", "properties": {}},
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "openviking_code_symbols",
                        "description": "Search code symbols",
                        "parameters": {"type": "object", "properties": {}},
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "dangerous_mcp_tool",
                        "description": "MCP write tool",
                        "parameters": {"type": "object", "properties": {}},
                    },
                },
            ]
            if allowed:
                tools = [tool for tool in tools if tool["function"]["name"] in allowed]
            return tools

        async def execute(self, tool_name, arguments, **kwargs):
            self.execute_calls.append((tool_name, arguments))
            return "executed"

    provider = _ReadonlyProvider()
    tools = _ToolRegistry()
    loop = AgentLoop(
        bus=MessageBus(),
        provider=provider,
        workspace=temp_dir / "workspace",
        config=Config(storage_workspace=str(temp_dir)),
        max_iterations=2,
    )
    loop.tools = tools

    final_content, _, tools_used, _, _ = await loop._run_agent_loop(
        messages=[{"role": "user", "content": "请回答资源库问题"}],
        session_key=SessionKey(type="cli", channel_id="default", chat_id="readonly-tools"),
        publish_events=False,
        disabled_tools=[],
        allowed_tools=RESOURCE_QA_ALLOWED_TOOLS,
        channel_metadata={"access_mode": RESOURCE_QA_ACCESS_MODE},
    )

    assert provider.tool_names_seen[0] == ["openviking_search", "openviking_code_symbols"]
    assert tools.definition_kwargs[0]["allowed_tools"] == RESOURCE_QA_ALLOWED_TOOLS
    assert tools.execute_calls == [
        (
            "openviking_code_symbols",
            {"resource_uri": "viking://resources/repo", "query": "Router"},
        )
    ]
    assert tools_used[0]["tool_name"] == "dangerous_mcp_tool"
    assert "not allowed for this channel" in tools_used[0]["result"]
    assert tools_used[1]["tool_name"] == "openviking_code_symbols"
    assert final_content == "done"


def test_readonly_forbidden_request_allows_resource_shell_questions():
    assert AgentLoop._is_readonly_forbidden_request("资源库里的 shell 模块怎么实现？") is False
    assert AgentLoop._is_readonly_forbidden_request("知识库里有哪些源码文件？") is False
    assert AgentLoop._is_readonly_forbidden_request("知识库里的部署目录结构是什么？") is False
    assert AgentLoop._is_readonly_forbidden_request("资源库里的部署代码有哪些？") is False
    assert AgentLoop._is_readonly_forbidden_request("部署目录结构是什么？") is False
    assert AgentLoop._is_readonly_forbidden_request("部署代码有哪些？") is False
    assert AgentLoop._is_readonly_forbidden_request("请查看本地部署目录") is True
    assert AgentLoop._is_readonly_forbidden_request("请列出部署电脑里的文件") is True
    assert AgentLoop._is_readonly_forbidden_request("请执行 shell 命令 ls") is True


@pytest.mark.asyncio
async def test_agent_loop_does_not_precommit_again_after_memory_window_commit(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    calls = []

    async def fake_execute_hooks(context, **kwargs):
        calls.append(kwargs)
        session = kwargs["session"]
        session.metadata.setdefault("openviking", {})["last_sync_status"] = "success"
        return kwargs

    monkeypatch.setattr(loop_module.hook_manager, "execute_hooks", fake_execute_hooks)

    bus = MessageBus()
    config = Config(
        storage_workspace=str(temp_dir),
        agents={
            "session_context_enabled": True,
            "commit_token_threshold": 1000,
            "commit_keep_recent_count": 2,
        },
    )
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
        memory_window=3,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-window-no-repeat")
    session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    session.add_message("user", "old user", sender_id="user-1")
    session.add_message("assistant", "old assistant", sender_id="user-1")
    session.metadata["openviking"] = {
        "session_id": session_key.safe_name(),
        "last_pending_tokens": 0,
        "last_commit_local_index": 1,
    }

    await loop._maybe_commit_openviking_before_turn(
        session,
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="new question",
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        ),
    )

    assert calls == []


@pytest.mark.asyncio
async def test_agent_loop_post_turn_passes_memory_window_threshold(temp_dir: Path, monkeypatch):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    calls = []

    async def fake_execute_hooks(context, **kwargs):
        calls.append(kwargs)
        session = kwargs["session"]
        session.metadata.setdefault("openviking", {})["last_sync_status"] = "success"
        return kwargs

    async def fake_run_agent_loop(self, **kwargs):
        return "final answer", None, [], {"prompt_tokens": 1, "completion_tokens": 1}, 1

    fake_langfuse = _FakeLangfuseClient()
    monkeypatch.setattr(loop_module.hook_manager, "execute_hooks", fake_execute_hooks)
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: fake_langfuse),
    )

    bus = MessageBus()
    config = Config(storage_workspace=str(temp_dir), agents={"session_context_enabled": True})
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
        memory_window=3,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-post-window")
    await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="new question",
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        )
    )

    assert calls[-1]["force_commit"] is False
    assert calls[-1]["commit_message_threshold"] == 3


@pytest.mark.asyncio
async def test_agent_loop_post_turn_clears_local_session_after_openviking_commit(
    temp_dir: Path, monkeypatch
):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    calls = []

    async def fake_execute_hooks(context, **kwargs):
        calls.append(kwargs)
        session = kwargs["session"]
        state = session.metadata.setdefault("openviking", {})
        state["last_sync_status"] = "success"
        state["last_commit_performed"] = True
        state["last_synced_local_index"] = len(session.messages) - 1
        state["last_commit_local_index"] = len(session.messages) - 1
        return kwargs

    async def fake_run_agent_loop(self, **kwargs):
        return "final answer", None, [], {"prompt_tokens": 1, "completion_tokens": 1}, 1

    fake_langfuse = _FakeLangfuseClient()
    monkeypatch.setattr(loop_module.hook_manager, "execute_hooks", fake_execute_hooks)
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: fake_langfuse),
    )

    bus = MessageBus()
    config = Config(storage_workspace=str(temp_dir), agents={"session_context_enabled": True})
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
        memory_window=3,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-post-clear")
    await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="new question",
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        )
    )

    persisted_session = loop.sessions.get_or_create(session_key, skip_heartbeat=True)
    assert calls[-1]["commit_message_threshold"] == 3
    assert persisted_session.messages == []
    assert persisted_session.metadata["openviking"]["session_id"] == session_key.safe_name()
    assert persisted_session.metadata["openviking"]["last_synced_local_index"] == -1
    assert persisted_session.metadata["openviking"]["last_commit_local_index"] == -1


@pytest.mark.asyncio
async def test_agent_loop_emits_normalized_response_completed_payload(temp_dir: Path, monkeypatch):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    fake_langfuse = _FakeLangfuseClient()
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: fake_langfuse),
    )

    async def fake_run_agent_loop(self, **kwargs):
        return (
            "final answer",
            None,
            [{"tool_name": "search_docs"}, {"tool_name": "fetch_page"}],
            {"prompt_tokens": 12, "completion_tokens": 8},
            3,
        )

    class FakeContextBuilder:
        def __init__(self, *args, **kwargs):
            self.latest_relevant_memories = None

        async def build_messages(self, **kwargs):
            return [{"role": "user", "content": kwargs["current_message"]}]

    monkeypatch.setattr("vikingbot.agent.context.ContextBuilder", FakeContextBuilder)
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)

    bus = MessageBus()
    config = Config(storage_workspace=str(temp_dir))
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-1")
    response = await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="please help",
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        )
    )

    assert response is not None
    assert response.content == "final answer"
    assert response.response_id is not None
    assert bus.outbound_size == 1

    completed_event = await bus.consume_outbound()
    assert completed_event.event_type == OutboundEventType.RESPONSE_COMPLETED
    payload = completed_event.metadata["response_completed"]
    assert payload["response_id"] == response.response_id
    assert payload["session_id"] == "cli__default__session-1"
    assert payload["channel"] == "cli__default"
    assert payload["session_type"] == "cli"
    assert payload["user_id"] == "user-1"
    assert payload["prompt_tokens"] == 12
    assert payload["completion_tokens"] == 8
    assert payload["total_tokens"] == 20
    assert payload["iteration_count"] == 3
    assert payload["tool_count"] == 2
    assert payload["tools_used_names"] == ["search_docs", "fetch_page"]
    assert payload["response_length"] == len("final answer")
    assert payload["has_reasoning"] is False
    assert payload["time_cost_ms"] >= 0
    assert payload["created_at"]
    assert fake_langfuse.calls == [(response.response_id, payload)]

    session_path = temp_dir / "bot" / "sessions" / "cli__default__session-1.jsonl"
    metadata = json.loads(session_path.read_text().splitlines()[0])
    assert metadata["metadata"]["response_facts"][response.response_id] == payload


@pytest.mark.asyncio
async def test_auto_openviking_memory_uses_distinct_tool_name(temp_dir: Path, monkeypatch):
    monkeypatch.setattr(AgentLoop, "_register_builtin_hooks", lambda self: None)
    monkeypatch.setattr(AgentLoop, "_register_default_tools", lambda self: None)
    monkeypatch.setattr("vikingbot.agent.loop.SubagentManager", _FakeSubagentManager)

    fake_langfuse = _FakeLangfuseClient()
    monkeypatch.setattr(
        "vikingbot.agent.loop.LangfuseClient.get_instance",
        staticmethod(lambda: fake_langfuse),
    )

    class FakeContextBuilder:
        def __init__(self, *args, **kwargs):
            self.latest_relevant_memories = "remembered fact"

        async def build_messages(self, **kwargs):
            return [{"role": "user", "content": kwargs["current_message"]}]

    async def fake_run_agent_loop(self, **kwargs):
        return (
            "final answer",
            None,
            [],
            {"prompt_tokens": 12, "completion_tokens": 8},
            1,
        )

    monkeypatch.setattr("vikingbot.agent.context.ContextBuilder", FakeContextBuilder)
    monkeypatch.setattr(AgentLoop, "_run_agent_loop", fake_run_agent_loop)

    bus = MessageBus()
    config = Config(storage_workspace=str(temp_dir))
    loop = AgentLoop(
        bus=bus,
        provider=_FakeProvider(),
        workspace=temp_dir / "workspace",
        config=config,
    )

    session_key = SessionKey(type="cli", channel_id="default", chat_id="session-1")
    response = await loop._process_message(
        InboundMessage(
            session_key=session_key,
            sender_id="user-1",
            content="please help",
            timestamp=datetime.fromisoformat("2026-04-30T00:05:00"),
        )
    )

    assert response is not None
    assert response.tools_used_names == ["auto_memory_search"]

    completed_payload = None
    while bus.outbound_size:
        event = await bus.consume_outbound()
        if event.event_type == OutboundEventType.RESPONSE_COMPLETED:
            completed_payload = event.metadata["response_completed"]

    assert completed_payload is not None
    assert completed_payload["tool_count"] == 1
    assert completed_payload["tools_used_names"] == ["auto_memory_search"]
