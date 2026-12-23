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
        s = get_settings()
        api_key = os.environ.get("GEMINI_API_KEY") or s.gemini_api_key
        if not api_key:
            raise ValueError("GEMINI_API_KEY environment variable is required for GeminiLLM")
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


def _unified_diff(filename: str, header: str, body: list[str]) -> str:
    return "\n".join([f"--- a/{filename}", f"+++ b/{filename}", header, *body]) + "\n"


_MOCK_WORKSPACES = [
    {
        "file": "pagination.py",
        "test_file": "test_pagination.py",
        "summary": "Single-module Python app; pagination.py holds paginate().",
        "risk": "page index calculation",
        "root_cause": "paginate() computes start = page * page_size instead of (page - 1) * page_size, skipping page 1.",
        "detail": "start = page * page_size",
        "addressed": "Off-by-one page offset in paginate().",
        "diff": _unified_diff(
            "pagination.py",
            "@@ -1,6 +1,6 @@",
            [
                " def paginate(items: list, page: int, page_size: int) -> list:",
                "     if page < 1 or page_size < 1:",
                '         raise ValueError("page and page_size must be positive")',
                "-    start = page * page_size  # BUG: should be (page - 1) * page_size",
                "+    start = (page - 1) * page_size",
                "     end = start + page_size",
                "     return items[start:end]",
            ],
        ),
        "tests": ["page=1 returns first slice"],
        "review": "Diff fixes 1-based page offset.",
    },
    {
        "file": "stats.py",
        "test_file": "test_stats.py",
        "summary": "Single-module Python app; stats.py holds average().",
        "risk": "division by zero",
        "root_cause": "average() divides sum(numbers) by len(numbers) without checking for an empty list.",
        "detail": "return sum(numbers) / len(numbers)",
        "addressed": "ZeroDivisionError on empty list in average().",
        "diff": _unified_diff(
            "stats.py",
            "@@ -1,2 +1,4 @@",
            [
                " def average(numbers: list[float]) -> float:",
                "-    return sum(numbers) / len(numbers)  # BUG: crashes with ZeroDivisionError on empty list",
                "+    if not numbers:",
                "+        return 0.0",
                "+    return sum(numbers) / len(numbers)",
            ],
        ),
        "tests": ["average([]) returns 0.0"],
        "review": "Diff guards empty list before dividing.",
    },
    {
        "file": "tags.py",
        "test_file": "test_tags.py",
        "summary": "Single-module Python app; tags.py holds add_tag().",
        "risk": "mutable default argument",
        "root_cause": "add_tag() uses tags: list[str] = [] as a mutable default argument, sharing state across calls.",
        "detail": "def add_tag(tag: str, tags: list[str] = []) -> list[str]:",
        "addressed": "Mutable default argument in add_tag().",
        "diff": _unified_diff(
            "tags.py",
            "@@ -1,3 +1,5 @@",
            [
                "-def add_tag(tag: str, tags: list[str] = []) -> list[str]:  # BUG: mutable default argument",
                "+def add_tag(tag: str, tags: list[str] | None = None) -> list[str]:",
                "+    if tags is None:",
                "+        tags = []",
                "     tags.append(tag)",
                "     return tags",
            ],
        ),
        "tests": ["separate add_tag() calls do not share state"],
        "review": "Diff replaces mutable default list with None.",
    },
    {
        "file": "users.py",
        "test_file": "test_users.py",
        "summary": "Single-module Python app; users.py holds find_user().",
        "risk": "email normalization",
        "root_cause": "find_user() looks up email directly without stripping whitespace or lowercasing.",
        "detail": "return USERS.get(email)",
        "addressed": "Case-sensitive and unstripped email lookup in find_user().",
        "diff": _unified_diff(
            "users.py",
            "@@ -1,5 +1,5 @@",
            [
                ' USERS = {"alice@example.com": {"role": "admin"}, "bob@example.com": {"role": "dev"}}',
                " ",
                " ",
                " def find_user(email: str) -> dict | None:",
                "-    return USERS.get(email)  # BUG: case-sensitive and ignores surrounding whitespace",
                "+    return USERS.get(email.strip().lower())",
            ],
        ),
        "tests": ["uppercase and padded emails resolve to user"],
        "review": "Diff normalizes email with strip().lower().",
    },
    {
        "file": "pricing.py",
        "test_file": "test_pricing.py",
        "summary": "Single-module Python app; pricing.py holds apply_discount().",
        "risk": "negative total",
        "root_cause": "apply_discount() returns subtotal - discount without clamping at 0.0.",
        "detail": "return subtotal - discount",
        "addressed": "Negative total when discount exceeds subtotal.",
        "diff": _unified_diff(
            "pricing.py",
            "@@ -1,2 +1,2 @@",
            [
                " def apply_discount(subtotal: float, discount: float) -> float:",
                "-    return subtotal - discount",
                "+    return max(0.0, subtotal - discount)",
            ],
        ),
        "tests": ["discount larger than subtotal returns 0.0"],
        "review": "Diff clamps discounted total to 0.0.",
    },
    {
        "file": "calendar_utils.py",
        "test_file": "test_calendar_utils.py",
        "summary": "Single-module Python app; calendar_utils.py holds is_leap_year().",
        "risk": "century leap year rule",
        "root_cause": "is_leap_year() only checks year % 4 == 0 and ignores the 100/400 century rule.",
        "detail": "return year % 4 == 0",
        "addressed": "Gregorian century rule in is_leap_year().",
        "diff": _unified_diff(
            "calendar_utils.py",
            "@@ -1,2 +1,2 @@",
            [
                " def is_leap_year(year: int) -> bool:",
                "-    return year % 4 == 0",
                "+    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)",
            ],
        ),
        "tests": ["1900 is False and 2000 is True"],
        "review": "Diff implements full Gregorian leap-year logic.",
    },
    {
        "file": "limiter.py",
        "test_file": "test_limiter.py",
        "summary": "Single-module Python app; limiter.py holds is_allowed().",
        "risk": "off-by-one rate limit boundary",
        "root_cause": "is_allowed() uses <= instead of <, allowing one extra request at max_requests.",
        "detail": "return current_count <= max_requests",
        "addressed": "Off-by-one boundary in is_allowed().",
        "diff": _unified_diff(
            "limiter.py",
            "@@ -1,2 +1,2 @@",
            [
                " def is_allowed(current_count: int, max_requests: int) -> bool:",
                "-    return current_count <= max_requests",
                "+    return current_count < max_requests",
            ],
        ),
        "tests": ["request is rejected when current_count == max_requests"],
        "review": "Diff rejects requests once current_count reaches max_requests.",
    },
]


class MockLLM(LLM):
    """Deterministic canned answers for the bundled demo-app and UI eval workspaces."""

    def complete(self, agent: str, system: str, user: str) -> str:
        if "auth.py" not in user:
            for spec in _MOCK_WORKSPACES:
                if spec["file"] in user:
                    data = {
                        "repository": {"architecture_summary": spec["summary"],
                                       "relevant_files": [spec["file"], spec["test_file"]],
                                       "risk_areas": [spec["risk"]], "missing_information": []},
                        "investigator": {"root_cause": spec["root_cause"],
                                         "evidence": [{"file": spec["file"], "detail": spec["detail"]}],
                                         "confidence": 0.95},
                        "coding": {"root_cause_addressed": spec["addressed"],
                                   "files_changed": [spec["file"]], "diff": spec["diff"],
                                   "tests_required": spec["tests"],
                                   "potential_regressions": []},
                        "security": {"summary": "No security issues introduced.", "findings": []},
                        "reviewer": {"approval_recommendation": "approve", "blocking_issues": [],
                                     "suggestions": [], "evidence": [spec["review"]], "confidence": 0.9},
                    }
                    return json.dumps(data[agent])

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
