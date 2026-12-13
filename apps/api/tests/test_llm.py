import httpx
import pytest

from app.agents.llm import GeminiLLM, MockLLM, OllamaLLM, get_llm
from app.config import get_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_get_llm_providers(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    get_settings.cache_clear()
    assert isinstance(get_llm(), MockLLM)

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    get_settings.cache_clear()
    assert isinstance(get_llm(), OllamaLLM)

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    get_settings.cache_clear()
    assert isinstance(get_llm(), GeminiLLM)


def test_gemini_llm_complete_mocked_http(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("LLM_MODEL", "gemini-2.5-flash")
    get_settings.cache_clear()

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        captured["timeout"] = timeout
        req = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=req,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": '{"ok": true}'}]}}
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    llm = get_llm()
    assert isinstance(llm, GeminiLLM)
    out = llm.complete("investigator", "Return JSON.", "Analyze auth.py")

    assert out == '{"ok": true}'
    assert captured["url"] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    assert captured["headers"] == {"x-goog-api-key": "test-gemini-key"}
    assert captured["json"]["systemInstruction"] == {"parts": [{"text": "Return JSON."}]}
    assert captured["json"]["contents"] == [{"role": "user", "parts": [{"text": "Analyze auth.py"}]}]
    assert captured["json"]["generationConfig"]["responseMimeType"] == "application/json"


def test_gemini_llm_requires_api_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    get_settings.cache_clear()

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiLLM().complete("investigator", "sys", "user")


def test_gemini_llm_retries_on_503(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    get_settings.cache_clear()

    attempts = {"count": 0}
    monkeypatch.setattr("app.agents.llm.time.sleep", lambda *_: None)

    def flaky_post(url, headers=None, json=None, timeout=None):
        attempts["count"] += 1
        req = httpx.Request("POST", url)
        if attempts["count"] == 1:
            return httpx.Response(503, request=req, json={"error": "Service Unavailable"})
        return httpx.Response(
            200,
            request=req,
            json={"candidates": [{"content": {"parts": [{"text": '{"retried": true}'}]}}]},
        )

    monkeypatch.setattr(httpx, "post", flaky_post)
    out = GeminiLLM().complete("reviewer", "Return JSON.", "Review diff")
    assert out == '{"retried": true}'
    assert attempts["count"] == 2


def test_gemini_llm_respects_retry_after_on_429(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    get_settings.cache_clear()

    sleeps = []
    attempts = {"count": 0}
    monkeypatch.setattr("app.agents.llm.time.sleep", lambda s: sleeps.append(s))

    def rate_limited_post(url, headers=None, json=None, timeout=None):
        attempts["count"] += 1
        req = httpx.Request("POST", url)
        if attempts["count"] == 1:
            return httpx.Response(
                429,
                request=req,
                headers={"Retry-After": "3"},
                json={"error": "Too Many Requests"},
            )
        return httpx.Response(
            200,
            request=req,
            json={"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]},
        )

    monkeypatch.setattr(httpx, "post", rate_limited_post)
    out = GeminiLLM().complete("security", "Return JSON.", "Audit diff")
    assert out == '{"ok": true}'
    assert attempts["count"] == 2
    assert sleeps == [3.0]
