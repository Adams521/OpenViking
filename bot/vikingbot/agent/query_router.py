"""Deterministic readonly routing guidance for Vikingbot resource QA."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping

from openviking.codeint import validate_strict_resource_uri
from vikingbot.channels.access_policy import RESOURCE_QA_ALLOWED_TOOLS


class QueryRouteName(str, Enum):
    CODE = "code"
    SEARCH = "search"
    GREP_READ = "grep_read"
    HYBRID = "hybrid"


_CODE_TOOLS = (
    "openviking_code_status",
    "openviking_code_symbols",
    "openviking_code_definition",
    "openviking_code_callers",
    "openviking_code_callees",
    "openviking_code_impact",
    "openviking_search",
    "openviking_read",
    "openviking_multi_read",
    "openviking_grep",
)
_SEARCH_TOOLS = (
    "openviking_search",
    "openviking_read",
    "openviking_multi_read",
    "openviking_list",
)
_GREP_READ_TOOLS = (
    "openviking_grep",
    "openviking_glob",
    "openviking_read",
    "openviking_multi_read",
)
_HYBRID_TOOLS = tuple(RESOURCE_QA_ALLOWED_TOOLS)

_CODE_PATTERNS = (
    r"\bwho\s+calls\b",
    r"\bwhere\s+(?:is|are|was|were)\b.*\bdefined\b",
    r"\bdefinition\b",
    r"\bcallers?\b",
    r"\bcallees?\b",
    r"\bimpact\b",
    r"\bsymbol\b",
    r"\bclass\b",
    r"\bfunction\b",
    r"\bmethod\b",
    r"\bwhere\s+defined\b",
    r"谁调用",
    r"被谁调用",
    r"调用链",
    r"调用关系",
    r"哪里定义",
    r"在哪(?:里)?定义",
    r"定义在哪",
    r"影响范围",
    r"符号",
    r"类\b",
    r"函数",
    r"方法",
    r"\b[A-Za-z_]\w*(?:::[A-Za-z_]\w*)+\b",
    r"\b[\w./-]+\.(?:py|js|ts|tsx|jsx|rs|go|java|cpp|cc|cxx|h|hpp|c|cs|rb|php|swift|kt):\d+\b",
)
_GREP_PATTERNS = (
    r"\bexact\s+text\b",
    r"\bliteral\s+string\b",
    r"\bgrep\b",
    r"\bfind\s+(?:the\s+)?(?:string|text)\b",
    r"['\"][^'\"]{3,}['\"]",
    r"\bfile\s+content\b",
)
_SEARCH_PATTERNS = (
    r"\bdesign\b",
    r"\bbackground\b",
    r"\bdocs?\b",
    r"\bconfig(?:uration)?\b",
    r"\bgeneral\s+knowledge\b",
    r"\barchitecture\b",
    r"\bdecision\b",
    r"\bprd\b",
    r"\bspec\b",
    r"设计",
    r"背景",
    r"文档",
    r"配置",
    r"架构",
    r"决策",
    r"需求",
)
_HYBRID_PATTERNS = (
    r"\bbroad\s+implementation\b",
    r"\bend[- ]to[- ]end\b",
    r"\bhow\b.*\bimplemented\b",
    r"\bexplain\b.*\bimplementation\b",
    r"\bunderstand\b.*\bimplementation\b",
    r"\busing\s+docs?\s+and\s+code\b",
    r"\bdocs?\s+and\s+(?:code|symbols?)\b",
    r"逻辑",
    r"流程",
    r"链路",
    r"怎么实现",
    r"如何实现",
    r"实现.*(?:怎样|什么|流程|逻辑)",
    r"(?:怎样|什么|流程|逻辑).*实现",
    r"代码.*(?:逻辑|流程|实现)",
    r"(?:逻辑|流程|实现).*代码",
)
_HYBRID_CODE_HINT_PATTERNS = (
    r"\bcode\b",
    r"\bsymbols?\b",
    r"\bimplementation\b",
    r"代码",
    r"源码",
    r"实现",
    r"逻辑",
    r"流程",
    r"链路",
    r"模块",
    r"类",
    r"函数",
    r"方法",
)


@dataclass(frozen=True)
class QueryRoute:
    route: QueryRouteName
    confidence: float
    resource_scope: str
    code_query: str
    search_query: str
    allowed_tools: tuple[str, ...]
    guidance: str
    source: str = "hard_rule"

    def to_system_message(self) -> str:
        tools = ", ".join(self.allowed_tools)
        return (
            "## Query routing guidance\n"
            f"route: {self.route.value}\n"
            f"confidence: {self.confidence:.2f}\n"
            f"resource_scope: {self.resource_scope}\n"
            f"allowed_route_tools_subset: {tools}\n"
            f"{self.guidance}"
        )


class QueryRouter:
    """Classify qa_readonly prompts before any structured LLM fallback."""

    def classify(
        self,
        prompt: str,
        *,
        structured_fallback: Mapping[str, Any] | str | None = None,
    ) -> QueryRoute:
        text = str(prompt or "")
        hard_route = self._hard_rule_route(text)
        if hard_route is not None:
            return self._build_route(hard_route, text, confidence=0.95, source="hard_rule")
        fallback_route = self._structured_fallback_route(text, structured_fallback)
        if fallback_route is not None:
            return fallback_route
        return self._build_route(QueryRouteName.SEARCH, text, confidence=0.5, source="deterministic")

    def _hard_rule_route(self, text: str) -> QueryRouteName | None:
        normalized = text.lower()
        if self._matches_any(normalized, _HYBRID_PATTERNS) and (
            self._matches_any(normalized, _CODE_PATTERNS)
            or self._matches_any(normalized, _HYBRID_CODE_HINT_PATTERNS)
        ):
            return QueryRouteName.HYBRID
        if self._matches_any(normalized, _GREP_PATTERNS):
            return QueryRouteName.GREP_READ
        if self._matches_any(normalized, _CODE_PATTERNS):
            return QueryRouteName.CODE
        if self._matches_any(normalized, _SEARCH_PATTERNS):
            return QueryRouteName.SEARCH
        return None

    @staticmethod
    def _matches_any(text: str, patterns: tuple[str, ...]) -> bool:
        return any(re.search(pattern, text) for pattern in patterns)

    def _structured_fallback_route(
        self,
        text: str,
        fallback: Mapping[str, Any] | str | None,
    ) -> QueryRoute | None:
        if fallback is None:
            return None
        if isinstance(fallback, str):
            try:
                payload = json.loads(fallback)
            except json.JSONDecodeError:
                return None
        elif isinstance(fallback, Mapping):
            payload = dict(fallback)
        else:
            return None

        try:
            route = QueryRouteName(str(payload.get("route", "")).strip())
        except ValueError:
            return None

        resource_scope = payload.get("resource_scope", "viking://resources/")
        if not isinstance(resource_scope, str):
            return None
        if resource_scope != "viking://resources/":
            try:
                resource_scope = validate_strict_resource_uri(resource_scope)
            except ValueError:
                return None

        confidence = payload.get("confidence", 0.5)
        if not isinstance(confidence, int | float) or isinstance(confidence, bool):
            confidence = 0.5
        confidence = max(0.0, min(1.0, float(confidence)))

        code_query = payload.get("code_query", "")
        search_query = payload.get("search_query", "")
        code_query = code_query if isinstance(code_query, str) else ""
        search_query = search_query if isinstance(search_query, str) else ""

        return self._build_route(
            route,
            text,
            confidence=confidence,
            source="structured_fallback",
            resource_scope=resource_scope,
            code_query=code_query,
            search_query=search_query,
        )

    def _build_route(
        self,
        route: QueryRouteName,
        prompt: str,
        *,
        confidence: float,
        source: str,
        resource_scope: str = "viking://resources/",
        code_query: str = "",
        search_query: str = "",
    ) -> QueryRoute:
        allowed_tools = self._tools_for_route(route)
        prompt_text = prompt.strip()
        if not code_query and route in {QueryRouteName.CODE, QueryRouteName.HYBRID}:
            code_query = prompt_text
        if not search_query and route in {
            QueryRouteName.SEARCH,
            QueryRouteName.GREP_READ,
            QueryRouteName.HYBRID,
        }:
            search_query = prompt_text
        return QueryRoute(
            route=route,
            confidence=confidence,
            resource_scope=resource_scope,
            code_query=code_query,
            search_query=search_query,
            allowed_tools=allowed_tools,
            guidance=self._guidance(route),
            source=source,
        )

    @staticmethod
    def _tools_for_route(route: QueryRouteName) -> tuple[str, ...]:
        allowed = set(RESOURCE_QA_ALLOWED_TOOLS)
        route_tools = {
            QueryRouteName.CODE: _CODE_TOOLS,
            QueryRouteName.SEARCH: _SEARCH_TOOLS,
            QueryRouteName.GREP_READ: _GREP_READ_TOOLS,
            QueryRouteName.HYBRID: _HYBRID_TOOLS,
        }[route]
        return tuple(tool for tool in route_tools if tool in allowed)

    @staticmethod
    def _guidance(route: QueryRouteName) -> str:
        if route is QueryRouteName.CODE:
            return (
                "Use Code Intelligence tools for definitions, symbols, callers, callees, "
                "and impact. If code graph intelligence is unavailable, use "
                "openviking_search, openviking_read, or openviking_grep as fallback evidence."
            )
        if route is QueryRouteName.GREP_READ:
            return (
                "Use openviking_grep or openviking_glob for exact text, literal strings, "
                "and file-content lookup, then openviking_read/openviking_multi_read for evidence."
            )
        if route is QueryRouteName.HYBRID:
            return (
                "Start with openviking_code_status/openviking_code_symbols to locate code "
                "evidence when the resource has Code Intelligence. Then combine semantic "
                "resource evidence from openviking_search/read with code symbol/call evidence "
                "from openviking_code_* tools. Keep all evidence within viking://resources/."
            )
        return (
            "Use OpenViking semantic search/list/read tools for design, background, docs, "
            "configuration, and general knowledge resource questions."
        )
