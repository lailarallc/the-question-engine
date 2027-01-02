"""
Unit tests for the rules engine.

No DB required — Q01 rule logic uses mock data.
DB integration tests go in tests/test_integration.py (requires live connection).
"""
from pathlib import Path

import pytest
from unittest.mock import patch
from engine.registry import registry
from api.models.schemas import QuestionMeta


def test_engine_answers_thirteen_questions_and_links_out_two():
    stubs = {q.meta().id for q in registry.all() if q.meta().is_stub}
    assert stubs == {"q05", "q06"}
    assert len(registry.all()) - len(stubs) == 13


def test_page_headline_and_descriptions_say_thirteen():
    html = (Path(__file__).parent.parent / "frontend" / "index.html").read_text(encoding="utf-8")
    assert '<span id="question-count">Thirteen</span>' in html
    assert html.count("the thirteen questions") == 2  # meta description and og:description
    assert "fifteen" not in html.lower()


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


def test_q04_is_baseline_scenario():
    from engine.questions.q04_trade_spend import TradeSpendQuestion
    assert TradeSpendQuestion().meta().scenario == "baseline"


def test_q01_rule_fire():
    """Concentrated + high deduction burden → renegotiate verdict."""
    from engine.questions.q01_biggest_customer import BiggestCustomerQuestion

    mock_rows = [
        {"retailer_name": "Big Box Co", "revenue_share": 0.55, "net_deductions_share": 0.22,
         "net_margin": 0.78, "gross_revenue": 1_100_000, "total_deductions": 242_000, "net_revenue": 858_000},
        {"retailer_name": "Mid Grocer", "revenue_share": 0.28, "net_deductions_share": 0.07,
         "net_margin": 0.93, "gross_revenue": 560_000, "total_deductions": 39_200, "net_revenue": 520_800},
        {"retailer_name": "Small Chain", "revenue_share": 0.17, "net_deductions_share": 0.05,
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
        {"retailer_name": "Account A", "revenue_share": 0.30, "net_deductions_share": 0.06,
         "net_margin": 0.94, "gross_revenue": 600_000, "total_deductions": 36_000, "net_revenue": 564_000},
        {"retailer_name": "Account B", "revenue_share": 0.35, "net_deductions_share": 0.08,
         "net_margin": 0.92, "gross_revenue": 700_000, "total_deductions": 56_000, "net_revenue": 644_000},
        {"retailer_name": "Account C", "revenue_share": 0.35, "net_deductions_share": 0.10,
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
        {"retailer_name": "Dominant", "revenue_share": 0.55, "net_deductions_share": 0.06,
         "net_margin": 0.94, "gross_revenue": 1_100_000, "total_deductions": 66_000, "net_revenue": 1_034_000},
        {"retailer_name": "Small", "revenue_share": 0.45, "net_deductions_share": 0.08,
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


def test_q10_has_no_count_based_win_rate():
    """
    The count-based win rate (won / resolved retailer disputes, 31%) was replaced
    on 2026-12-12 by the canon's win rate per disputed dollar (42%); see
    tests/test_canon_definitions.py. Guard against the old definition returning.
    """
    from engine.questions import q10_deduction_recovery as q10

    for sql in (q10._SQL, q10._SQL_WIN_RATE):
        assert "dispute_outcome = 'won'" not in sql
        assert "'overturned'" not in sql and "'sustained'" not in sql


def test_q09_total_contribution_is_labelled_with_share_and_window():
    """The total shows its share of revenue and says it is cumulative, not one year."""
    from engine.questions.q09_channel_profitability import ChannelProfitabilityQuestion

    rows = [
        {"channel": "Retailer", "gross_revenue": 600.0, "contribution_margin": 300.0, "total_trade_spend": 0.0, "revenue_share": 0.6},
        {"channel": "Distributor", "gross_revenue": 350.0, "contribution_margin": 170.0, "total_trade_spend": 0.0, "revenue_share": 0.35},
        {"channel": "DTC", "gross_revenue": 50.0, "contribution_margin": 20.0, "total_trade_spend": 0.0, "revenue_share": 0.05},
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
            return [{"retailer": "Big Box Co", "total_promo_cost": 10_000, "with_cost": 2, "promo_count": 2}]
        return [{"retailer_name": "Big Box Co", "total_revenue": 120_000, "relationship_months": 12,
                 "first_order": None, "last_order": None}]

    with patch("engine.questions.q02_retailer_launch_cost.query", side_effect=fake_query):
        result = RetailerLaunchCostQuestion().run()

    kn = {k.label: k.value for k in result.key_numbers}
    assert kn["Modeled peak financing need"] == "$91,979"
    assert "$91,979 of working capital" in result.verdict


# ── promotion costs that are not in the data are named, never $0 (owner, 2027-01-01) ──

def test_q02_and_q04_name_a_promotion_cost_that_is_not_in_the_data():
    from engine.questions.q02_retailer_launch_cost import RetailerLaunchCostQuestion
    from engine.questions.q04_trade_spend import TradeSpendQuestion

    def fake_query(sql, *a, **k):
        if "fct_promotions" in sql:
            return [{"retailer": "Big Box Co", "total_promo_cost": None, "mfr_funded": None, "with_cost": 0, "promo_count": 2}]
        if "fct_retailer_deductions" in sql:
            return [{"deduction_type": "promo_billback", "gross_amount": 90, "net_amount": 90, "count": 1, "avg_recovery_rate": 0},
                    {"deduction_type": "short_ship", "gross_amount": 10, "net_amount": 10, "count": 1, "avg_recovery_rate": 0}]
        return [{"retailer_name": "Big Box Co", "total_revenue": 120_000, "relationship_months": 12,
                 "first_order": None, "last_order": None}]

    with patch("engine.questions.q02_retailer_launch_cost.query", side_effect=fake_query):
        q02 = RetailerLaunchCostQuestion().run()
    with patch("engine.questions.q04_trade_spend.query", side_effect=fake_query):
        q04 = TradeSpendQuestion().run()
    for result, labels in ((q02, ("Slowest revenue-coverage", "Total promo investment")), (q04, ("Manufacturer promo spend",))):
        kn = {k.label: k.value for k in result.key_numbers}
        assert [kn[x] for x in labels] == ["Not in this data"] * len(labels)
        assert "not in this data" in result.verdict and "$0" not in result.verdict
    assert q02.chart.data == [] and "$91,979" in q02.verdict


@pytest.mark.parametrize("distributor_trade,label,context", [
    (100.0, "Contribution margin after all trade", "30.0% of $2,000 gross revenue; 45.0% before the $300 trade allowance"),
    (0.0, "Total contribution margin", "30% of $2,000 gross revenue"),
])
def test_q09_names_the_margins_basis_and_shows_the_figure_before_the_allowance(distributor_trade, label, context):
    from engine.questions.q09_channel_profitability import ChannelProfitabilityQuestion

    rows = [{"channel": c, "gross_revenue": 1000.0, "contribution_margin": m, "total_trade_spend": t, "revenue_share": 0.5}
            for c, m, t in (("Retailer", 400.0, 200.0), ("Distributor", 200.0, distributor_trade))]
    with patch("engine.questions.q09_channel_profitability.query", return_value=rows):
        result = ChannelProfitabilityQuestion().run()
    kn = {k.label: k.context for k in result.key_numbers}
    assert kn[label].startswith(context)
    assert ("the allowance retailers and distributors earn" in result.rule_explanation) is bool(distributor_trade)


# ── q11: weeks before a store was authorized are not stockouts (2026-12-12) ──

def _q11_row(sku, store, authorized, weeks_with_sales, avg_units=2.0, price=5.0,
             first=None, last=None):
    from datetime import date
    return {
        "sku": sku, "store_id": store, "product_name": f"Product {sku}",
        "authorized_date": authorized, "weeks_with_sales": weeks_with_sales,
        "avg_weekly_units": avg_units, "wholesale_price": price,
        "first_week": first or date(2024, 1, 6), "last_week": last or date(2024, 3, 30),
    }


def _run_q11(rows):
    from engine.questions.q11_stockout_cost import StockoutCostQuestion

    with patch("engine.questions.q11_stockout_cost.query", return_value=rows):
        return StockoutCostQuestion().run()


def test_q11_authorized_weeks_counts_only_weeks_on_or_after_authorization():
    from datetime import date, datetime
    from engine.questions.q11_stockout_cost import authorized_weeks

    first, last = date(2024, 1, 6), date(2024, 3, 30)   # 13 Saturday week-endings
    assert authorized_weeks(date(2023, 6, 1), first, last) == 13   # before the range: all
    assert authorized_weeks(first, first, last) == 13               # on the first week
    assert authorized_weeks(date(2024, 1, 7), first, last) == 12    # day after: next week on
    assert authorized_weeks(date(2024, 1, 13), first, last) == 12   # on the 2nd week-ending
    assert authorized_weeks(date(2024, 1, 14), first, last) == 11
    assert authorized_weeks(last, first, last) == 1                 # authorized in the last week
    assert authorized_weeks(date(2024, 4, 1), first, last) == 0     # after the range: none
    assert authorized_weeks(datetime(2024, 1, 7, 9, 0), first, last) == 12  # datetimes accepted


def test_q11_pre_authorization_weeks_are_not_stockouts():
    """A store authorized in week 11 of 13 that sold 2 weeks has no stockout weeks."""
    from datetime import date

    rows = [
        _q11_row("A", "S1", date(2023, 1, 1), 10),    # 13 authorized weeks, 3 zero
        _q11_row("A", "S2", date(2024, 3, 16), 2),    # 3 authorized weeks (3/16, 3/23, 3/30), 1 zero
        _q11_row("B", "S3", date(2024, 3, 20), 2),    # 2 authorized weeks, 0 zero: not a stockout
    ]
    result = _run_q11(rows)
    kn = {k.label: k for k in result.key_numbers}
    # Old rule: S2 = 13 - 2 = 11 zero weeks, S3 = 11 → 25 store-weeks.
    assert kn["Zero-velocity store-weeks"].value == "4"
    # 4 weeks × 2 units × $5
    assert kn["Implied stockout cost"].value == "$40"
    assert "at 2 authorized locations" in result.verdict
    assert [d["sku"] for d in result.chart.data] == ["Product A"]


def test_q11_scans_before_authorization_never_make_negative_stockouts():
    from datetime import date

    rows = [
        _q11_row("A", "S1", date(2024, 3, 23), 5),    # 2 authorized weeks, 5 weeks scanned → 0
        _q11_row("B", "S2", date(2023, 1, 1), 12, avg_units=1.0, price=10.0),  # 1 zero week, $10
    ]
    result = _run_q11(rows)
    kn = {k.label: k.value for k in result.key_numbers}
    assert kn["Zero-velocity store-weeks"] == "1"
    assert kn["Implied stockout cost"] == "$10"


def test_q11_never_scanned_authorization_counts_weeks_but_no_dollars():
    from datetime import date

    rows = [_q11_row("A", "S1", date(2023, 1, 1), 0, avg_units=None)]
    result = _run_q11(rows)
    kn = {k.label: k.value for k in result.key_numbers}
    assert kn["Zero-velocity store-weeks"] == "13"
    assert kn["Implied stockout cost"] == "$0"


def test_q11_fires_above_threshold_and_ranks_worst_sku():
    from datetime import date

    rows = [
        _q11_row("A", f"S{i}", date(2023, 1, 1), 3, avg_units=10.0, price=20.0) for i in range(200)
    ] + [_q11_row("B", "T1", date(2023, 1, 1), 12, avg_units=1.0, price=1.0)]
    result = _run_q11(rows)
    # A: 200 stores × 10 weeks × 10 units × $20 = $400,000 (threshold $250,000); B: $1
    assert result.verdict_detail == "$400,001 implied stockout cost"
    assert "Worst offender: Product A at $400,000" in result.verdict
    assert "(2,000 zero-velocity weeks)" in result.verdict
    assert [d["sku"] for d in result.chart.data] == ["Product A", "Product B"]


def test_q11_no_stockouts_raises_no_data_error():
    from datetime import date
    from engine.base import NoDataError

    with pytest.raises(NoDataError):
        _run_q11([_q11_row("A", "S1", date(2023, 1, 1), 13)])
    with pytest.raises(NoDataError):
        _run_q11([])


def test_q11_rule_note_describes_the_authorization_rule():
    """The rule note states what the code does: no per-week scan check it does not run."""
    from datetime import date

    note = _run_q11([_q11_row("A", "S1", date(2023, 1, 1), 10)]).rule_explanation
    assert "authorized_date" in note
    assert "weeks_with_sales" in note
    assert "Weeks before a store was authorized are not counted" in note
    assert "never scanned adds stockout weeks but no dollars" in note
    assert "avg_weekly_units_when_selling" not in note
    assert "for that store-week" not in note
    assert "—" not in note and "–" not in note


def test_q11_empty_scan_range_raises_no_data_error():
    """No scan weeks (MIN/MAX are NULL) is missing data, not a crash."""
    from datetime import date
    from engine.base import NoDataError

    row = _q11_row("A", "S1", date(2023, 1, 1), 0)
    row["first_week"] = row["last_week"] = None
    with pytest.raises(NoDataError):
        _run_q11([row])


def test_q11_accepts_decimals_and_breaks_ties_by_name():
    """psycopg2 returns Decimal for numerics; SKUs with equal cost rank in a fixed order."""
    from datetime import date
    from decimal import Decimal

    rows = [
        _q11_row(sku, store, date(2023, 1, 1), Decimal(12),
                 avg_units=Decimal("1.50"), price=Decimal("4.00"))
        for sku, store in (("B", "S1"), ("A", "S2"))
    ]
    result = _run_q11(rows)
    kn = {k.label: k.value for k in result.key_numbers}
    assert kn["Zero-velocity store-weeks"] == "2"
    assert kn["Implied stockout cost"] == "$12"   # 2 × 1 week × 1.5 units × $4
    assert [d["sku"] for d in result.chart.data] == ["Product A", "Product B"]


def test_go_deeper_links_match_the_manifest():
    """A module's link is what the page and PDF show; config/questions.yaml holds the live address."""
    from pathlib import Path
    import yaml
    from engine.registry import registry

    manifest = yaml.safe_load(
        (Path(__file__).parent.parent / "config" / "questions.yaml").read_text(encoding="utf-8")
    )["questions"]
    listed = {q["id"]: q["go_deeper_link"] for q in manifest}
    assert {q.meta().id: q.meta().go_deeper_link for q in registry.all()} == listed
