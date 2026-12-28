"""Unit tests for query builder, IR metrics, LLM layer, accounting, tools & validator."""

from __future__ import annotations

import json
from datetime import timedelta

import httpx
import pytest
from pydantic import BaseModel

from researchforge.agents.contracts import ExperimentPlanOutput
from researchforge.agents.plan_validator import (
    interpret_objective_deterministic,
    validate_experiment_plan,
)
from researchforge.core.models import ResourceBudget, utc_now
from researchforge.literature.evaluation import (
    mean_reciprocal_rank,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from researchforge.literature.query_builder import StructuredLiteratureQuery
from researchforge.llm import (
    BudgetTracker,
    ChatMessage,
    LLMBudgetLimits,
    LLMErrorCategory,
    LLMProviderError,
    LLMRequest,
    MessageRole,
    MockLLMProvider,
    OpenAICompatibleProvider,
    PricingEntry,
    ProviderRegistry,
    build_ollama_provider,
    generate_structured,
)
from researchforge.tools import (
    RegisteredTool,
    ToolApprovalGrant,
    ToolDefinition,
    ToolError,
    ToolExecutionContext,
    ToolPermission,
    ToolRegistry,
    ToolRiskLevel,
    hash_tool_args,
    register_default_tools,
)

pytestmark = pytest.mark.unit


def test_structured_query_builder_and_ir_metrics() -> None:
    sq = StructuredLiteratureQuery(
        raw_text="Compare AdamW SOAP and Muon optimizer",
        phrases=("SOAP optimizer",),
        keywords=("AdamW", "Muon"),
        excluded_terms=("particle",),
        domain="optimization",
    )
    assert set(sq.ambiguous_terms_detected) == {"adamw", "muon", "soap"} - {"adamw"}
    ax = sq.to_arxiv_query()
    assert "cat:cs.LG" in ax
    assert "ANDNOT all:particle" in ax
    assert '"SOAP optimizer"' in sq.to_openalex_query()
    assert "SOAP optimizer" in sq.to_crossref_query()

    assert precision_at_k(["a", "b", "c"], {"a", "c"}, 2) == 0.5
    assert recall_at_k(["a", "b"], {"a", "c"}, 2) == 0.5
    assert mean_reciprocal_rank([(["x", "a"], {"a"}), (["b"], {"b"})]) == 0.75
    assert ndcg_at_k(["a", "b"], {"a": 3, "b": 1}, 2) == pytest.approx(1.0)
    assert ndcg_at_k(["x"], {}, 2) == 0.0


def test_mock_provider_structured_repair_and_accounting() -> None:
    class _Ans(BaseModel):
        value: int

    mock = MockLLMProvider(responses=["not-json", '{"value": 7}'])
    req = LLMRequest(
        messages=(ChatMessage(role=MessageRole.USER, content="give int"),),
        model_id="mock-deterministic-v1",
    )
    parsed, resps = generate_structured(mock, req, _Ans, max_repair_attempts=2)
    assert parsed.value == 7
    assert len(resps) == 2
    assert all(r.is_mock for r in resps)

    tracker = BudgetTracker(
        limits=LLMBudgetLimits(max_requests=2, max_total_tokens=100, max_cost_usd=1.0),
        pricing_table={
            ("openai", "m1"): PricingEntry("openai", "m1", 1.0, 2.0, "v1"),
        },
    )
    assert tracker.estimate_cost("openai", "m1", 1_000_000, 1_000_000).amount_usd == 3.0
    assert tracker.estimate_cost("openai", "unknown", 10, 10).is_known is False
    tracker.record_response(resps[0])
    tracker.record_response(resps[1])
    with pytest.raises(LLMProviderError) as exc:
        tracker.check_can_request(provider="mock", model_id="m")
    assert exc.value.category == LLMErrorCategory.BUDGET_EXCEEDED


def test_openai_compat_and_ollama_adapters_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    body = {
        "model": "test-model",
        "choices": [{"message": {"content": "hello"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
    }
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(200, content=json.dumps(body).encode())
        )
    )
    monkeypatch.setenv("TEST_RF_KEY", "sk-test-fake-00000000000000000")
    prov = OpenAICompatibleProvider(name="openai_test", api_key_env="TEST_RF_KEY", client=client)
    req = LLMRequest(
        messages=(ChatMessage(role=MessageRole.USER, content="hi"),), model_id="test-model"
    )
    resp = prov.generate(req)
    assert resp.content == "hello"
    assert resp.usage.total_tokens == 7
    assert resp.usage.is_estimated is False
    assert resp.is_mock is False

    ollama = build_ollama_provider(client=client)
    assert ollama.is_local is True
    assert ollama.generate(req).content == "hello"

    no_key = OpenAICompatibleProvider(name="nk", api_key_env="MISSING_RF_KEY_999", client=client)
    with pytest.raises(LLMProviderError) as exc:
        no_key.generate(req)
    assert exc.value.category == LLMErrorCategory.MISSING_CREDENTIALS


def test_provider_registry_blocks_silent_external_fallback() -> None:
    reg = ProviderRegistry(allow_external_inference=False)
    reg.register(MockLLMProvider(), set_default=True)
    reg.register(OpenAICompatibleProvider(name="cloud"), enabled=True)

    with pytest.raises(LLMProviderError) as exc:
        reg.get("cloud")
    assert exc.value.category == LLMErrorCategory.DATA_TRANSFER_BLOCKED

    reg.set_enabled("mock", False)
    with pytest.raises(LLMProviderError):
        reg.select_with_policy("mock", fallback="cloud", allow_cross_provider_fallback=False)


def test_tool_registry_permissions_approvals_and_prohibited() -> None:
    reg = ToolRegistry()
    register_default_tools(reg)

    with pytest.raises(ToolError):
        reg.register(
            RegisteredTool(
                definition=ToolDefinition(
                    name="bad.exec",
                    description="prohibited",
                    permissions=(ToolPermission.CODE_EXECUTION,),
                    risk_level=ToolRiskLevel.PROHIBITED,
                ),
                input_schema=BaseModel,
                output_schema=BaseModel,
                handler=lambda x: x,
            )
        )

    ctx_ok = ToolExecutionContext(granted_permissions=frozenset({ToolPermission.READ_METADATA}))
    out = reg.invoke(
        "research.validate_objective",
        {"statement": "Compare AdamW and SOAP calibration on tabular data"},
        ctx_ok,
    )
    assert out.model_dump()["valid"] is True

    # Missing permission denied
    ctx_none = ToolExecutionContext()
    with pytest.raises(ToolError):
        reg.invoke("research.validate_objective", {"statement": "hello world"}, ctx_none)

    # Approval-gated tool checks bound hash & expiration
    class _In(BaseModel):
        target: str

    class _Out(BaseModel):
        ok: bool

    reg.register(
        RegisteredTool(
            definition=ToolDefinition(
                name="doc.acquire",
                description="gated op",
                permissions=(ToolPermission.DOCUMENT_ACQUISITION,),
                requires_approval=True,
                is_read_only=False,
            ),
            input_schema=_In,
            output_schema=_Out,
            handler=lambda _i: _Out(ok=True),
        )
    )
    args = {"target": "paper.pdf"}
    expired = ToolApprovalGrant(
        tool_name="doc.acquire",
        args_sha256=hash_tool_args(args),
        approved_by="alice",
        expires_at=utc_now() - timedelta(minutes=5),
    )
    with pytest.raises(ToolError):
        reg.invoke(
            "doc.acquire",
            args,
            ToolExecutionContext(
                granted_permissions=frozenset({ToolPermission.DOCUMENT_ACQUISITION}),
                approval_grants=(expired,),
            ),
        )
    valid = ToolApprovalGrant(
        tool_name="doc.acquire",
        args_sha256=hash_tool_args(args),
        approved_by="alice",
        expires_at=utc_now() + timedelta(minutes=5),
    )
    assert (
        reg.invoke(
            "doc.acquire",
            args,
            ToolExecutionContext(
                granted_permissions=frozenset({ToolPermission.DOCUMENT_ACQUISITION}),
                approval_grants=(valid,),
            ),
        ).model_dump()["ok"]
        is True
    )


def test_objective_interpreter_and_plan_validator() -> None:
    interp = interpret_objective_deterministic(
        "Compare logistic regression, random forest and mlp calibration over five seeds"
    )
    assert interp.domain == "machine_learning"
    assert "calibration" in interp.evaluation_metrics

    good = ExperimentPlanOutput(
        title="Tabular Calibration",
        objective="Compare models",
        baselines=("logistic regression",),
        proposed_methods=("mlp",),
        split_strategy="stratified train/val/test split",
        metrics=("roc-auc", "brier"),
        statistical_tests=("wilcoxon",),
        seeds=(1, 2, 3, 4, 5),
        estimated_ram_mb=512,
        estimated_wall_seconds=120,
        requires_gpu=False,
    )
    assert validate_experiment_plan(good, budget=ResourceBudget(), has_gpu=False).valid is True

    bad = ExperimentPlanOutput(
        title="GPU Overload",
        objective="Too big",
        split_strategy="all data together",
        estimated_ram_mb=99999,
        estimated_wall_seconds=99999,
        requires_gpu=True,
    )
    rep = validate_experiment_plan(bad, budget=ResourceBudget(), has_gpu=False)
    assert rep.valid is False
    assert len(rep.critical_issues) >= 5
