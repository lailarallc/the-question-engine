"""
Q04: Where is my trade spend going?

Uses BASELINE scenario: every retailer deduction in the mart, including disputed and
expired ones. The marts hold no distressed layer.

Rule: if operational waste exceeds UNPLANNED_THRESHOLD of total deductions,
verdict is "you have a leakage problem." Operational waste is the canon's
definition (deductions.operational_waste_ex_billback): every retailer deduction
type except promo billback. Window = the canon's trailing_36m, 2023-01-01 to
2025-12-31 by deduction date.

Thresholds calibrated from Trade Spend Diagnostic piece.
"""
import yaml
from pathlib import Path

from engine.base import BaseQuestion
from engine.registry import registry
from api.models.schemas import VerdictResponse, QuestionMeta, KeyNumber, ChartData
from db.connection import query

_CFG = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "config" / "thresholds.yaml").read_text()
)["q04"]

# Planned = promo billback (agreed-in-advance trade spend). Every other type is
# operational waste, as canonical_gather.sql defines it (deduction_type <> 'promo_billback').
_PLANNED_TYPE = "promo_billback"

_SQL_DEDUCTIONS = """
SELECT
    LOWER(deduction_type)                        AS deduction_type,
    SUM(deduction_amount)                        AS gross_amount,
    SUM(net_deduction_amount)                    AS net_amount,
    COUNT(*)                                     AS count,
    ROUND(AVG(typical_recovery_rate)::numeric, 4) AS avg_recovery_rate
FROM public_marts.fct_retailer_deductions
WHERE deduction_date BETWEEN DATE '2023-01-01' AND DATE '2025-12-31'
GROUP BY LOWER(deduction_type)
ORDER BY gross_amount DESC
"""

# No filter on funding_mechanism: no row has the value 'manufacturer'. The actual
# values (off_invoice, MCB, scan_based, billback) are all manufacturer-funded, same
# fix as q02 (FAILURES.md 2026-06-10). Total = canonical trade.promotional_spend.trailing_36m.
_SQL_PROMO = """
SELECT
    SUM(promo_cost)                AS total_promo_cost,
    SUM(promo_cost)                AS mfr_funded,
    COUNT(promo_cost)              AS with_cost,
    COUNT(*)                       AS promo_count
FROM public_marts.fct_promotions
"""


class TradeSpendQuestion(BaseQuestion):
    def meta(self) -> QuestionMeta:
        return QuestionMeta(
            id="q04",
            question="Where is my trade spend going?",
            short_label="Trade spend going where?",
            source_piece="Trade Spend Data Diagnostic",
            go_deeper_link="https://trade-spend.lailarallc.com",
            scenario="baseline",
        )

    def run(self) -> VerdictResponse:
        ded_rows = query(_SQL_DEDUCTIONS)
        promo_row = query(_SQL_PROMO)[0]

        total_deductions = sum(float(r["gross_amount"]) for r in ded_rows)
        unplanned_amount = sum(
            float(r["gross_amount"]) for r in ded_rows
            if r["deduction_type"] != _PLANNED_TYPE
        )
        planned_amount = total_deductions - unplanned_amount
        mfr_promo = float(promo_row["mfr_funded"] or 0)
        # No promotion in the data has a cost: name it as missing, never as $0 (owner, 2027-01-01).
        promo_known = bool(promo_row["with_cost"])

        unplanned_rate = unplanned_amount / total_deductions if total_deductions > 0 else 0
        cfg = _CFG

        if unplanned_rate > cfg["unplanned_deduction_threshold"]:
            verdict = (
                f"{unplanned_rate:.0%} of your deductions in 2023-2025 are operational waste: "
                f"every deduction type except promo billback, money that was never agreed to in advance. "
                f"The engine's ceiling is {cfg['unplanned_deduction_threshold']:.0%}. "
                f"That gap represents ${unplanned_amount - total_deductions * cfg['unplanned_deduction_threshold']:,.0f} "
                f"in recoverable or preventable spend."
            )
            verdict_detail = "leakage problem"
        else:
            verdict = (
                f"Trade spend looks controlled: {unplanned_rate:.0%} of deductions in 2023-2025 are "
                f"operational waste, "
                f"within the {cfg['unplanned_deduction_threshold']:.0%} ceiling. "
                + (f"Total manufacturer promo investment: ${mfr_promo:,.0f}. " if promo_known
                   else "What the promotions cost is not in this data. ") +
                f"No structural leakage detected."
            )
            verdict_detail = "within range"

        chart_data = ChartData(
            type="bar",
            title="Gross deductions by type, 2023-2025",
            data=[
                {
                    "type": r["deduction_type"].replace("_", " ").title(),
                    "gross_amount": float(r["gross_amount"]),
                    "net_amount": float(r["net_amount"]),
                }
                for r in ded_rows[:10]
            ],
            x_key="type",
            y_key="gross_amount",
            unit="dollars",
        )

        return VerdictResponse(
            question_id="q04",
            question=self.meta().question,
            verdict=verdict,
            verdict_detail=verdict_detail,
            key_numbers=[
                KeyNumber(label="Total deductions", value=f"${total_deductions:,.0f}",
                          context="retailer, 2023-2025"),
                KeyNumber(
                    label="Operational waste share",
                    value=f"{unplanned_rate:.0%}",
                    context=f"${unplanned_amount:,.0f}: every type except promo billback",
                ),
                KeyNumber(label="Manufacturer promo spend",
                          value=f"${mfr_promo:,.0f}" if promo_known else "Not in this data"),
            ],
            chart=chart_data,
            rule_explanation=(
                f"Operational waste = every retailer deduction type except promo billback "
                f"(the canon's definition), deductions dated 2023-01-01 to 2025-12-31 (trailing 36 months). "
                f"Fires when operational waste > {cfg['unplanned_deduction_threshold']:.0%} of total deductions. "
                f"Uses baseline scenario: every retailer deduction, including expired and disputed. "
                f"Thresholds from Trade Spend Diagnostic."
            ),
            go_deeper_link=self.meta().go_deeper_link,
            go_deeper_label=self.meta().source_piece,
            scenario=self.meta().scenario,
            source_piece=self.meta().source_piece,
        )


registry.register(TradeSpendQuestion())
