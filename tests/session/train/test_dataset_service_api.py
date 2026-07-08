# Copyright (c) 2026 Beijing Volcano Engine Technology Co., Ltd.
# SPDX-License-Identifier: AGPL-3.0

from __future__ import annotations

from fastapi.testclient import TestClient

from openviking.session.train import Case, Rubric, RubricCriterion
from openviking.session.train.components.dataset_service import create_dataset_service_app


class ListCaseLoader:
    def __init__(self, cases: list[Case]) -> None:
        self._cases = cases

    async def batches(self, _source):
        yield self._cases


def _case(name: str) -> Case:
    return Case(
        name=name,
        task_signature="booking_duplicate",
        input={"user_request": f"resolve {name}"},
        rubric=Rubric(
            name="booking_rubric",
            description="Verify the duplicate booking before acting.",
            criteria=[
                RubricCriterion(
                    name="verify_duplicate",
                    description="Duplicate status must be checked first.",
                    required=True,
                    weight=1.0,
                )
            ],
        ),
        metadata={"source": "api-test"},
    )


def _client(cases: list[Case] | None = None) -> TestClient:
    def make_case_loader(dataset: str, domain: str, split: str, filters: dict):
        assert dataset == "tau2"
        assert domain == "airline"
        assert split == "dev"
        assert filters == {"priority": "high"}
        return ListCaseLoader(cases or [_case("case-1"), _case("case-2")])

    def make_rollout_executor(options: dict):
        raise AssertionError(f"rollout executor should not be called: {options}")

    app = create_dataset_service_app(
        service_name="qa-dataset",
        make_case_loader=make_case_loader,
        make_rollout_executor=make_rollout_executor,
        max_rollout_concurrency=2,
    )
    return TestClient(app)


def test_dataset_service_health_reports_service_and_empty_executions():
    response = _client().get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "qa-dataset"
    assert data["max_rollout_concurrency"] == 2
    assert data["rollout_thread_workers"] is None
    assert data["rollout_executions"] == {
        "running": 0,
        "completed": 0,
        "failed": 0,
    }


def test_cases_query_returns_a_paginated_case_page():
    response = _client().post(
        "/v1/cases/query",
        json={
            "dataset": "tau2",
            "domain": "airline",
            "split": "dev",
            "limit": 1,
            "filters": {"priority": "high"},
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["next_cursor"] == "1"
    assert len(data["cases"]) == 1
    case = data["cases"][0]
    assert case["name"] == "case-1"
    assert case["task_signature"] == "booking_duplicate"
    assert case["input"] == {"user_request": "resolve case-1"}
    assert case["rubric"]["criteria"][0]["name"] == "verify_duplicate"
    assert case["metadata"] == {"source": "api-test"}


def test_cases_query_rejects_non_positive_limit():
    response = _client().post(
        "/v1/cases/query",
        json={
            "dataset": "tau2",
            "domain": "airline",
            "split": "dev",
            "limit": 0,
            "filters": {"priority": "high"},
        },
    )

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert errors[0]["loc"] == ["body", "limit"]


def test_missing_rollout_execution_returns_404():
    response = _client().get("/v1/rollouts/executions/missing-execution")

    assert response.status_code == 404
    assert response.json()["detail"] == "Rollout execution not found: missing-execution"
