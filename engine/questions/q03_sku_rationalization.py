"""
Q03: Which SKUs should die?

The canon's definition (CINDERHAVEN_CANONICAL.md, owner-signed 2026-12-02:
"2 of 50" kill, "22 of 50" review), computed against the database the way
sku-rationalization-framework scores it (scoring v2):

  velocity       = average units per store per week (raw.scan_data)
  loaded margin  = int_loaded_contribution_by_sku.loaded_margin_pct
  cannibalization = int_cannibalization_pairs risk, counted only with 30+ solo stores

A measure is a red flag when it sits in the portfolio's bottom quartile.
Kill = 2+ red flags, unless velocity is at or above the median (fast-seller
guard), which makes it review. Review = exactly 1 red flag. "Kill" means
examine first. Cut points live in config/thresholds.yaml.
"""
import yaml
from pathlib import Path

from engine.base import BaseQuestion
from engine.registry import registry
from api.models.schemas import VerdictResponse, QuestionMeta, KeyNumber, ChartData
from db.connection import query

_CFG = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "config" / "thresholds.yaml").read_text()
)["q03"]

# The scoring inputs, as sku-rationalization-framework's run_scoring.py reads them.
_SQL = """
SELECT
    pm.sku,
    pm.product_name,
    pm.product_line,
    v.uspw,
    m.loaded_margin_pct,
    c.cannibalization_risk,
    COALESCE(c.solo_stores, 0) AS solo_stores
FROM raw.product_master pm
LEFT JOIN (
    SELECT sku, AVG(units_sold) AS uspw
    FROM raw.scan_data
    GROUP BY sku
) v ON pm.sku = v.sku
LEFT JOIN (
    SELECT sku, loaded_margin_pct
    FROM public_intermediate.int_loaded_contribution_by_sku
) m ON pm.sku = m.sku
LEFT JOIN (
    SELECT sku, solo_stores,
           GREATEST(0, COALESCE(-velocity_delta_pct, 0)) AS cannibalization_risk
    FROM public_intermediate.int_cannibalization_pairs
) c ON pm.sku = c.sku
ORDER BY pm.product_line, pm.sku
"""


def classify(row: dict, cfg: dict) -> str:
    """Quadrant for one SKU: kill, review, other, or insufficient_data."""
    if row["uspw"] is None or row["loaded_margin_pct"] is None:
        return "insufficient_data"
    uspw = float(row["uspw"])
    margin = float(row["loaded_margin_pct"])
    risk = row["cannibalization_risk"]
    measured = risk is not None and int(row["solo_stores"] or 0) >= cfg["min_solo_stores"]
    red_flags = (
        (uspw < cfg["velocity_p25"])
        + (margin < cfg["margin_p25"])
        + (measured and float(risk) > cfg["cannibalization_high"])
    )
    if red_flags >= 2:
        return "review" if uspw >= cfg["velocity_p50"] else "kill"
    if red_flags == 1:
        return "review"
    return "other"


class SkuRationalizationQuestion(BaseQuestion):
    def meta(self) -> QuestionMeta:
        return QuestionMeta(
            id="q03",
            question="Which SKUs should die?",
            short_label="SKUs to kill?",
            source_piece="SKU Rationalization Framework",
            go_deeper_link="https://lailarallc.com/sku-rationalization",
            scenario="baseline",
        )

    def run(self) -> VerdictResponse:
        rows = query(_SQL)
        cfg = _CFG

        for r in rows:
            r["quadrant"] = classify(r, cfg)
        kill = sorted((r for r in rows if r["quadrant"] == "kill"), key=lambda r: float(r["uspw"]))
        review = sorted((r for r in rows if r["quadrant"] == "review"), key=lambda r: float(r["uspw"]))

        n_kill = len(kill)
        n_review = len(review)
        n_total = len(rows)
        floors = "velocity, loaded margin, cannibalization"

        if n_kill == 0:
            verdict = (
                f"No SKUs qualify for the kill list today. "
                f"None of the {n_total} SKUs has two or more of the three measures "
                f"({floors}) in the portfolio's bottom quartile. "
                f"{n_review} SKUs are on review with one measure in the bottom quartile."
            )
            verdict_detail = "no kills"
        else:
            worst = kill[0]
            verdict = (
                f"{n_kill} of {n_total} SKUs are kill candidates: two or more of three measures "
                f"({floors}) sit in the portfolio's bottom quartile. Kill means examine first. "
                f"Slowest: {worst['product_name']}, "
                f"{float(worst['uspw']):.1f} units/store/week at "
                f"{float(worst['loaded_margin_pct']):.0%} loaded margin. "
                f"{n_review} more SKUs are on review with one measure in the bottom quartile."
            )
            verdict_detail = f"{n_kill} kill candidates"

        chart_data = ChartData(
            type="bar",
            title="Kill and review SKUs: velocity vs. the bottom-quartile floor",
            data=[
                {
                    "sku": r["product_name"],
                    "velocity": round(float(r["uspw"]), 2),
                    "benchmark": cfg["velocity_p25"],
                    "margin_pct": round(float(r["loaded_margin_pct"]), 4),
                    "quadrant": r["quadrant"],
                }
                for r in (kill + review)[:12]
            ],
            x_key="sku",
            y_key="velocity",
            unit="units/week",
        )

        return VerdictResponse(
            question_id="q03",
            question=self.meta().question,
            verdict=verdict,
            verdict_detail=verdict_detail,
            key_numbers=[
                KeyNumber(label="Kill candidates", value=f"{n_kill} of {n_total}",
                          context="2+ of 3 measures in the bottom quartile; examine first"),
                KeyNumber(label="Review", value=f"{n_review} of {n_total}",
                          context="1 measure in the bottom quartile"),
                KeyNumber(label="Velocity floor", value=f"{cfg['velocity_p25']:.2f} units/store/wk",
                          context="bottom quartile of the portfolio"),
            ],
            chart=chart_data,
            rule_explanation=(
                f"Canon definition (SKU Rationalization Framework, scoring v2, all-time data). "
                f"Three measures: velocity = average units per store per week from scan data; "
                f"loaded margin = margin after freight and overhead; cannibalization = velocity lost "
                f"in stores carrying a sibling SKU, counted only with {cfg['min_solo_stores']}+ solo stores. "
                f"A measure is a red flag in the portfolio's bottom quartile: velocity < "
                f"{cfg['velocity_p25']:.2f}, loaded margin < {cfg['margin_p25']:.1%}, "
                f"cannibalization > {cfg['cannibalization_high']:.4f}. "
                f"Kill = 2+ red flags, unless velocity is at or above the median "
                f"({cfg['velocity_p50']:.2f}), which makes it review. Review = exactly 1 red flag."
            ),
            go_deeper_link=self.meta().go_deeper_link,
            go_deeper_label=self.meta().source_piece,
            scenario=self.meta().scenario,
            source_piece=self.meta().source_piece,
        )


registry.register(SkuRationalizationQuestion())
