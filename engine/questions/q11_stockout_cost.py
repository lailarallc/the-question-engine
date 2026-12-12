"""
Q11: What did the orders I couldn't fill actually cost me?

Measures implied revenue lost to on-shelf stockouts: active SKU-store
authorizations with weeks of zero scans after the store was authorized
(product was supposed to be on shelf but wasn't selling).

Rule: if total implied stockout cost > STOCKOUT_COST_THRESHOLD, verdict fires
naming the total figure and the single worst offending SKU.

Computation avoids a CROSS JOIN over store-weeks: for each active authorization,
authorized weeks = scan weeks (fct_scan_data range) ending on or after
fct_distribution.authorized_date; zero weeks = authorized weeks minus
fct_distribution.weeks_with_sales, floored at 0. Weeks before a store was
authorized are not stockouts (fixed 2026-12-12; before that every store was
charged the full scan range).

Routes to: The 150 Cases You Didn't Ship.
"""
import math
from datetime import date, datetime

import yaml
from pathlib import Path

from engine.base import BaseQuestion, NoDataError
from engine.registry import registry
from api.models.schemas import VerdictResponse, QuestionMeta, KeyNumber, ChartData
from db.connection import query

_CFG = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "config" / "thresholds.yaml").read_text()
)["q11"]

# One row per active authorization (about 10K rows), with the scan-week range on
# every row. Weeks per authorization are counted in Python (authorized_weeks).
_SQL_AUTHORIZATIONS = """
WITH scan_range AS (
    SELECT MIN(week_ending) AS first_week, MAX(week_ending) AS last_week
    FROM public_marts.fct_scan_data
)
SELECT
    d.sku,
    d.store_id,
    dp.product_name,
    d.authorized_date,
    d.weeks_with_sales,
    d.avg_weekly_units,
    dp.wholesale_price,
    sr.first_week,
    sr.last_week
FROM public_marts.fct_distribution d
CROSS JOIN scan_range sr
JOIN public_marts.dim_products dp ON dp.sku = d.sku
WHERE d.is_active = true
"""


def _as_date(value) -> date:
    return value.date() if isinstance(value, datetime) else value


def authorized_weeks(authorized_date, first_week, last_week) -> int:
    """
    Number of scan weeks (first_week, first_week + 7 days, ... last_week) whose
    week_ending falls on or after authorized_date. A store authorized before the
    scan range gets every week; one authorized after it gets none.
    """
    authorized_date, first_week, last_week = (
        _as_date(authorized_date), _as_date(first_week), _as_date(last_week)
    )
    total_weeks = math.ceil((last_week - first_week).days / 7 + 1)
    if authorized_date <= first_week:
        return total_weeks
    weeks_before = math.ceil((authorized_date - first_week).days / 7)
    return max(total_weeks - weeks_before, 0)


class StockoutCostQuestion(BaseQuestion):
    def meta(self) -> QuestionMeta:
        return QuestionMeta(
            id="q11",
            question="What did the orders I couldn't fill actually cost me?",
            short_label="Stockout cost?",
            source_piece="The 150 Cases You Didn't Ship",
            go_deeper_link="https://lailarallc.com/the-150-cases-you-didnt-ship",
            scenario="baseline",
        )

    def run(self) -> VerdictResponse:
        rows = query(_SQL_AUTHORIZATIONS)
        if rows and (rows[0]["first_week"] is None or rows[0]["last_week"] is None):
            raise NoDataError("q11: fct_scan_data has no weeks")

        by_sku_totals: dict[str, dict] = {}
        stores = set()
        zero_weeks = 0
        total_lost = 0.0
        for r in rows:
            weeks = authorized_weeks(r["authorized_date"], r["first_week"], r["last_week"])
            zero = max(weeks - int(r["weeks_with_sales"] or 0), 0)
            if zero == 0:
                continue
            # An authorization that never scanned has no selling rate: its weeks
            # count, its dollars do not (same as the SQL SUM skipping NULLs).
            avg_units = r["avg_weekly_units"]
            lost = float(avg_units) * zero * float(r["wholesale_price"]) if avg_units is not None else 0.0

            zero_weeks += zero
            total_lost += lost
            stores.add(r["store_id"])
            sku = by_sku_totals.setdefault(
                r["sku"], {"product_name": r["product_name"], "zero_weeks": 0, "implied_lost": 0.0}
            )
            sku["zero_weeks"] += zero
            sku["implied_lost"] += lost

        if not by_sku_totals:
            raise NoDataError("q11: no stockout data returned")

        by_sku = sorted(
            by_sku_totals.values(),
            key=lambda s: (-s["implied_lost"], -s["zero_weeks"], s["product_name"]),
        )[:8]
        total_lost = round(total_lost)
        active_stores = len(stores)
        cfg = _CFG

        worst = by_sku[0]
        worst_lost = round(worst["implied_lost"])

        if total_lost > cfg["stockout_cost_threshold"]:
            verdict = (
                f"${total_lost:,.0f} in implied revenue was left on the shelf: "
                f"active SKU-store authorizations with zero scan velocity across {zero_weeks:,} store-weeks "
                f"after authorization. "
                f"Worst offender: {worst['product_name']} at ${worst_lost:,.0f} implied lost "
                f"({worst['zero_weeks']:,} zero-velocity weeks). "
                f"Every zero-scan week at an authorized store is a stockout you paid to be in."
            )
            verdict_detail = f"${total_lost:,.0f} implied stockout cost"
        else:
            verdict = (
                f"Stockout exposure is within range: ${total_lost:,.0f} in implied lost revenue "
                f"across {zero_weeks:,} zero-velocity store-weeks at {active_stores} authorized locations. "
                f"Below the ${cfg['stockout_cost_threshold']:,.0f} threshold. "
                f"Worst SKU: {worst['product_name']} at ${worst_lost:,.0f}."
            )
            verdict_detail = "within range"

        chart_data = ChartData(
            type="bar",
            title="Implied stockout cost by SKU",
            data=[
                {
                    "sku": s["product_name"],
                    "implied_lost": float(round(s["implied_lost"])),
                    "zero_weeks": s["zero_weeks"],
                }
                for s in by_sku
            ],
            x_key="sku",
            y_key="implied_lost",
            unit="dollars",
        )

        return VerdictResponse(
            question_id="q11",
            question=self.meta().question,
            verdict=verdict,
            verdict_detail=verdict_detail,
            key_numbers=[
                KeyNumber(
                    label="Implied stockout cost",
                    value=f"${total_lost:,.0f}",
                    context="authorized stores, zero velocity",
                ),
                KeyNumber(
                    label="Zero-velocity store-weeks",
                    value=f"{zero_weeks:,}",
                    context="active SKU × store weeks with no scan, since authorization",
                ),
                KeyNumber(
                    label="Worst SKU",
                    value=worst["product_name"],
                    context=f"${worst_lost:,.0f} implied",
                ),
            ],
            chart=chart_data,
            rule_explanation=(
                f"Stockout weeks = for each active fct_distribution record (is_active=true), "
                f"the fct_scan_data weeks ending on or after its authorized_date, "
                f"minus the weeks it had any scan (weeks_with_sales, counted over all weeks), floored at 0. "
                f"Weeks before a store was authorized are not counted. "
                f"Implied cost = stockout weeks × avg_weekly_units (average units in the weeks it scanned) × wholesale_price; "
                f"an authorization that never scanned adds stockout weeks but no dollars. "
                f"Fires when total implied cost > ${cfg['stockout_cost_threshold']:,.0f}. "
                f"Routes to The 150 Cases You Didn't Ship."
            ),
            go_deeper_link=self.meta().go_deeper_link,
            go_deeper_label=self.meta().source_piece,
            scenario=self.meta().scenario,
            source_piece=self.meta().source_piece,
        )


registry.register(StockoutCostQuestion())
