"""Model adapter: swap models/providers without touching agents."""
import json
import os
import time
import httpx
from ..config import get_settings


class LLM:
    def complete(self, agent: str, system: str, user: str) -> str:  # pragma: no cover
        raise NotImplementedError


class OllamaLLM(LLM):
    def complete(self, agent: str, system: str, user: str) -> str:
        s = get_settings()
        r = httpx.post(
            f"{s.ollama_base_url}/api/chat",
            json={"model": s.llm_model, "stream": False, "format": "json",
                  "options": {"temperature": 0.1},
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
            timeout=s.llm_timeout_seconds,
        )
        r.raise_for_status()
        return r.json()["message"]["content"]


class GeminiLLM(LLM):
    """Google Gemini REST API adapter using httpx."""

    def complete(self, agent: str, system: str, user: str) -> str:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY environment variable is required for GeminiLLM")
        s = get_settings()
        model = os.environ.get("LLM_MODEL") or "gemini-3.5-flash-lite"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }
        headers = {"x-goog-api-key": api_key}
        last_exc: Exception | None = None
        max_attempts = 6
        for attempt in range(max_attempts):
            try:
                r = httpx.post(url, headers=headers, json=payload, timeout=s.llm_timeout_seconds)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < max_attempts - 1:
                    retry_after = r.headers.get("Retry-After")
                    delay = min(2 ** attempt * (1.5 if r.status_code == 429 else 1.0), 20.0)
                    if retry_after:
                        try:
                            delay = min(max(float(retry_after), 0.5), 30.0)
                        except ValueError:
                            pass
                    time.sleep(delay)
                    continue
                r.raise_for_status()
                return r.json()["candidates"][0]["content"]["parts"][0]["text"]
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_exc = exc
                if attempt < max_attempts - 1:
                    time.sleep(min(2 ** attempt, 20))
                    continue
                raise
        if last_exc:
            raise last_exc
        raise RuntimeError("GeminiLLM request failed after retries")


def _demo_diff() -> str:
    lines = [
        "--- a/auth.py", "+++ b/auth.py", "@@ -1,8 +1,10 @@",
        "+import hmac", "+",
        " USERS = {\"alice\": \"s3cret\"}", " ", " ",
        " def login(username: str, password: str) -> bool:",
        "     stored = USERS.get(username)", "     if stored is None:", "         return False",
        "-    return password.startswith(stored[:3])",
        "+    return hmac.compare_digest(password.encode(), stored.encode())",
    ]
    return "\n".join(lines) + "\n"


class MockLLM(LLM):
    """Deterministic canned answers for the bundled demo-app workspace (tests and offline demos)."""

    def complete(self, agent: str, system: str, user: str) -> str:
        data = {
            "repository": {"architecture_summary": "Single-module Python app; auth.py holds login logic.",
                           "relevant_files": ["auth.py", "test_auth.py"],
                           "risk_areas": ["credential comparison"], "missing_information": []},
            "investigator": {"root_cause": "login() compares only the first 3 characters of the password "
                                           "(startswith on stored[:3]), so any password sharing that prefix is accepted.",
                             "evidence": [{"file": "auth.py", "detail": "return password.startswith(stored[:3])"}],
                             "confidence": 0.9},
            "coding": {"root_cause_addressed": "Prefix-only password check.",
                       "files_changed": ["auth.py"], "diff": _demo_diff(),
                       "tests_required": ["wrong password with same prefix is rejected"],
                       "potential_regressions": []},
            "security": {"summary": "Constant-time comparison introduced; plaintext demo credentials remain.",
                         "findings": [{"severity": "low", "file": "auth.py", "line": 3,
                                       "evidence": "USERS stores plaintext passwords",
                                       "impact": "Demo only; real systems must hash passwords.",
                                       "remediation": "Store salted password hashes."}]},
            "reviewer": {"approval_recommendation": "approve", "blocking_issues": [],
                         "suggestions": ["Hash stored passwords."],
                         "evidence": ["Diff replaces prefix check with compare_digest."], "confidence": 0.8},
        }
        return json.dumps(data[agent])


def get_llm() -> LLM:
    provider = get_settings().llm_provider
    if provider == "ollama":
        return OllamaLLM()
    if provider == "gemini":
        return GeminiLLM()
    return MockLLM()
