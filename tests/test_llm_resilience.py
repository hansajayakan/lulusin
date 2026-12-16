import asyncio

import httpx
import pytest

from app.config import settings
from app.services import rag_service as rag_mod
from app.services.llm_guard import CircuitBreaker, LLMUnavailable, RateLimiter


def test_rate_limiter_membatasi_per_kunci():
    rl = RateLimiter(2, 60)
    assert rl.check(1) == 0 and rl.check(1) == 0
    assert rl.check(1) > 0
    assert rl.check(2) == 0  # pengguna lain tidak terdampak


def test_breaker_kuota_langsung_terbuka_dan_pulih():
    b = CircuitBreaker(3, 60, 120)
    b.record_failure(quota=True)
    assert b.is_open()
    b.record_success()
    assert not b.is_open()


def test_breaker_kegagalan_biasa_butuh_beruntun():
    b = CircuitBreaker(3, 60, 120)
    b.record_failure(); b.record_failure()
    assert not b.is_open()
    b.record_failure()
    assert b.is_open()


class FakeClient:
    """Pengganti httpx.AsyncClient: mengembalikan daftar respons berurutan."""
    calls = 0
    responses: list = []

    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False

    async def post(self, url, json=None, headers=None):
        r = FakeClient.responses[min(FakeClient.calls, len(FakeClient.responses) - 1)]
        FakeClient.calls += 1
        return r


def _resp(status, body=None, headers=None):
    return httpx.Response(status, json=body or {}, headers=headers or {}, request=httpx.Request("POST", "http://x"))


OK = {"candidates": [{"content": {"parts": [{"text": "Jawaban LLM"}]}}]}


@pytest.fixture()
def gemini(monkeypatch):
    monkeypatch.setattr(rag_mod.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_RETRY_BASE_S", 0.0)
    FakeClient.calls = 0
    svc = rag_mod.rag_service
    svc.llm_breaker.record_success()
    yield svc
    svc.llm_breaker.record_success()


def test_retry_503_lalu_berhasil(gemini):
    FakeClient.responses = [_resp(503), _resp(200, OK)]
    assert asyncio.run(gemini._call_gemini("s", "u")) == "Jawaban LLM"
    assert FakeClient.calls == 2


def test_429_tanpa_retry_after_langsung_menyerah(gemini):
    FakeClient.responses = [_resp(429)]
    with pytest.raises(LLMUnavailable) as ei:
        asyncio.run(gemini._call_gemini("s", "u"))
    assert ei.value.args[1] == 429 and FakeClient.calls == 1


def test_answer_kuota_habis_beri_label_lalu_lewati_llm(gemini, monkeypatch):
    FakeClient.responses = [_resp(429)]
    chunk = {"source_doc": "Pedoman Uji", "section": "Syarat", "page": 3, "content": "Syarat minimal 128 SKS.",
             "category": "skripsi"}

    async def fake_retrieve(query, topic_scope="all", top_k=4):
        return [(chunk, 0.9)], "tfidf"

    monkeypatch.setattr(gemini, "retrieve_async", fake_retrieve)
    q = "syarat SKS skripsi dan sidang"
    r1 = asyncio.run(gemini.answer(q))
    assert r1["provider"] == "local-rag"
    assert r1["answer"].startswith("> ℹ️ **Mode ringkas")
    calls = FakeClient.calls
    r2 = asyncio.run(gemini.answer(q))  # breaker terbuka: tidak memanggil API lagi
    assert FakeClient.calls == calls and r2["answer"].startswith("> ℹ️")


def test_chat_dibatasi_per_pengguna(new_client, monkeypatch):
    from conftest import register_user, login_as
    from app.routers import chat_router
    monkeypatch.setattr(chat_router.chat_limiter, "limit", 2)
    c = new_client()
    register_user(c, "rl.uji@student.kwikkiangie.ac.id", "20240009")
    login_as(c, "rl.uji@student.kwikkiangie.ac.id", "Rahasia123")
    outs = [c.post("/api/chat/send", data={"message": f"pertanyaan nomor {i} tentang skripsi"}).text for i in range(3)]
    assert "Terlalu banyak pesan" not in outs[0] and "Terlalu banyak pesan" not in outs[1]
    assert "Terlalu banyak pesan" in outs[2]
