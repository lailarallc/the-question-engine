"""
Owner ruling 2026-12-12: figures derived from the database with no canon key
carry a visible "derived from the database, not canon" label on the page, in
the API payload and in the PDF (engine/provenance.py, config/provenance.yaml).
"""
from pathlib import Path
from unittest.mock import patch

from api.models.schemas import ChartData, KeyNumber, VerdictResponse
from engine import provenance
from engine.registry import registry

ROOT = Path(__file__).resolve().parent.parent
DASHES = ("–", "—")


def _module_source(qid: str) -> str:
    q = registry.get(qid)
    return Path(__import__(type(q).__module__, fromlist=["x"]).__file__).read_text(encoding="utf-8")


def _response(qid="q01", labels=("A", "B")):
    return VerdictResponse(
        question_id=qid, question="Q?", verdict="v", verdict_detail="d",
        key_numbers=[KeyNumber(label=lab, value="1") for lab in labels],
        chart=ChartData(type="bar", title="t", data=[], x_key="x", y_key="y"),
        rule_explanation="Rule.", go_deeper_link="", go_deeper_label="",
        scenario="baseline", source_piece="s",
    )


def test_every_live_question_is_covered():
    live = {q.meta().id for q in registry.all() if not q.meta().is_stub}
    covered = {qid for qid in live if provenance.config_for(qid)}
    assert covered == live


def test_every_marked_label_exists_in_its_question_module():
    """A renamed key number would silently lose its mark; this catches it."""
    for q in registry.all():
        qid = q.meta().id
        source = _module_source(qid)
        for prefix in provenance.config_for(qid).get("key_numbers") or []:
            assert f'"{prefix}' in source or f"'{prefix}" in source, f"{qid}: {prefix}"


def test_label_text_and_no_long_dashes():
    assert provenance.LABEL == "Derived from the database, not canon"
    text = (ROOT / "config" / "provenance.yaml").read_text(encoding="utf-8")
    assert not any(d in text for d in DASHES)


def test_apply_marks_key_numbers_and_writes_legend_and_note():
    resp = _response("q15", labels=("Avg deduction rate", "Avg DSO", "Working capital in transit"))
    out = provenance.apply(resp)

    assert [k.db_derived for k in out.key_numbers] == [False, False, True]
    assert out.db_derived_legend == "† Derived from the database, not canon."
    assert out.db_derived_note == ("Derived from the database, not canon: the key numbers marked †; "
                                   "the chart's DSO by retailer.")
    assert out.rule_explanation == "Rule. " + out.db_derived_note
    for s in (out.db_derived_legend, out.db_derived_note):
        assert not any(d in s for d in DASHES)


def test_apply_without_marked_key_numbers_still_labels_the_page():
    out = provenance.apply(_response("q03", labels=("Kill candidates", "Review", "Velocity floor")))
    assert not any(k.db_derived for k in out.key_numbers)
    assert out.db_derived_legend.startswith("Derived from the database, not canon: ")
    assert "†" not in out.db_derived_legend


def test_api_payload_carries_the_label(client):
    rows = [
        {"retailer_name": "A", "revenue_share": 0.21, "net_deductions_share": 0.0191,
         "net_margin": 0.98, "gross_revenue": 1.0, "total_deductions": 0.0, "net_revenue": 1.0},
        {"retailer_name": "B", "revenue_share": 0.20, "net_deductions_share": 0.0180,
         "net_margin": 0.98, "gross_revenue": 1.0, "total_deductions": 0.0, "net_revenue": 1.0},
    ]
    with patch("engine.questions.q01_biggest_customer.query", return_value=rows):
        body = client.post("/api/verdict/q01").json()

    flags = {k["label"]: k["db_derived"] for k in body["key_numbers"]}
    assert flags["Biggest account revenue share"] is False
    assert flags["Biggest account net deductions as a share of order value"] is True
    assert "Derived from the database, not canon" in body["db_derived_legend"]
    assert "Derived from the database, not canon" in body["rule_explanation"]


def test_pdf_key_numbers_carry_the_dagger():
    from scripts.render_pdfs import key_numbers_tex

    tex = key_numbers_tex([KeyNumber(label="X", value="1", db_derived=True),
                           KeyNumber(label="Y", value="2")])
    first, second = tex.splitlines()
    assert r"\textdagger" in first and r"\textdagger" not in second
    with_legend = key_numbers_tex([KeyNumber(label="X", value="1", db_derived=True)],
                                  "\u2020 Derived from the database, not canon.")
    last = with_legend.splitlines()[-1]
    assert r"\textdagger{} Derived from the database, not canon." in last
    assert r"\multicolumn{2}" in last


def test_page_shows_mark_and_legend():
    main_js = (ROOT / "frontend" / "src" / "main.js").read_text(encoding="utf-8")
    index = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "kn.db_derived" in main_js and "db_derived_legend" in main_js
    assert 'id="kn-legend"' in index
