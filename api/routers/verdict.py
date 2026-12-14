import logging
import threading
import time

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

# The verdict endpoints are public and unauthenticated, and every verdict runs
# live SQL against the warehouse (q12 takes ~40s). The marts change only when
# the platform regenerates, so a computed verdict is reused for an hour, and a
# per-question lock makes simultaneous requests wait for one computation
# instead of each opening its own query. A waiter gives up after
# LOCK_WAIT_SECONDS with the friendly 503, so a hung query cannot hold every
# request thread. A failure is remembered for FAILURE_TTL_SECONDS so requests
# queued behind it fail fast instead of re-running the failing query in turn.
VERDICT_TTL_SECONDS = 3600
FAILURE_TTL_SECONDS = 30
LOCK_WAIT_SECONDS = 90
_verdict_cache: dict[str, tuple[float, VerdictResponse]] = {}
_failed_at: dict[str, float] = {}
_verdict_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(question_id: str) -> threading.Lock:
    with _locks_guard:
        return _verdict_locks.setdefault(question_id, threading.Lock())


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
    lock = _lock_for(question_id)
    if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
        logger.warning("Verdict %s: gave up waiting for the in-flight computation", question_id)
        raise HTTPException(status_code=503, detail=_FRIENDLY_UNAVAILABLE)
    try:
        now = time.monotonic()
        cached = _verdict_cache.get(question_id)
        if cached and now - cached[0] < VERDICT_TTL_SECONDS:
            return cached[1]
        failed = _failed_at.get(question_id)
        if failed is not None and now - failed < FAILURE_TTL_SECONDS:
            raise HTTPException(status_code=503, detail=_FRIENDLY_UNAVAILABLE)
        try:
            result = provenance.apply(q.run())
        except NoDataError as exc:
            _failed_at[question_id] = time.monotonic()
            logger.warning("Verdict %s returned no data: %s", question_id, exc)
            raise HTTPException(status_code=503, detail=_FRIENDLY_UNAVAILABLE)
        except Exception:
            _failed_at[question_id] = time.monotonic()
            logger.exception("Verdict %s failed", question_id)
            raise HTTPException(status_code=503, detail=_FRIENDLY_UNAVAILABLE)
        _failed_at.pop(question_id, None)
        _verdict_cache[question_id] = (time.monotonic(), result)
        return result
    finally:
        lock.release()
