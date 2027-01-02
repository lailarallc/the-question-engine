"""
Q02: Can I afford this retailer launch?

For each retailer, computes how quickly top-line revenue covers the promotional
investment ("revenue-coverage months" = promo ÷ average monthly revenue). This is a
LIQUIDITY signal, not a profitability one — revenue is not margin. The verdict makes
that distinction explicit and anchors affordability to the modeled launch economics
in the "Cost of Saying Yes" piece, where a launch of this size needs working capital
at its Month-1 trough before payment terms catch up.

Figures reconcile to CINDERHAVEN_CANONICAL.md (Launch economics: gross Year 1
$637,312 / net cash Year 1 −$1,584 / peak cash trough −$91,979).
"""
import yaml
from pathlib import Path

from engine.base import BaseQuestion
from engine.registry import registry
from api.models.schemas import VerdictResponse, QuestionMeta, KeyNumber, ChartData
from db.connection import query

_CFG = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "config" / "thresholds.yaml").read_text()
)["q02"]

# Modeled launch economics from the "Cost of Saying Yes" piece (CINDERHAVEN_CANONICAL.md).
# These are the source-piece reality check: revenue coverage looks fast, but a launch of
# this size has to fund a cash trough before the first payment clears.
_MODELED_GROSS_YEAR1 = 637_312
_MODELED_NET_CASH_YEAR1 = -1_583.89   # prints -$1,584
_MODELED_PEAK_TROUGH = -91_978.67     # trough; shown as a $91,979 financing need, Month 1

_SQL_REVENUE = """
SELECT
    dr.retailer_name,
    SUM(fo.total_value)                       AS total_revenue,
    MIN(fo.po_date)                           AS first_order,
    MAX(fo.po_date)                           AS last_order,
    EXTRACT(MONTH FROM AGE(MAX(fo.po_date), MIN(fo.po_date))) +
        EXTRACT(YEAR FROM AGE(MAX(fo.po_date), MIN(fo.po_date))) * 12 AS relationship_months
FROM public_marts.fct_retailer_orders fo
JOIN public_marts.dim_retailers dr ON fo.retailer_id = dr.retailer_id
GROUP BY dr.retailer_name
"""

_SQL_PROMO = """
SELECT
    retailer,
    SUM(promo_cost) AS total_promo_cost,
    COUNT(promo_cost) AS with_cost,
    COUNT(*)        AS promo_count
FROM public_marts.fct_promotions
GROUP BY retailer
"""


def _fmt_months(m: float) -> str:
    return "< 1 month" if m < 1 else f"{m:.0f} months"


class RetailerLaunchCostQuestion(BaseQuestion):
    def meta(self) -> QuestionMeta:
        return QuestionMeta(
            id="q02",
            question="Can I afford this retailer launch?",
            short_label="Afford the retailer launch?",
            source_piece="Cost of Saying Yes",
            go_deeper_link="https://launch-cost.lailarallc.com",
            scenario="baseline",
        )

    def run(self) -> VerdictResponse:
        revenue_rows = {r["retailer_name"]: r for r in query(_SQL_REVENUE)}
        promo_rows = {r["retailer"]: r for r in query(_SQL_PROMO)}
        # No promotion in the data has a cost: name it as missing, never as $0 (owner, 2027-01-01).
        promo_known = any(r["with_cost"] for r in promo_rows.values())

        combined = []
        for name, rev in revenue_rows.items():
            promo = promo_rows.get(name, {})
            total_promo = float(promo.get("total_promo_cost") or 0)
            total_rev = float(rev["total_revenue"] or 0)
            months = float(rev["relationship_months"] or 1)
            monthly_rev = total_rev / max(months, 1)
            # Revenue-coverage months: how long top-line revenue takes to cover the
            # promo outlay. A liquidity proxy — NOT a payback/ROI on profit.
            coverage_months = total_promo / monthly_rev if monthly_rev > 0 else 999

            combined.append({
                "retailer_name": name,
                "total_revenue": total_rev,
                "total_promo": total_promo,
                "relationship_months": months,
                "coverage_months": coverage_months,
                "revenue_to_promo": total_rev / total_promo if total_promo > 0 else 0,
            })

        combined.sort(key=lambda x: x["coverage_months"], reverse=True)
        worst = combined[0]  # slowest revenue coverage
        cfg = _CFG
        total_promo_all = sum(r["total_promo"] for r in combined)
        net_cash_str = f"-${abs(_MODELED_NET_CASH_YEAR1):,.0f}"
        trough_str = f"${abs(_MODELED_PEAK_TROUGH):,.0f}"
        modeled = (
            f"the Cost of Saying Yes model shows a launch of this size needs {trough_str} of "
            f"working capital at its Month-1 trough and still sits at {net_cash_str} at Month 12 "
            f"on ${_MODELED_GROSS_YEAR1:,.0f} of gross revenue, once free fills, COGS, trade "
            f"spend, and payment terms are counted"
        )

        if not promo_known:
            verdict = (
                f"What the promotions cost is not in this data, so this page cannot say how fast a "
                f"retailer's revenue covers them. What it can say: {modeled}. Judge a launch on "
                f"contribution margin and cash runway."
            )
            verdict_detail = "promotion costs are not in this data"
        elif worst["coverage_months"] > cfg["breakeven_months_threshold"]:
            verdict = (
                f"Your slowest launch, {worst['retailer_name']}, needs "
                f"{_fmt_months(worst['coverage_months'])} of revenue just to cover its promo outlay, "
                f"beyond the {cfg['breakeven_months_threshold']}-month coverage ceiling. And revenue "
                f"coverage is not profit: {modeled}. Model contribution margin and working capital "
                f"before committing."
            )
            verdict_detail = "slow coverage + a cash trough to fund"
        else:
            verdict = (
                f"Revenue covers promo spend fast: even the slowest of your retailers "
                f"({worst['retailer_name']}) recovers its promo outlay in "
                f"{_fmt_months(worst['coverage_months'])} of revenue. But revenue coverage is not "
                f"profit: {modeled}. Judge a launch on contribution margin and cash runway, not on "
                f"how fast sales cover the promo check."
            )
            verdict_detail = "revenue covers promo fast; cash is the real test"

        chart_data = ChartData(
            type="bar",
            title="Revenue-to-promo coverage ratio by retailer" if promo_known
                  else "Revenue-to-promo coverage ratio: promotion costs are not in this data",
            data=[
                {
                    "retailer": r["retailer_name"],
                    "revenue_to_promo": round(r["revenue_to_promo"], 2),
                    "coverage_months": round(r["coverage_months"], 1),
                }
                for r in (combined[:8] if promo_known else [])
            ],
            x_key="retailer",
            y_key="revenue_to_promo",
            unit="×",
        )

        return VerdictResponse(
            question_id="q02",
            question=self.meta().question,
            verdict=verdict,
            verdict_detail=verdict_detail,
            key_numbers=[
                KeyNumber(
                    label="Slowest revenue-coverage",
                    value=_fmt_months(worst["coverage_months"]) if promo_known else "Not in this data",
                    context=worst["retailer_name"] if promo_known else "needs promotion costs",
                ),
                KeyNumber(
                    label="Modeled peak financing need",
                    value=f"${abs(_MODELED_PEAK_TROUGH):,.0f}",
                    context=f"Month 1, on ${_MODELED_GROSS_YEAR1:,.0f} gross: Cost of Saying Yes launch model",
                ),
                KeyNumber(
                    label="Total promo investment",
                    value=f"${total_promo_all:,.0f}" if promo_known else "Not in this data",
                ),
            ],
            chart=chart_data,
            rule_explanation=(
                f"Revenue-coverage months = total promo investment ÷ average monthly revenue, a "
                f"liquidity proxy, not profitability. Affordability depends on contribution margin and "
                f"cash runway; the Cost of Saying Yes model puts the peak financing need at "
                f"${abs(_MODELED_PEAK_TROUGH):,.0f} and year-one net cash at "
                f"-${abs(_MODELED_NET_CASH_YEAR1):,.0f} on ${_MODELED_GROSS_YEAR1:,.0f} gross. "
                f"Coverage ceiling: {cfg['breakeven_months_threshold']} months."
            ),
            go_deeper_link=self.meta().go_deeper_link,
            go_deeper_label=self.meta().source_piece,
            scenario=self.meta().scenario,
            source_piece=self.meta().source_piece,
        )


registry.register(RetailerLaunchCostQuestion())
