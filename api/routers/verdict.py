import logging

from fastapi import APIRouter, HTTPException

from api.models.schemas import VerdictResponse, QuestionMeta
from api.routers.pdf import PDFS_WITHHELD
from engine import provenance
from engine.base import NoDataError
from engine.registry import registry

logger = logging.getLogger(__name__)

_FRIENDLY_UNAVAILABLE = (
    "We couldn't compute this verdict right now. The data source may be unavailable."
)

router = APIRouter()


def _with_pdf_flag(meta: QuestionMeta) -> QuestionMeta:
    # Stubs have no one-pager (/api/pdf answers 503) and withheld PDFs 404, so
    # neither gets a link.
    available = not meta.is_stub and meta.id not in PDFS_WITHHELD
    return meta.model_copy(update={"pdf_available": available})


@router.get("/questions", response_model=list[QuestionMeta])
def list_questions():
    return [_with_pdf_flag(q.meta()) for q in registry.all()]


@router.get("/questions/{question_id}", response_model=QuestionMeta)
def get_question(question_id: str):
    q = registry.get(question_id)
    if not q:
        raise HTTPException(status_code=404, detail=f"Question '{question_id}' not found")
    return _with_pdf_flag(q.meta())


@router.post("/verdict/{question_id}", response_model=VerdictResponse)
def run_verdict(question_id: str):
    q = registry.get(question_id)
    if not q:
        raise HTTPException(status_code=404, detail=f"Question '{question_id}' not found")
    if q.meta().is_stub:
        raise HTTPException(status_code=503, detail="This question is not yet implemented")
    try:
        return provenance.apply(q.run())
    except NoDataError as exc:
        logger.warning("Verdict %s returned no data: %s", question_id, exc)
        raise HTTPException(status_code=503, detail=_FRIENDLY_UNAVAILABLE)
    except Exception:
        logger.exception("Verdict %s failed", question_id)
        raise HTTPException(status_code=503, detail=_FRIENDLY_UNAVAILABLE)
