from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from engine.registry import registry

router = APIRouter()

_ROOT = Path(__file__).resolve().parent.parent.parent
PDF_DIR = _ROOT / "static" / "pdfs"

# Ids whose pre-rendered PDF carries stale copy; see config/pdfs.yaml.
PDFS_WITHHELD = frozenset(
    yaml.safe_load((_ROOT / "config" / "pdfs.yaml").read_text(encoding="utf-8"))["withheld"] or []
)


@router.get("/pdf/{question_id}")
def get_pdf(question_id: str):
    """Serve the pre-rendered one-pager for a question.

    PDFs are static artifacts built by `make pdfs` (scripts/render_pdfs.py) —
    nothing is rendered on request.
    """
    q = registry.get(question_id)
    if not q:
        raise HTTPException(status_code=404, detail=f"Question '{question_id}' not found")
    if q.meta().is_stub:
        raise HTTPException(status_code=503, detail="This question is not yet implemented")
    if question_id in PDFS_WITHHELD:
        raise HTTPException(
            status_code=404,
            detail=f"The one-pager for '{question_id}' is being re-rendered and is not available yet",
        )
    pdf_path = PDF_DIR / f"{question_id}.pdf"
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail=f"No rendered PDF for '{question_id}'")
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=f"ask-cinderhaven-{question_id}.pdf",
    )
