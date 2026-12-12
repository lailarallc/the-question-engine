"""
The public verdict endpoint reuses a computed verdict for an hour and lets
only one request per question compute it at a time, so a burst of visitors
(or a script) cannot open one warehouse query per request. No DB required:
the question's run() is replaced with a counting fake.
"""
import threading
import time
from unittest.mock import patch

from api.models.schemas import ChartData, VerdictResponse
from api.routers import verdict
from engine.base import NoDataError
from engine.registry import registry


def _response() -> VerdictResponse:
    return VerdictResponse(
        question_id="q01", question="q", verdict="v", verdict_detail="d",
        key_numbers=[],
        chart=ChartData(type="bar", title="t", data=[], x_key="x", y_key="y"),
        rule_explanation="r", go_deeper_link="https://example.com",
        go_deeper_label="l", scenario="baseline", source_piece="s",
    )


class _CountingRun:
    def __init__(self, fail_first=False, delay=0.0):
        self.calls = 0
        self.fail_first = fail_first
        self.delay = delay
        self._guard = threading.Lock()

    def __call__(self):
        with self._guard:
            self.calls += 1
            call = self.calls
        time.sleep(self.delay)
        if self.fail_first and call == 1:
            raise NoDataError("first call fails")
        return _response()


def test_second_request_within_ttl_reuses_the_verdict(client):
    fake = _CountingRun()
    with patch.object(registry.get("q01"), "run", fake):
        assert client.post("/api/verdict/q01").status_code == 200
        assert client.post("/api/verdict/q01").status_code == 200
    assert fake.calls == 1


def test_failure_is_not_cached(client):
    fake = _CountingRun(fail_first=True)
    with patch.object(registry.get("q01"), "run", fake):
        assert client.post("/api/verdict/q01").status_code == 503
        assert client.post("/api/verdict/q01").status_code == 200
    assert fake.calls == 2


def test_expired_verdict_is_recomputed(client, monkeypatch):
    fake = _CountingRun()
    monkeypatch.setattr(verdict, "VERDICT_TTL_SECONDS", 0)
    with patch.object(registry.get("q01"), "run", fake):
        client.post("/api/verdict/q01")
        client.post("/api/verdict/q01")
    assert fake.calls == 2


def test_simultaneous_requests_compute_once(client):
    fake = _CountingRun(delay=0.2)
    statuses = []

    def hit():
        statuses.append(client.post("/api/verdict/q01").status_code)

    with patch.object(registry.get("q01"), "run", fake):
        threads = [threading.Thread(target=hit) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    assert statuses == [200] * 5
    assert fake.calls == 1
