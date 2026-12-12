# NEXUS AI — Autonomous AI Developer Workforce

Multi-agent software-engineering platform orchestrated by **LangGraph** with deterministic test evidence checks, prompt-injection hygiene, and a human-in-the-loop approval gate.

![NEXUS AI — Autonomous Software Engineering Workflow](docs/nexus-workflow.jpg)

---

## Best-Practice End-to-End Workflow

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

### How the Pipeline Guarantees Safe Changes
1. **Scoped Context (`apps/api/app/workspace.py`)**: Files are split by AST function/class definitions (`.py`) or 60-line blocks, ranked with pure-Python BM25, and filtered to exclude secrets (`.env`, `*.pem`, `*.key`, `id_rsa`, `*secret*`, `*credentials*`).
2. **Typed Multi-Agent Analysis (`apps/api/app/agents/`)**: `Repository → Investigator → Coding → Test → Security → Reviewer` exchange schema-validated JSON with one corrective retry on invalid output.
3. **Evidence-Checked Execution (`apps/api/app/orchestrator.py`)**: Until tests execute in the Docker sandbox and pass, test status remains `not_run` and `effective_recommendation` is automatically downgraded from `approve` to `request_changes`.
4. **Human Approval & Isolated GitHub PR (`apps/api/app/routers/approvals.py`)**:
   - On `decision == "approve"`, NEXUS copies the project workspace to an isolated directory, checks out `nexus/<task_id>`, applies the diff via `git apply`, and commits locally.
   - When `GITHUB_TOKEN` and `project.github_repository` are configured, it pushes `nexus/<task_id>` over HTTPS (via `http.extraheader`, never logging or embedding the token in URLs) and opens a Pull Request against `project.default_branch`, storing `pr_url` in the approval payload.
   - If either `GITHUB_TOKEN` or `github_repository` is missing, it skips the push and keeps the local commit only.

---

## Quickstart (Local Development)

### 1. Backend API (`apps/api`)

**Windows PowerShell:**
```powershell
cd apps\api
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -q                                  # run full test suite (mock LLM & mocked GitHub)
uvicorn app.main:app --reload              # API & Swagger UI: http://127.0.0.1:8000/docs
```

**Linux / macOS:**
```bash
cd apps/api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q                                  # run full test suite (mock LLM & mocked GitHub)
uvicorn app.main:app --reload              # API & Swagger UI: http://127.0.0.1:8000/docs
```
*(Tests automatically set `WORKSPACES_ROOT`; set `WORKSPACES_ROOT=../../workspaces` only when starting `uvicorn` locally if not configured in `.env`.)*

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

---

## LLM Providers (`apps/api/app/agents/llm.py`)

| Provider | Environment Variables | Notes |
|---|---|---|
| **Mock** (default) | `LLM_PROVIDER=mock` | Deterministic offline responses for `demo-app` and `pytest` |
| **Gemini** | `LLM_PROVIDER=gemini`<br>`GEMINI_API_KEY=...`<br>`LLM_MODEL=gemini-3.5-flash-lite` (optional) | Uses `httpx` against the Gemini REST API (`generateContent`) with exponential backoff retries on `429`/`5xx`/timeouts |
| **Ollama** | `LLM_PROVIDER=ollama`<br>`LLM_MODEL=qwen2.5-coder:7b` | Local open-source models via `OLLAMA_BASE_URL` |

---

## Real Test Execution (Docker Sandbox)
```bash
docker build -f infrastructure/docker/sandbox.Dockerfile -t nexus-sandbox .
export SANDBOX_MODE=docker
```
Runs with `--network none`, dropped capabilities, memory/CPU/PID limits, timeout, and allowlisted commands only. Run the API on a host (not inside a container with the Docker socket mounted) — for AWS, move execution to an isolated Fargate/EC2 tier.

---

## Security & Architecture Notes
- **Tenant Isolation**: Cross-tenant resource access returns `404` (`apps/api/app/deps.py`).
- **Prompt-Injection Hygiene**: Untrusted repository data is wrapped in `<untrusted>` tags before reaching agents.
- **Short-Lived SSE Stream Tokens**: `POST /api/v1/tasks/{task_id}/stream-token` mints a 60-second task-scoped token (`scope: "sse"`). Full login JWTs are rejected in `?token=` query parameters (`401`).
- **Production Hardening**: Change `JWT_SECRET` to a strong 32+ byte secret and replace the local-dev Postgres password (`nexus`) in `docker-compose.yml` before production deployment.
- **Verification**: `pytest -q` runs **21 tests (0 warnings)** covering auth/tenant isolation, BM25 chunked context selection, Gemini retry, local branch/patch creation, mocked GitHub PR creation, and SSE stream tokens.
