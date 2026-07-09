# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0
"""Code Intelligence V1 endpoints for OpenViking HTTP Server."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator

from openviking.codeint import (
    CodeEvidenceBudgetPolicy,
    CodeOperation,
    CodeOperationRequest,
    validate_strict_resource_uri,
)
from openviking.server.auth import get_request_context
from openviking.server.dependencies import get_service
from openviking.server.identity import RequestContext
from openviking.server.models import Response
from openviking_cli.exceptions import InvalidArgumentError

router = APIRouter(prefix="/api/v1/code-intelligence", tags=["code-intelligence"])

_BUDGETS = CodeEvidenceBudgetPolicy()
_MAX_DEPTH = 10
_MAX_SYMBOL_LIMIT = 100
_MAX_DEFINITION_LIMIT = 50
_INVALID_RESOURCE_URI_MESSAGE = "Invalid code intelligence resource URI."


class _StrictBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _ResourceRequest(_StrictBaseModel):
    resource_uri: str

    @field_validator("resource_uri")
    @classmethod
    def _validate_resource_uri(cls, value: str) -> str:
        return _strict_resource_uri(value)


class CodeStatusRequest(_ResourceRequest):
    pass


class _CodeOperationRequestBody(_ResourceRequest):
    kind: str | None = None
    include_snippets: bool = True


class CodeSymbolsRequest(_CodeOperationRequestBody):
    query: str = Field(min_length=1)
    limit: int | None = Field(default=None, ge=1, le=_MAX_SYMBOL_LIMIT)


class CodeDefinitionRequest(_CodeOperationRequestBody):
    symbol: str = Field(min_length=1)
    limit: int | None = Field(default=None, ge=1, le=_MAX_DEFINITION_LIMIT)


class _CodeGraphTraversalRequest(_CodeOperationRequestBody):
    symbol: str = Field(min_length=1)
    depth: int | None = Field(default=None, ge=1, le=_MAX_DEPTH)


class CodeCallChainRequest(_CodeGraphTraversalRequest):
    limit: int | None = Field(default=None, ge=1, le=_BUDGETS.max_call_chain_nodes)


class CodeImpactRequest(_CodeGraphTraversalRequest):
    limit: int | None = Field(default=None, ge=1, le=_BUDGETS.max_impact_nodes)


def _strict_resource_uri(value: str) -> str:
    try:
        return validate_strict_resource_uri(value)
    except ValueError as exc:
        raise ValueError(_INVALID_RESOURCE_URI_MESSAGE) from exc


def _strict_resource_uri_for_query(value: str) -> str:
    try:
        return validate_strict_resource_uri(value)
    except ValueError as exc:
        raise InvalidArgumentError(_INVALID_RESOURCE_URI_MESSAGE) from exc


def _reject_unknown_query_params(request: Request, allowed: set[str]) -> None:
    unknown = set(request.query_params) - allowed
    if unknown:
        raise InvalidArgumentError("Unknown code intelligence request field.")


def _dump_model(value: Any) -> dict[str, Any]:
    return value.model_dump(mode="json", exclude_none=True)


def _ok(result: Any) -> dict[str, Any]:
    return Response(status="ok", result=_dump_model(result)).model_dump(
        mode="json",
        exclude_none=True,
    )


def _operation_request(
    operation: CodeOperation,
    body: _CodeOperationRequestBody,
    ctx: RequestContext,
) -> CodeOperationRequest:
    return CodeOperationRequest(
        operation=operation,
        resource_uri=body.resource_uri,
        account_id=ctx.account_id,
        query=getattr(body, "query", None),
        symbol=getattr(body, "symbol", None),
        kind=body.kind,
        limit=getattr(body, "limit", None),
        depth=getattr(body, "depth", None),
        include_snippets=body.include_snippets,
    )


async def _run_operation(
    operation: CodeOperation,
    body: _CodeOperationRequestBody,
    ctx: RequestContext,
) -> dict[str, Any]:
    service = get_service().code_intelligence
    request = _operation_request(operation, body, ctx)
    method = getattr(service, operation.value)
    result = await run_in_threadpool(method, request)
    return _ok(result)


async def _read_status_response(resource_uri: str, ctx: RequestContext) -> dict[str, Any]:
    safe_resource_uri = _strict_resource_uri_for_query(resource_uri)
    code_intelligence = get_service().code_intelligence
    layout = code_intelligence.index_service.resolve_workspace(
        safe_resource_uri,
        account_id=ctx.account_id,
    )
    status = await run_in_threadpool(code_intelligence.index_service.read_query_readiness, layout)
    return _ok(status)


@router.get("/status")
async def code_intelligence_status_get(
    request: Request,
    resource_uri: str = Query(..., min_length=1),
    ctx: RequestContext = Depends(get_request_context),
) -> dict[str, Any]:
    _reject_unknown_query_params(request, {"resource_uri"})
    return await _read_status_response(resource_uri, ctx)


@router.post("/status")
async def code_intelligence_status_post(
    request: CodeStatusRequest,
    ctx: RequestContext = Depends(get_request_context),
) -> dict[str, Any]:
    return await _read_status_response(request.resource_uri, ctx)


@router.post("/symbols")
async def code_intelligence_symbols(
    request: CodeSymbolsRequest,
    ctx: RequestContext = Depends(get_request_context),
) -> dict[str, Any]:
    return await _run_operation(CodeOperation.SYMBOLS, request, ctx)


@router.post("/definition")
async def code_intelligence_definition(
    request: CodeDefinitionRequest,
    ctx: RequestContext = Depends(get_request_context),
) -> dict[str, Any]:
    return await _run_operation(CodeOperation.DEFINITION, request, ctx)


@router.post("/callers")
async def code_intelligence_callers(
    request: CodeCallChainRequest,
    ctx: RequestContext = Depends(get_request_context),
) -> dict[str, Any]:
    return await _run_operation(CodeOperation.CALLERS, request, ctx)


@router.post("/callees")
async def code_intelligence_callees(
    request: CodeCallChainRequest,
    ctx: RequestContext = Depends(get_request_context),
) -> dict[str, Any]:
    return await _run_operation(CodeOperation.CALLEES, request, ctx)


@router.post("/impact")
async def code_intelligence_impact(
    request: CodeImpactRequest,
    ctx: RequestContext = Depends(get_request_context),
) -> dict[str, Any]:
    return await _run_operation(CodeOperation.IMPACT, request, ctx)
