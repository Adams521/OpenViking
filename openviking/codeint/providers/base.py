"""Provider-neutral code intelligence adapter contracts."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from openviking.codeint.models import (
    CodeIndexLastError,
    CodeIndexStatus,
    CodeIntelligenceProviderName,
)


class ProviderProbe(BaseModel):
    """Normalized provider probe result safe for lifecycle metadata."""

    model_config = ConfigDict(extra="forbid")

    provider: CodeIntelligenceProviderName = CodeIntelligenceProviderName.CODEGRAPH
    provider_version: str | None = None
    schema_version: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    status: CodeIndexStatus
    checked_at: datetime | None = None
    last_error: CodeIndexLastError | None = None


class ProviderBuildRequest(BaseModel):
    """Request for building an OV-managed staging workspace."""

    model_config = ConfigDict(extra="forbid")

    code_index_root: Path
    staging_workspace: Path
    rebuild_existing: bool = False


class ProviderBuildResult(BaseModel):
    """Normalized provider build result for lifecycle orchestration."""

    model_config = ConfigDict(extra="forbid")

    provider: CodeIntelligenceProviderName = CodeIntelligenceProviderName.CODEGRAPH
    provider_version: str | None = None
    schema_version: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    status: CodeIndexStatus
    promotable: bool = False
    built_at: datetime | None = None
    checked_at: datetime | None = None
    last_error: CodeIndexLastError | None = None


class ProviderQueryOperation(str, Enum):
    """Stable provider operations supported by the internal query protocol."""

    SYMBOLS = "symbols"
    DEFINITION = "definition"
    CALLERS = "callers"
    CALLEES = "callees"
    IMPACT = "impact"


class ProviderCodeLocation(BaseModel):
    """Internal code location evidence returned by a provider.

    ``internal_path`` is a provider/workspace-relative path candidate for later
    service-side mapping. It is not an external user-safe URI.
    """

    model_config = ConfigDict(extra="forbid")

    internal_path: str | None = None
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)
    column_start: int | None = Field(default=None, ge=1)
    column_end: int | None = Field(default=None, ge=1)


class ProviderCodeNode(BaseModel):
    """Normalized symbol/evidence node returned by a provider query."""

    model_config = ConfigDict(extra="forbid")

    name: str
    qualified_name: str | None = None
    kind: str | None = None
    language: str | None = None
    location: ProviderCodeLocation | None = None
    snippet: str | None = None
    score: float | None = None


class ProviderCodeEdge(BaseModel):
    """Normalized graph edge between provider evidence nodes."""

    model_config = ConfigDict(extra="forbid")

    source_qualified_name: str
    target_qualified_name: str
    relationship: str


class ProviderQueryRequest(BaseModel):
    """Request for a read-only provider query against an OV-managed workspace."""

    model_config = ConfigDict(extra="forbid")

    code_index_root: Path
    workspace_path: Path
    query: str | None = None
    symbol: str | None = None
    kind: str | None = None
    limit: int | None = Field(default=None, ge=1)
    depth: int | None = Field(default=None, ge=1)
    include_snippets: bool = True


class ProviderQueryResult(BaseModel):
    """Normalized provider query result for future service/path-mapping layers."""

    model_config = ConfigDict(extra="forbid")

    provider: CodeIntelligenceProviderName = CodeIntelligenceProviderName.CODEGRAPH
    operation: ProviderQueryOperation
    status: CodeIndexStatus
    nodes: list[ProviderCodeNode] = Field(default_factory=list)
    edges: list[ProviderCodeEdge] = Field(default_factory=list)
    filtered_count: int | None = None
    node_count: int | None = None
    edge_count: int | None = None
    provider_metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)
    checked_at: datetime | None = None
    last_error: CodeIndexLastError | None = None


class CodeIntelligenceProvider(Protocol):
    """Provider protocol for lifecycle and stable read-only query operations."""

    def probe(self, workspace_path: Path, *, code_index_root: Path) -> ProviderProbe:
        """Probe provider readiness for an OV-managed workspace."""

    def build(self, request: ProviderBuildRequest) -> ProviderBuildResult:
        """Build an OV-managed staging workspace."""

    def symbols(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Return normalized symbol matches from a ready OV-managed workspace."""

    def definition(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Return normalized definition evidence for a symbol."""

    def callers(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Return normalized caller evidence for a symbol."""

    def callees(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Return normalized callee evidence for a symbol."""

    def impact(self, request: ProviderQueryRequest) -> ProviderQueryResult:
        """Return normalized impact evidence for a symbol."""
