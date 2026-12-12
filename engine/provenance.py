"""
Marks figures derived from the database that have no canon key (owner ruling
2026-12-12). Reads config/provenance.yaml. Applied to every verdict on its way
out: the API (api/routers/verdict.py) and the PDF render (scripts/render_pdfs.py).

- each listed key number gets db_derived = True (shown with a dagger mark);
- db_derived_legend is the one line shown under the key numbers;
- the method note gets one line naming every such figure on the page.
"""
from pathlib import Path

import yaml

from api.models.schemas import VerdictResponse

LABEL = "Derived from the database, not canon"
MARK = "†"  # dagger

_CFG = yaml.safe_load(
    (Path(__file__).parent.parent / "config" / "provenance.yaml").read_text(encoding="utf-8")
)


def config_for(question_id: str) -> dict:
    return _CFG.get(question_id) or {}


def apply(resp: VerdictResponse) -> VerdictResponse:
    cfg = config_for(resp.question_id)
    if not cfg:
        return resp
    prefixes = cfg.get("key_numbers") or []
    also = cfg.get("also") or ""
    key_numbers = [
        kn.model_copy(update={"db_derived": any(kn.label.startswith(p) for p in prefixes)})
        for kn in resp.key_numbers
    ]
    marked = [kn.label for kn in key_numbers if kn.db_derived]
    if not marked and not also:
        return resp

    # Legend: one line under the key numbers. When nothing there is marked, it
    # names the figures itself. The method note always names them all.
    legend = f"{MARK} {LABEL}." if marked else f"{LABEL}: {also}."
    listed = ([f"the key numbers marked {MARK}"] if marked else []) + ([also] if also else [])
    note = f"{LABEL}: {'; '.join(listed)}."
    return resp.model_copy(update={
        "key_numbers": key_numbers,
        "db_derived_legend": legend,
        "db_derived_note": note,
        "rule_explanation": f"{resp.rule_explanation} {note}",
    })
