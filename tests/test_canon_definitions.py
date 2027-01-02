"""
Owner ruling 2026-12-12: the canon is the source of truth. These tests pin each
figure that moved to the canon's definition (DECISIONS.md, 2026-12-12). No DB:
queries are mocked, and the SQL text itself is checked where a mock can't see it.
"""
import json
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parent.parent
CANON = json.loads((ROOT / "reference" / "canonical_values.json").read_text(encoding="utf-8"))
THRESHOLDS = yaml.safe_load((ROOT / "config" / "thresholds.yaml").read_text(encoding="utf-8"))


def _kn(result, label):
    return next(k for k in result.key_numbers if k.label == label)


# ── q03: kill / review = sku-rationalization-framework scoring v2 ──────────

def _q03_fixture_rows():
    path = ROOT / "tests" / "fixtures" / "q03_scoring_inputs_2026-12-12.json"
    return json.loads(path.read_text(encoding="utf-8"))["rows"]


def test_q03_cut_points_are_the_canon_keys():
    cfg = THRESHOLDS["q03"]
    assert cfg["velocity_p25"] == CANON["sku_scoring"]["velocity_uspw_p25"]["all_time"]
    assert round(cfg["margin_p25"] * 100, 2) == CANON["sku_scoring"]["loaded_margin_pct_p25"]["all_time"]


def test_q03_reads_the_scoring_inputs_the_framework_reads():
    from engine.questions import q03_sku_rationalization as q03

    for source in ("raw.scan_data", "AVG(units_sold)", "int_loaded_contribution_by_sku",
                   "int_cannibalization_pairs", "solo_stores"):
        assert source in q03._SQL


def test_q03_database_snapshot_gives_the_canon_counts():
    """The 2026-12-12 DB inputs score to 2 kill / 22 review, the signed canon."""
    from engine.questions.q03_sku_rationalization import SkuRationalizationQuestion

    with patch("engine.questions.q03_sku_rationalization.query", return_value=_q03_fixture_rows()):
        result = SkuRationalizationQuestion().run()

    kill = CANON["sku_scoring"]["quadrant_kill_count"]["all_time"]
    review = CANON["sku_scoring"]["quadrant_review_count"]["all_time"]
    assert _kn(result, "Kill candidates").value == f"{kill} of 50"
    assert _kn(result, "Review").value == f"{review} of 50"
    assert result.verdict_detail == f"{kill} kill candidates"
    assert "Kill means examine first" in result.verdict


def test_q03_classify_rules():
    from engine.questions.q03_sku_rationalization import classify

    cfg = THRESHOLDS["q03"]
    base = {"cannibalization_risk": 0.0, "solo_stores": 0}
    slow, thin = cfg["velocity_p25"] - 0.01, cfg["margin_p25"] - 0.0001
    assert classify({**base, "uspw": slow, "loaded_margin_pct": thin}, cfg) == "kill"
    assert classify({**base, "uspw": slow, "loaded_margin_pct": 0.60}, cfg) == "review"
    assert classify({**base, "uspw": 10.0, "loaded_margin_pct": 0.60}, cfg) == "other"
    # Fast-seller guard: margin and cannibalization both red, velocity at the median.
    risky = {"cannibalization_risk": 0.5, "solo_stores": 40}
    assert classify({**risky, "uspw": cfg["velocity_p50"], "loaded_margin_pct": thin}, cfg) == "review"
    # Cannibalization only counts with enough solo stores.
    few = {"cannibalization_risk": 0.5, "solo_stores": cfg["min_solo_stores"] - 1}
    assert classify({**few, "uspw": slow, "loaded_margin_pct": 0.60}, cfg) == "review"
    assert classify({**base, "uspw": None, "loaded_margin_pct": 0.5}, cfg) == "insufficient_data"


# ── q04: operational waste = every type except promo billback, trailing 36m ─

def test_q04_operational_waste_is_every_type_but_promo_billback():
    from engine.questions import q04_trade_spend as q04
    from engine.questions.q04_trade_spend import TradeSpendQuestion

    assert "DATE '2023-01-01' AND DATE '2025-12-31'" in q04._SQL_DEDUCTIONS
    rows = [
        {"deduction_type": t, "gross_amount": a, "net_amount": a, "count": 1, "avg_recovery_rate": 0}
        for t, a in (("promo_billback", 145_036.65), ("slotting", 149_028.58), ("label_fine", 141_691.83),
                     ("pallet_fine", 144_981.23), ("short_ship", 77_541.01), ("damaged", 153_350.92),
                     ("spoilage", 148_516.83), ("pricing_error", 148_213.45), ("late_delivery", 8_107.03))
    ]

    def fake_query(sql, params=None):
        if "fct_promotions" in sql:
            return [{"total_promo_cost": 328_890.88, "mfr_funded": 328_890.88, "with_cost": 1, "promo_count": 1}]
        return rows

    with patch("engine.questions.q04_trade_spend.query", side_effect=fake_query):
        result = TradeSpendQuestion().run()

    total = CANON["deductions"]["retailer_total"]["trailing_36m"]
    waste = CANON["deductions"]["operational_waste_ex_billback"]["trailing_36m"]
    assert _kn(result, "Total deductions").value == f"${total:,.0f}"
    assert _kn(result, "Operational waste share").value == f"{waste / total:.0%}"
    assert f"${waste:,.0f}" in _kn(result, "Operational waste share").context
    assert result.verdict_detail == "leakage problem"


# ── q07: complete case dimensions = L, W, H and case weight (freight class) ─

def test_q07_dimension_errors_include_case_weight():
    from engine.questions import q07_product_data_preflight as q07

    block = q07._SQL.split("AS weight_errors")[1].split("AS dimension_errors")[0]
    assert "case_length_in" in block and "case_weight_lbs" in block
    block = q07._SQL_BAD_SKUS.split("AS weight_issue")[1].split("AS dimension_issue")[0]
    assert "case_length_in" in block and "case_weight_lbs" in block


# ── q08: compliance includes pallet fines ───────────────────────────────────

def test_q08_compliance_filter_counts_pallet_fines():
    from engine.questions import q08_weight_cost as q08

    assert "'%pallet%'" in q08._SQL_COMPLIANCE_DEDUCTIONS
    assert "'%label%'" in q08._SQL_COMPLIANCE_DEDUCTIONS


# ── q10: win rate per disputed dollar, cross-channel ────────────────────────

def _q10_fake_query(recovered, disputed, n=100):
    def fake_query(sql, params=None):
        if "int_all_disputes" in sql:
            return [{"disputes_filed": n, "recovered": recovered, "disputed_amount": disputed}]
        if "total_gross" in sql:
            return [{"total_gross": 1_000_000.0, "total_net": 900_000.0, "total_recovered": 50_000.0,
                     "open_amount": 0.0, "disputed_amount": 300_000.0, "expired_amount": 520_000.0,
                     "open_count": 0, "disputed_count": 100, "expired_count": 300,
                     "avg_recovery_rate": 0.4}]
        return [{"retailer_name": "National mass retailer", "gross_deductions": 1_000_000.0,
                 "expired_amount": 520_000.0, "recovered": 50_000.0}]
    return fake_query


def test_q10_win_rate_is_recovered_per_disputed_dollar():
    from engine.questions.q10_deduction_recovery import DeductionRecoveryQuestion

    with patch("engine.questions.q10_deduction_recovery.query",
               side_effect=_q10_fake_query(196_694.71, 469_194.29, 6_011)):
        result = DeductionRecoveryQuestion().run()

    canon = CANON["deductions_recovery"]["cross_channel_recovered_per_disputed_pct"]["all_time"]
    rate = _kn(result, "Win rate per disputed dollar")
    assert rate.value == f"{canon:.0f}%"
    assert "$196,695 recovered of $469,194 disputed" in rate.context
    assert "retailer and distributor" in rate.context
    assert "win rate per disputed dollar is 42%" in result.verdict


def test_q10_win_rate_sql_is_the_canon_formula():
    from engine.questions import q10_deduction_recovery as q10

    sql = q10._SQL_WIN_RATE
    assert "public_intermediate.int_all_deductions" in sql
    assert "public_intermediate.int_all_disputes" in sql
    # Dollars disputed; the whole deduction on a database without the column.
    assert "COALESCE(CAST(to_jsonb(disp) ->> 'disputed_amount' AS numeric), d.deduction_amount)" in sql
    # Every dispute counts, over a trade claim too, as in the canon.
    assert "inside_trade_allowance" not in sql


def test_billbacks_inside_the_trade_allowance_are_not_added_to_it():
    """Platform ruling 20261223-2316. Its tests/test_consumer_claims_filter.py runs this filter on Postgres."""
    from engine.questions import q01_biggest_customer as q01
    from engine.questions import q10_deduction_recovery as q10

    for sql in (q01._SQL, q10._SQL, q10._SQL_BY_RETAILER):
        assert "deduction_id NOT IN (" in sql
        assert "(to_jsonb(a) ->> 'inside_trade_allowance') = 'true'" in sql


# ── q13: round once ─────────────────────────────────────────────────────────

def test_q13_late_asn_rate_rounds_once():
    """1,344 / 15,530 = 8.654%: prints 8.7%, not 8.6% (the old ROUND-to-4dp first)."""
    from datetime import date

    from engine.questions.q13_otif_exposure import OtifExposureQuestion

    def fake_query(sql, params=None):
        if "walmart_late_asn" in sql:
            return [{"window_year": 2025, "total_shipments": 15_530, "late_asn_count": 1_344,
                     "late_delivery_count": 0, "asn_late_rate": 0.0865, "on_time_rate": 0.95,
                     "walmart_late_asn": 327}]
        if "po_month" in sql:
            return [{"po_month": date(2025, 1, 1), "cases_ordered": 100.0, "cases_delivered": 98.0,
                     "cases_on_time": 96.0, "cases_ordered_dated": 100.0, "undated_lines": 0,
                     "undated_first_ship": None, "undated_last_ship": None}]
        return [{"retailer_name": "Retailer A", "total_shipments": 3_370, "late_asn": 327,
                 "asn_late_rate": 0.0970, "on_time_rate": 0.95}]

    with patch("engine.questions.q13_otif_exposure.query", side_effect=fake_query):
        result = OtifExposureQuestion().run()

    assert "(8.7%)" in result.verdict and "8.6%" not in result.verdict
    assert result.verdict_detail.startswith("8.7% ASN late")
    assert "Retailer A at 9.7%" in result.verdict


# ── q15: per-retailer rate dollar-weighted; "deduction rate" name stays here ─

def test_q15_per_retailer_rate_is_dollar_weighted():
    from engine.questions import q15_cash_conversion as q15

    sql = q15._SQL_BY_RETAILER
    assert "SUM(p.total_deductions) / NULLIF(SUM(p.gross_amount), 0)" in sql
    assert "AVG(p.total_deductions" not in sql
    # The headline stays the per-remittance mean (canon payments.retailer_mean_deduction_rate).
    assert "AVG(total_deductions / NULLIF(gross_amount, 0))" in q15._SQL_SUMMARY


# ── q01: its figure is not called a "deduction rate" ────────────────────────

def test_q01_figure_is_labelled_net_deductions_share_of_order_value():
    from engine.questions.q01_biggest_customer import BiggestCustomerQuestion

    rows = [
        {"retailer_name": "A", "revenue_share": 0.21, "net_deductions_share": 0.0191,
         "net_margin": 0.98, "gross_revenue": 1.0, "total_deductions": 0.0, "net_revenue": 1.0},
        {"retailer_name": "B", "revenue_share": 0.20, "net_deductions_share": 0.0180,
         "net_margin": 0.98, "gross_revenue": 1.0, "total_deductions": 0.0, "net_revenue": 1.0},
    ]
    with patch("engine.questions.q01_biggest_customer.query", return_value=rows):
        result = BiggestCustomerQuestion().run()

    labels = [k.label for k in result.key_numbers]
    assert "Biggest account net deductions as a share of order value" in labels
    assert not any("deduction rate" in label.lower() for label in labels)
    assert "deduction rate" not in result.verdict.lower()
    assert all("net_deductions_share_of_order_value" in d for d in result.chart.data)
    assert all("deduction_rate" not in d for d in result.chart.data)
