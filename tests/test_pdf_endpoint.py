"""
Tests for GET /api/pdf/{question_id} — pre-rendered one-pager delivery.

No DB required: the endpoint serves static files and reads only question
metadata from the registry.
"""
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_pdf_known_question_returns_pdf():
    resp = client.get("/api/pdf/q01")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content[:5] == b"%PDF-"
    assert "ask-cinderhaven-q01.pdf" in resp.headers.get("content-disposition", "")


def test_pdf_all_non_stub_questions_available():
    from api.routers.pdf import PDFS_WITHHELD
    from engine.registry import registry

    for q in registry.all():
        meta = q.meta()
        if meta.is_stub or meta.id in PDFS_WITHHELD:
            continue
        resp = client.get(f"/api/pdf/{meta.id}")
        assert resp.status_code == 200, f"{meta.id} PDF missing"


def test_withheld_pdfs_are_not_served_or_linked():
    """
    Stale one-pagers listed in config/pdfs.yaml are not downloadable: the API
    returns 404 (no PDF bytes) and /api/questions tells the UI to hide the link.
    The files themselves stay on disk until they are re-rendered.
    """
    from api.routers.pdf import PDF_DIR, PDFS_WITHHELD

    listed = {q["id"]: q for q in client.get("/api/questions").json()}
    for qid in PDFS_WITHHELD:
        resp = client.get(f"/api/pdf/{qid}")
        assert resp.status_code == 404, qid
        assert not resp.content.startswith(b"%PDF-"), qid
        assert "being re-rendered" in resp.json()["detail"]
        assert listed[qid]["pdf_available"] is False, qid
        assert client.get(f"/api/questions/{qid}").json()["pdf_available"] is False
        assert (PDF_DIR / f"{qid}.pdf").exists(), f"{qid}.pdf was deleted"
    for qid, q in listed.items():
        if qid not in PDFS_WITHHELD and not q["is_stub"]:
            assert q["pdf_available"] is True, qid


def test_stub_pdfs_are_not_linked():
    """
    Stub questions have no one-pager (/api/pdf answers 503), so /api/questions
    marks them pdf_available=false and the UI shows no PDF link. Driven by
    is_stub, so a question gains its link once it is implemented.
    """
    listed = client.get("/api/questions").json()
    stubs = [q["id"] for q in listed if q["is_stub"]]
    assert stubs, "expected at least one stub question"
    for qid in stubs:
        assert client.get(f"/api/pdf/{qid}").status_code == 503, qid
        assert next(q for q in listed if q["id"] == qid)["pdf_available"] is False, qid
        assert client.get(f"/api/questions/{qid}").json()["pdf_available"] is False, qid


def test_every_advertised_pdf_is_served():
    """No link to a non-200: every question flagged pdf_available serves a PDF."""
    for q in client.get("/api/questions").json():
        if q["pdf_available"]:
            resp = client.get(f"/api/pdf/{q['id']}")
            assert resp.status_code == 200, q["id"]
            assert resp.content[:5] == b"%PDF-", q["id"]


def test_withheld_list_is_read_from_config():
    """Re-enabling a PDF is a one-line change to config/pdfs.yaml."""
    from pathlib import Path

    import yaml

    from api.routers.pdf import PDFS_WITHHELD

    cfg = Path(__file__).resolve().parent.parent / "config" / "pdfs.yaml"
    assert PDFS_WITHHELD == frozenset(yaml.safe_load(cfg.read_text(encoding="utf-8"))["withheld"])


def test_pdf_unknown_question_404():
    resp = client.get("/api/pdf/q99")
    assert resp.status_code == 404


def test_pdf_stub_question_503():
    resp = client.get("/api/pdf/q05")
    assert resp.status_code == 503
