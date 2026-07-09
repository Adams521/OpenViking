"""Stable provider adapter boundary exports."""

from .base import (
    CodeIntelligenceProvider,
    ProviderBuildRequest,
    ProviderBuildResult,
    ProviderCodeEdge,
    ProviderCodeLocation,
    ProviderCodeNode,
    ProviderProbe,
    ProviderQueryOperation,
    ProviderQueryRequest,
    ProviderQueryResult,
)
from .codegraph import CodegraphProvider

__all__ = [
    "CodeIntelligenceProvider",
    "CodegraphProvider",
    "ProviderBuildRequest",
    "ProviderBuildResult",
    "ProviderCodeEdge",
    "ProviderCodeLocation",
    "ProviderCodeNode",
    "ProviderProbe",
    "ProviderQueryOperation",
    "ProviderQueryRequest",
    "ProviderQueryResult",
]
