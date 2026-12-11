"""
Unit tests for the rules engine.

No DB required — Q01 rule logic uses mock data.
DB integration tests go in tests/test_integration.py (requires live connection).
"""
import pytest
from unittest.mock import patch
from engine.registry import registry
from api.models.schemas import QuestionMeta


def test_registry_has_fifteen_questions():
    assert len(registry.all()) == 15


def test_all_questions_have_valid_meta():
    for q in registry.all():
        meta = q.meta()
        assert isinstance(meta, QuestionMeta)
        assert meta.id.startswith("q")
        assert len(meta.question) > 5
        assert meta.scenario in ("baseline", "distressed")


def test_stub_questions_raise_not_implemented():
    stubs = [q for q in registry.all() if q.meta().is_stub]
    assert len(stubs) > 0
    for q in stubs:
        with pytest.raises(NotImplementedError):
            q.run()


def test_question_ids_are_unique():
    ids = [q.meta().id for q in registry.all()]
    assert len(ids) == len(set(ids))


def test_q04_is_distressed_scenario():
    from engine.questions.q04_trade_spend import TradeSpendQuestion
    assert TradeSpendQuestion().meta().scenario == "distressed"


def test_q01_rule_fire():
    """Concentrated + high deduction burden → renegotiate verdict."""
    from engine.questions.q01_biggest_customer import BiggestCustomerQuestion

    mock_rows = [
        {"retailer_name": "Big Box Co", "revenue_share": 0.55, "deduction_rate": 0.22,
         "net_margin": 0.78, "gross_revenue": 1_100_000, "total_deductions": 242_000, "net_revenue": 858_000},
        {"retailer_name": "Mid Grocer", "revenue_share": 0.28, "deduction_rate": 0.07,
         "net_margin": 0.93, "gross_revenue": 560_000, "total_deductions": 39_200, "net_revenue": 520_800},
        {"retailer_name": "Small Chain", "revenue_share": 0.17, "deduction_rate": 0.05,
         "net_margin": 0.95, "gross_revenue": 340_000, "total_deductions": 17_000, "net_revenue": 323_000},
    ]
    q = BiggestCustomerQuestion()
    with patch("engine.questions.q01_biggest_customer.query", return_value=mock_rows):
        result = q.run()

    assert "concentrated" in result.verdict_detail
    assert "high deduction" in result.verdict_detail
    assert "Renegotiate" in result.verdict or "renegotiate" in result.verdict


def test_q01_rule_healthy():
    """Low concentration + low deduction rate → healthy verdict."""
    from engine.questions.q01_biggest_customer import BiggestCustomerQuestion

    mock_rows = [
        {"retailer_name": "Account A", "revenue_share": 0.30, "deduction_rate": 0.06,
         "net_margin": 0.94, "gross_revenue": 600_000, "total_deductions": 36_000, "net_revenue": 564_000},
        {"retailer_name": "Account B", "revenue_share": 0.35, "deduction_rate": 0.08,
         "net_margin": 0.92, "gross_revenue": 700_000, "total_deductions": 56_000, "net_revenue": 644_000},
        {"retailer_name": "Account C", "revenue_share": 0.35, "deduction_rate": 0.10,
         "net_margin": 0.90, "gross_revenue": 700_000, "total_deductions": 70_000, "net_revenue": 630_000},
    ]
    q = BiggestCustomerQuestion()
    with patch("engine.questions.q01_biggest_customer.query", return_value=mock_rows):
        result = q.run()

    assert result.verdict_detail == "healthy"


def test_q01_concentrated_but_acceptable():
    """Concentrated but low deduction rate → 'build second account' verdict."""
    from engine.questions.q01_biggest_customer import BiggestCustomerQuestion

    mock_rows = [
        {"retailer_name": "Dominant", "revenue_share": 0.55, "deduction_rate": 0.06,
         "net_margin": 0.94, "gross_revenue": 1_100_000, "total_deductions": 66_000, "net_revenue": 1_034_000},
        {"retailer_name": "Small", "revenue_share": 0.45, "deduction_rate": 0.08,
         "net_margin": 0.92, "gross_revenue": 900_000, "total_deductions": 72_000, "net_revenue": 828_000},
    ]
    q = BiggestCustomerQuestion()
    with patch("engine.questions.q01_biggest_customer.query", return_value=mock_rows):
        result = q.run()

    assert result.verdict_detail == "concentrated but acceptable deductions"


def test_q08_annualization_and_weighted_incident_cost():
    """
    Projected annual exposure = error rate × (weekly shipment rate × 52) × avg
    per-incident cost, where the per-incident average is weighted by incident
    counts — not the historical shipment total or a plain mean of per-type averages.
    """
    from engine.questions.q08_weight_cost import WeightCostQuestion

    def fake_query(sql, params=None):
        if "dim_products" in sql:
            return [{"total_skus": 100, "weight_errors": 10,
                     "unit_weight_errors": 5, "avg_case_cost": 48.0}]
        if "fct_retailer_deductions" in sql:
            # Weighted avg = (9000 + 100) / (9 + 1) = $910; unweighted mean would be $550.
            return [
                {"deduction_type": "weight_compliance", "total_amount": 9000.0,
                 "net_amount": 8500.0, "count": 9, "avg_per_incident": 1000.0},
                {"deduction_type": "label_compliance", "total_amount": 100.0,
                 "net_amount": 90.0, "count": 1, "avg_per_incident": 100.0},
            ]
        # 520 shipments over a 26-week window = 20/week → 1,040/year.
        return [{"total_shipments": 520, "data_weeks": 26}]

    q = WeightCostQuestion()
    with patch("engine.questions.q08_weight_cost.query", side_effect=fake_query):
        result = q.run()

    # error_rate 0.10 × 1,040 annual shipments × $910 = $94,640
    projected = next(k for k in result.key_numbers if k.label == "Projected annual exposure")
    assert projected.value == "$94,640"
    assert "$910 per incident" in result.verdict
    # The old bug used all-history shipments (520) and an unweighted mean ($550):
    # 0.10 × 520 × 550 = $28,600 — make sure that's not what we get.
    assert projected.value != "$28,600"


def test_q01_empty_rows_raises_no_data_error():
    """Empty query results raise NoDataError instead of IndexError."""
    from engine.base import NoDataError
    from engine.questions.q01_biggest_customer import BiggestCustomerQuestion

    q = BiggestCustomerQuestion()
    with patch("engine.questions.q01_biggest_customer.query", return_value=[]):
        with pytest.raises(NoDataError):
            q.run()


def test_verdict_endpoint_returns_friendly_503_on_failure(client):
    """API turns engine failures into a plain-language 503, not a raw 500."""
    with patch("engine.questions.q01_biggest_customer.query", return_value=[]):
        resp = client.post("/api/verdict/q01")

    assert resp.status_code == 503
    assert "couldn't compute this verdict" in resp.json()["detail"]


def _q10_fake_query(outcomes):
    """Summary + by-retailer rows for q10, with dispute outcome counts as given."""
    def fake_query(sql, params=None):
        if "total_gross" in sql:
            return [{"total_gross": 1_000_000.0, "total_net": 900_000.0, "total_recovered": 50_000.0,
                     "open_amount": 0.0, "disputed_amount": 300_000.0, "expired_amount": 520_000.0,
                     "open_count": 0, "disputed_count": 100, "expired_count": 300,
                     "avg_recovery_rate": 0.4, **outcomes}]
        return [{"retailer_name": "National mass retailer", "gross_deductions": 1_000_000.0,
                 "expired_amount": 520_000.0, "recovered": 50_000.0}]
    return fake_query


def test_q10_win_rate_counts_platform_outcome_values():
    """
    The platform's outcome values are won / lost / partial / pending. q10 used to
    count 'overturned' as a win and every non-null outcome as closed, so the live
    page showed a 0% win rate. Win rate = won / (won + lost + partial).
    """
    from engine.questions.q10_deduction_recovery import DeductionRecoveryQuestion

    outcomes = {"wins": 30, "losses": 40, "partials": 30, "pending": 20, "unrecognized": 0}
    with patch("engine.questions.q10_deduction_recovery.query", side_effect=_q10_fake_query(outcomes)):
        result = DeductionRecoveryQuestion().run()

    rate = next(k for k in result.key_numbers if k.label == "Dispute win rate")
    assert rate.value == "30%"
    assert "30 won of 100 resolved" in rate.context
    assert "20 pending" in rate.context
    assert "win rate is 30%" in result.verdict


def test_q10_sql_matches_platform_outcome_values():
    """Guards the SQL itself: the mocked test above can't see a wrong literal."""
    from engine.questions import q10_deduction_recovery as q10

    for value in ("'won'", "'lost'", "'partial'", "'pending'"):
        assert value in q10._SQL
    assert "'overturned'" not in q10._SQL and "'sustained'" not in q10._SQL


def test_q10_unrecognized_outcome_fails_loudly():
    from engine.questions.q10_deduction_recovery import DeductionRecoveryQuestion

    outcomes = {"wins": 30, "losses": 40, "partials": 30, "pending": 20, "unrecognized": 5}
    with patch("engine.questions.q10_deduction_recovery.query", side_effect=_q10_fake_query(outcomes)):
        with pytest.raises(RuntimeError):
            DeductionRecoveryQuestion().run()


def test_q09_total_contribution_is_labelled_with_share_and_window():
    """The total shows its share of revenue and says it is cumulative, not one year."""
    from engine.questions.q09_channel_profitability import ChannelProfitabilityQuestion

    rows = [
        {"channel": "Retailer", "gross_revenue": 600.0, "contribution_margin": 300.0, "revenue_share": 0.6},
        {"channel": "Distributor", "gross_revenue": 350.0, "contribution_margin": 170.0, "revenue_share": 0.35},
        {"channel": "DTC", "gross_revenue": 50.0, "contribution_margin": 20.0, "revenue_share": 0.05},
    ]
    with patch("engine.questions.q09_channel_profitability.query", return_value=rows):
        result = ChannelProfitabilityQuestion().run()

    total = next(k for k in result.key_numbers if k.label == "Total contribution margin")
    assert total.value == "$490"
    assert "49% of $1,000 gross revenue" in total.context
    assert "cumulative" in total.context
    assert "+ dispute recoveries" in result.rule_explanation
    assert "Channel Profitability Analysis" in result.rule_explanation


def test_no_unsourced_buyer_or_timing_claims_in_verdict_copy():
    """
    Removed 2026-12-06 (no source supports them): claims about what buyers do,
    retailer sync timing, and "industry expectation". Scans every question module.
    """
    from pathlib import Path

    banned = ("buyer running scan review", "buyer notices first", "delays item setup",
              "next sync window", "Industry expectation")
    root = Path(__file__).resolve().parent.parent / "engine" / "questions"
    for path in root.glob("q*.py"):
        text = path.read_text(encoding="utf-8")
        for phrase in banned:
            assert phrase not in text, f"{path.name}: {phrase}"


def test_q14_title_makes_no_buyer_claim():
    from engine.questions.q14_velocity_decay import VelocityDecayQuestion

    assert VelocityDecayQuestion().meta().question == "Which SKUs are slowing down?"


def test_q13_states_its_late_asn_definition_on_screen():
    """
    Owner ruling 2026-12-06: keep the $8,175 calculation; say on screen that the
    tool counts an ASN as late when sent after the ship date, and that a
    retailer's own rule may differ. No retailer is named.
    """
    from datetime import date

    from engine.questions.q13_otif_exposure import OtifExposureQuestion

    def fake_query(sql, params=None):
        if "walmart_late_asn" in sql:
            return [{"window_year": 2025, "total_shipments": 1000, "late_asn_count": 100,
                     "late_delivery_count": 50, "asn_late_rate": 0.10, "on_time_rate": 0.95,
                     "walmart_late_asn": 40}]
        if "po_month" in sql:
            return [{"po_month": date(2025, 1, 1), "cases_ordered": 100.0, "cases_delivered": 96.0,
                     "cases_on_time": 92.0, "cases_ordered_dated": 100.0, "undated_lines": 0,
                     "undated_first_ship": None, "undated_last_ship": None}]
        return [{"retailer_name": "Retailer A", "total_shipments": 1000, "late_asn": 100,
                 "asn_late_rate": 0.10, "on_time_rate": 0.95}]

    with patch("engine.questions.q13_otif_exposure.query", side_effect=fake_query):
        result = OtifExposureQuestion().run()

    fees = next(k for k in result.key_numbers if k.label.startswith("National mass retailer ASN fees"))
    assert fees.value == "$1,000"  # 40 late ASNs x $25, calculation unchanged
    assert "counts an ASN as late when it is sent after the ship date" in result.rule_explanation
    assert "A retailer's own rule may differ." in result.rule_explanation
    late = next(k for k in result.key_numbers if k.label.startswith("Late ASN shipments"))
    assert "sent after the ship date" in late.context
    for text in (result.rule_explanation, late.context):
        assert "—" not in text and "–" not in text


def _q12_rows(error_units, actual_units, mape_pcts=None):
    """Mock rows shaped like _SQL_ALL_SKUS output, worst MAPE first."""
    mape_pcts = mape_pcts or [60.0] * len(error_units)
    return [
        {"sku": f"SKU{i}", "product_name": f"Product {i}", "mape_pct": m,
         "sku_error_units": e, "sku_actual_units": a, "avg_forecast_units": 10.0}
        for i, (m, e, a) in enumerate(zip(mape_pcts, error_units, actual_units))
    ]


def _run_q12(rows):
    from engine.questions.q12_forecast_accuracy import ForecastAccuracyQuestion
    with patch("engine.questions.q12_forecast_accuracy.query", return_value=rows):
        return ForecastAccuracyQuestion().run()


def _q12_bias(result):
    return next(k for k in result.key_numbers if k.label == "Forecast bias (total units)")


def test_q12_sql_sums_bias_units_over_the_mape_rows():
    """Bias sums sit in the same CTE as MAPE: same join, same filters, grouped by SKU."""
    from engine.questions.q12_forecast_accuracy import _SQL_ALL_SKUS
    sql = " ".join(_SQL_ALL_SKUS.split())
    assert "SUM(f.avg_weekly_units - sd.units_sold) AS sku_error_units" in sql
    assert "SUM(sd.units_sold) AS sku_actual_units" in sql
    assert ("AVG(ABS(sd.units_sold - f.avg_weekly_units) / NULLIF(sd.units_sold::numeric, 0)) AS sku_mape"
            in sql)
    assert "f.is_active = true AND f.avg_weekly_units > 0" in sql
    assert "WHERE sd.units_sold > 0 GROUP BY sd.sku" in sql
    assert "sku_bias" not in sql


def test_q12_bias_is_on_total_units_not_mean_of_percents():
    """
    Worked example (one forecast per SKU-store, actuals per store-week):
      SKU A: forecast 10 vs actuals 5 and 20 -> errors +5 and -10; sum -5 on 25 actual.
      SKU B: forecast 9 vs actual 10        -> error -1;            sum -1 on 10 actual.
    Total-units bias = (-5 + -1) / (25 + 10) = -6 / 35 = -17.1% (under-forecast).
    The old mean-of-percents version gave mean(+25.0, -10.0) = +7.5%, the opposite sign:
      SKU A per-row (10-5)/5 = +100%, (10-20)/20 = -50% -> +25.0%; SKU B -10.0%.
    MAPE is unchanged: mean of per-SKU MAPEs = mean(75.0, 10.0) = 42.5%.
    """
    result = _run_q12(_q12_rows([-5.0, -1.0], [25.0, 10.0], [75.0, 10.0]))
    kn = {k.label: k.value for k in result.key_numbers}
    assert kn["Forecast MAPE"] == "42.5%"
    assert kn["Forecast bias (total units)"] == "-17.1%"
    assert ("Forecast bias on total units is -17.1%: the forecast runs below actual sales."
            in result.verdict)
    assert "measured on total units" in result.rule_explanation
    assert "SUM(forecast - actual) / SUM(actual)" in result.rule_explanation
    assert "total units" in _q12_bias(result).context.lower()


def test_q12_bias_sign_convention():
    """Positive = forecast above actual (over-forecast); negative = below; zero = neither."""
    over = _run_q12(_q12_rows([10.0, 20.0], [100.0, 100.0]))
    assert _q12_bias(over).value == "+15.0%"
    assert "runs above actual sales" in over.verdict

    under = _run_q12(_q12_rows([-10.0, -20.0], [100.0, 100.0]))
    assert _q12_bias(under).value == "-15.0%"
    assert "runs below actual sales" in under.verdict

    flat = _run_q12(_q12_rows([10.0, -10.0], [100.0, 100.0]))
    assert _q12_bias(flat).value == "+0.0%"
    assert "neither above nor below" in flat.verdict

    tiny_under = _run_q12(_q12_rows([-0.01], [1000.0]))  # rounds to zero, never "-0.0%"
    assert _q12_bias(tiny_under).value == "+0.0%"


@pytest.mark.parametrize("mapes", [
    [80.0, 70.0],   # broken, systemic (median high)
    [80.0, 5.0, 5.0, 5.0, 200.0],  # broken, long tail (median low)
    [25.0, 22.0],   # needs improvement
    [10.0, 5.0],    # decision-grade
])
def test_q12_verdict_has_no_long_dashes(mapes):
    result = _run_q12(_q12_rows([5.0] * len(mapes), [100.0] * len(mapes), mapes))
    bias = _q12_bias(result)
    for text in (result.verdict, result.verdict_detail, bias.label, bias.context):
        assert "—" not in text and "–" not in text
    assert "Forecast bias on total units is +5.0%" in result.verdict


def test_q02_peak_financing_need_key_number_is_a_positive_amount():
    """A financing need is an amount to raise: the key number matches the verdict text."""
    from engine.questions.q02_retailer_launch_cost import RetailerLaunchCostQuestion

    def fake_query(sql, *a, **k):
        if "fct_promotions" in sql:
            return [{"retailer": "Big Box Co", "total_promo_cost": 10_000, "promo_count": 2}]
        return [{"retailer_name": "Big Box Co", "total_revenue": 120_000, "relationship_months": 12,
                 "first_order": None, "last_order": None}]

    with patch("engine.questions.q02_retailer_launch_cost.query", side_effect=fake_query):
        result = RetailerLaunchCostQuestion().run()

    kn = {k.label: k.value for k in result.key_numbers}
    assert kn["Modeled peak financing need"] == "$91,979"
    assert "$91,979 of working capital" in result.verdict
