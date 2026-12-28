"""Token and cost accounting with hard budget enforcement (WP3.12)."""

from __future__ import annotations

from dataclasses import dataclass, field

from researchforge.llm.contracts import (
    CostEstimate,
    LLMErrorCategory,
    LLMProviderError,
    LLMResponse,
)


@dataclass(frozen=True, slots=True)
class PricingEntry:
    provider: str
    model_id: str
    input_per_million_usd: float
    output_per_million_usd: float
    pricing_version: str


@dataclass(frozen=True, slots=True)
class LLMBudgetLimits:
    max_requests: int = 20
    max_total_tokens: int = 50_000
    max_cost_usd: float = 0.0
    allow_unknown_pricing: bool = True


@dataclass
class BudgetTracker:
    """Tracks actual token usage and halts requests before breaching hard budgets."""

    limits: LLMBudgetLimits = field(default_factory=LLMBudgetLimits)
    pricing_table: dict[tuple[str, str], PricingEntry] = field(default_factory=dict)
    requests_used: int = 0
    input_tokens_used: int = 0
    output_tokens_used: int = 0
    cost_usd_used: float = 0.0
    has_unknown_cost: bool = False

    @property
    def total_tokens_used(self) -> int:
        return self.input_tokens_used + self.output_tokens_used

    def check_can_request(self, *, provider: str, model_id: str, estimated_tokens: int = 0) -> None:
        if self.requests_used >= self.limits.max_requests:
            raise LLMProviderError(
                f"LLM request budget exhausted ({self.requests_used}/{self.limits.max_requests}).",
                category=LLMErrorCategory.BUDGET_EXCEEDED,
                provider=provider,
            )
        if self.total_tokens_used + estimated_tokens > self.limits.max_total_tokens:
            raise LLMProviderError(
                f"LLM token budget would be exceeded "
                f"({self.total_tokens_used}+{estimated_tokens} > {self.limits.max_total_tokens}).",
                category=LLMErrorCategory.BUDGET_EXCEEDED,
                provider=provider,
            )
        if self.limits.max_cost_usd > 0 and self.cost_usd_used >= self.limits.max_cost_usd:
            raise LLMProviderError(
                f"LLM cost budget exhausted (${self.cost_usd_used:.4f} >= "
                f"${self.limits.max_cost_usd:.4f}).",
                category=LLMErrorCategory.BUDGET_EXCEEDED,
                provider=provider,
            )
        if (
            not self.limits.allow_unknown_pricing
            and provider != "mock"
            and (provider, model_id) not in self.pricing_table
        ):
            raise LLMProviderError(
                f"Unknown pricing for {provider}/{model_id} blocked by budget policy.",
                category=LLMErrorCategory.BUDGET_EXCEEDED,
                provider=provider,
            )

    def estimate_cost(
        self, provider: str, model_id: str, input_tokens: int, output_tokens: int
    ) -> CostEstimate:
        if provider == "mock":
            return CostEstimate(amount_usd=0.0, pricing_version="mock-free", is_known=True)
        entry = self.pricing_table.get((provider, model_id))
        if entry is None:
            return CostEstimate(amount_usd=None, pricing_version=None, is_known=False)
        cost = (input_tokens / 1_000_000.0) * entry.input_per_million_usd + (
            output_tokens / 1_000_000.0
        ) * entry.output_per_million_usd
        return CostEstimate(
            amount_usd=round(cost, 8),
            pricing_version=entry.pricing_version,
            is_known=True,
        )

    def record_response(self, response: LLMResponse) -> CostEstimate:
        self.requests_used += 1
        self.input_tokens_used += response.usage.input_tokens
        self.output_tokens_used += response.usage.output_tokens
        cost = (
            response.cost
            if response.cost.is_known
            else self.estimate_cost(
                response.provider,
                response.model_id,
                response.usage.input_tokens,
                response.usage.output_tokens,
            )
        )
        if cost.is_known and cost.amount_usd is not None:
            self.cost_usd_used += cost.amount_usd
        else:
            self.has_unknown_cost = True
        return cost

    def summary(self) -> dict[str, object]:
        return {
            "requests_used": self.requests_used,
            "max_requests": self.limits.max_requests,
            "input_tokens_used": self.input_tokens_used,
            "output_tokens_used": self.output_tokens_used,
            "total_tokens_used": self.total_tokens_used,
            "max_total_tokens": self.limits.max_total_tokens,
            "cost_usd_used": round(self.cost_usd_used, 6),
            "has_unknown_cost": self.has_unknown_cost,
        }
