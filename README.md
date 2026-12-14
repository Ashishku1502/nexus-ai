# NEXUS AI

**Multi-agent AI developer workforce that investigates bugs, writes minimal patches, runs verification checks, and waits for human approval before opening a GitHub PR.**

> **Demo Video:** *Add your 2–3 min unlisted YouTube walkthrough here (task submission → live SSE events → colored diff → approve → GitHub PR).*

---

## Real Evaluation Benchmark (`evals/run_evals.py`)

Measured honestly on **8 real Python bug workspaces** using `LLM_PROVIDER=gemini` (`gemini-3.5-flash-lite`) with `evals/run_evals.py` (applies each generated diff to an isolated temp copy and executes `pytest -q`):

**Result: 8/8 patches applied · 8/8 passed tests** *(initial full run: 7/8 patches, 6/8 passed before adding `429` `Retry-After` backoff and `git apply --recount`)*

| Task | Workspace | Patch Applied | Tests Passed | Time (s) | Note |
|---|---|---|---|---:|---|
| `auth-prefix` | `demo-app` | PASS | PASS | 18.6 | ok (re-run after `git apply --recount` + 90s timeout) |
| `pagination-off-by-one` | `eval-off-by-one` | PASS | PASS | 25.8 | ok |
| `average-zero-div` | `eval-zero-div` | PASS | PASS | 29.7 | ok |
| `mutable-default-arg` | `eval-mutable-default` | PASS | PASS | 28.7 | ok |
| `email-normalization` | `eval-case-email` | PASS | PASS | 11.4 | ok |
| `discount-clamp` | `eval-discount-clamp` | PASS | PASS | 11.1 | ok |
| `leap-year-century` | `eval-leap-year` | PASS | PASS | 16.5 | ok |
| `rate-limit-boundary` | `eval-rate-limit` | PASS | PASS | 20.4 | ok (re-run after `429` `Retry-After` backoff fix) |

Reproduce locally:
```powershell
$env:LLM_PROVIDER="gemini"; $env:GEMINI_API_KEY="your-key"; $env:WORKSPACES_ROOT="workspaces"
python evals/run_evals.py --provider gemini
```

---

## Architecture & Workflow

![NEXUS AI — Autonomous Software Engineering Workflow](docs/nexus-workflow.jpg)

```mermaid
flowchart LR
    A["BM25 Context Selection<br/>(AST + 60-line chunks)"] --> B["Repository Agent"]
    B --> C["Investigator Agent"]
    C --> D["Coding Agent"]
    D --> E["Test Runner<br/>(Docker Sandbox)"]
    E -- "Failed &lt; max_iterations" --> D
    E --> F["Security Agent"]
    F --> G["Reviewer Agent"]
    G --> H{"Human Approval Gate"}
    H -- "approve" --> I["Copy Workspace<br/>git apply on nexus/&lt;task_id&gt;"]
    I --> J["Local Commit<br/>+ GitHub Push &amp; PR"]
    H -- "reject" --> K["Rejected (No Changes Applied)"]
```

---

## Design Decisions

- **Why propose-only (never auto-merge)?** Autonomous LLM patches can introduce subtle regressions or security issues. Keeping a mandatory human approval gate ensures every change is reviewed as a standard Pull Request on branch `nexus/<task_id>`.
- **Why isolated workspace copies + Docker sandbox?** Patch application runs on a temporary copy (`tempfile.mkdtemp`) so the source workspace stays untouched (even with Docker `:ro` mounts). Test execution in `SANDBOX_MODE=docker` disables networking (`--network none`), drops capabilities, enforces CPU/memory/PID limits, and only allows allowlisted commands.
- **Why require real test evidence before `approve`?** When tests cannot run (`status: not_run`), the orchestrator deterministically downgrades `effective_recommendation` from `approve` to `request_changes` so agents can never hallucinate a passing build.
- **Why AST/line chunking + pure-Python BM25?** Keeps context selection lightweight (zero embedding-model/GPU dependencies), respects secret-file exclusions (`.env`, `*.pem`, `*.key`, `*secret*`, `*credentials*`), and ranks targeted function names above noisy files.
- **Why short-lived SSE stream tokens?** `EventSource` cannot send `Authorization` headers, so `POST /api/v1/tasks/{task_id}/stream-token` mints a 60-second, task-scoped token (`scope: "sse"`). Full login JWTs are rejected in `?token=` query params (`401`).

---

## Limitations

- **External LLM rate limits & latency:** As shown in the eval table above, bursty multi-agent calls can hit Gemini API `429` rate limits or transient `503`s even with exponential backoff retries.
- **In-process background tasks:** FastAPI `BackgroundTasks` executes task runs in the API process; production deployments should move workers to Celery/SQS.
- **Database migrations:** Schema migrations are managed by **Alembic** (`apps/api/alembic/`, auto-applied on startup via `alembic upgrade head`); Postgres Row-Level Security is not yet enabled (tenant isolation is enforced in the API dependency layer).
- **Docker sandbox hardware footprint:** Running `SANDBOX_MODE=docker` locally is heavier on low-RAM laptops (4 GB); prefer running sandboxed test suites on GitHub Actions or a cloud VM.
- **Single-file eval benchmarks:** The 8 eval workspaces are small, self-contained Python bugs designed for fast, reproducible measurement rather than large multi-repo refactors.

---

## Quickstart

### 1. Backend API (`apps/api`)

**Windows PowerShell:**
```powershell
cd apps\api
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -q                                  # 22 tests, 0 warnings (mock LLM & mocked GitHub)
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Linux / macOS:**
```bash
cd apps/api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend UI (`apps/web`)
Built with **Next.js 16 + React 19** (`0` npm audit vulnerabilities): live agent pipeline status badges with durations, colored unified diff viewer, approval gate controls, and clickable GitHub PR links.
```bash
cd apps/web
npm install
npm run dev                                # http://localhost:3000
```

### 3. Full Stack with Docker
```bash
cp .env.example .env
docker compose up --build
```
*(The default `nexus` Postgres password in `docker-compose.yml` is for local dev only.)*

### 4. Deploy to Cloud (Render + Vercel)
- **API (`apps/api`)**: One-click Blueprint via [render.yaml](render.yaml) (Docker + managed Postgres + auto `alembic upgrade head`).
- **Web (`apps/web`)**: Import repo in Vercel with Root Directory `apps/web` and `NEXT_PUBLIC_API_URL` pointing to your Render API.
- Full step-by-step instructions: [docs/DEPLOY.md](docs/DEPLOY.md).

---

## LLM Providers (`apps/api/app/agents/llm.py`)

| Provider | Environment Variables | Notes |
|---|---|---|
| **Mock** (default) | `LLM_PROVIDER=mock` | Deterministic offline responses for `demo-app` and `pytest` |
| **Gemini** | `LLM_PROVIDER=gemini`<br>`GEMINI_API_KEY=...`<br>`LLM_MODEL=gemini-3.5-flash-lite` (optional) | Uses `httpx` against Gemini REST API with exponential backoff retries on `429`/`5xx`/timeouts |
| **Ollama** | `LLM_PROVIDER=ollama`<br>`LLM_MODEL=qwen2.5-coder:7b` | Local open-source models via `OLLAMA_BASE_URL` |

---

## Security Notes
- **Tenant Isolation:** Cross-tenant resource access returns `404`.
- **Prompt-Injection Hygiene:** Untrusted repository content is wrapped in `<untrusted>` tags before reaching agents.
- **No Leaked Tokens:** `GITHUB_TOKEN` is passed via `http.extraheader` (never embedded in git URLs or logged).
- **Production Checklist:** Set a strong 32+ byte `JWT_SECRET` and replace the local-dev Postgres password (`nexus`) before deploying.

## License
[MIT](LICENSE)
