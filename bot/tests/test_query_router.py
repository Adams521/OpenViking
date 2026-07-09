from vikingbot.agent.query_router import QueryRouteName, QueryRouter
from vikingbot.channels.access_policy import RESOURCE_QA_ALLOWED_TOOLS


def _allowed_subset(route):
    return set(route.allowed_tools).issubset(set(RESOURCE_QA_ALLOWED_TOOLS))


def test_query_router_hard_rules_route_code_questions():
    router = QueryRouter()

    for prompt in (
        "who calls QueryRouter.classify?",
        "where is VikingClient defined?",
        "open bot/vikingbot/agent/loop.py:120",
        "Find callers of openviking::code::Client::run",
        "RoadHazard在哪里定义？",
        "谁调用 RoadHazardPostProcessor？",
        "RoadHazard 影响范围是什么？",
    ):
        route = router.classify(prompt)
        assert route.route == QueryRouteName.CODE
        assert "openviking_code_" in " ".join(route.allowed_tools)
        assert _allowed_subset(route)


def test_query_router_hard_rules_route_search_questions():
    route = QueryRouter().classify("What is the design background for resource import config?")

    assert route.route == QueryRouteName.SEARCH
    assert "openviking_search" in route.allowed_tools
    assert _allowed_subset(route)


def test_query_router_hard_rules_route_grep_read_questions():
    route = QueryRouter().classify("Find the exact text \"provider_query_failed\" in resources")

    assert route.route == QueryRouteName.GREP_READ
    assert "openviking_grep" in route.allowed_tools
    assert _allowed_subset(route)


def test_query_router_hard_rules_route_hybrid_questions():
    router = QueryRouter()

    for prompt in (
        "Explain how resource import is implemented end-to-end using docs and code symbols",
        "road hazard animal逻辑大概是怎样的",
        "这个模块的处理流程和实现大概是什么？",
    ):
        route = router.classify(prompt)
        assert route.route == QueryRouteName.HYBRID
        assert "openviking_search" in route.allowed_tools
        assert "openviking_code_symbols" in route.allowed_tools
        assert "openviking_code_status" in route.guidance
        assert _allowed_subset(route)


def test_query_router_structured_fallback_is_schema_constrained():
    route = QueryRouter().classify(
        "How should I understand this area?",
        structured_fallback={
            "route": "code",
            "confidence": 0.8,
            "resource_scope": "viking://resources/repo",
            "code_query": "ToolRegistry",
            "search_query": ["must", "not", "be", "accepted"],
            "tool": "exec",
        },
    )

    assert route.route == QueryRouteName.CODE
    assert route.resource_scope == "viking://resources/repo"
    assert route.code_query == "ToolRegistry"
    assert route.search_query == ""
    assert _allowed_subset(route)
    assert "exec" not in route.allowed_tools


def test_query_router_rejects_unsafe_fallback_scope():
    route = QueryRouter().classify(
        "ambiguous prompt",
        structured_fallback={"route": "code", "resource_scope": "viking://user/memories"},
    )

    assert route.route == QueryRouteName.SEARCH
    assert route.resource_scope == "viking://resources/"
    assert _allowed_subset(route)
