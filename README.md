<div align="center">

# NEXUS AI

**A multi-agent AI developer workforce that investigates bugs, writes patches, checks security, and waits for your approval.**

![Python](https://img.shields.io/badge/Python-3.12-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688) ![LangGraph](https://img.shields.io/badge/LangGraph-orchestration-purple) ![Next.js](https://img.shields.io/badge/Next.js-frontend-black) ![Tests](https://img.shields.io/badge/tests-12%20passing-brightgreen)

</div>

> **Propose-only by design.** Agents never merge or push on their own. Every change needs a human to click Approve.

## Demo

<!-- Add a 2-3 min screen recording (Loom/YouTube) and a screenshot: -->
<!-- [![Demo video](docs/demo-thumbnail.png)](https://youtu.be/YOUR_VIDEO_ID) -->

*Task:* "Investigate the login bug in auth, fix it and run tests"
→ 6 agents run live → diff + security findings + test status → **Approve** → local branch `nexus/<task_id>` (and PR when GitHub is configured).

## Why this project

Most AI coding demos generate code and stop. NEXUS covers the whole controlled lifecycle: plan, investigate, patch, verify, review, and human approval, with an audit trail and safety limits at every step.

## Architecture

```mermaid
flowchart LR
    Dev[Developer] --> UI[Next.js UI]
    UI --> API[FastAPI]
    API --> DB[(SQLite / Postgres)]
    API --> G[LangGraph Orchestrator]
    G --> R[Repository] --> I[Investigator] --> C[Coding] --> T[Test] --> S[Security] --> V[Reviewer]
    T -. fail, bounded retry .-> C
    C --> LLM[(Model adapter: Mock / Ollama / Gemini)]
    T --> SB[Docker sandbox]
    V --> A{Human approval}
    A -->|approve| BR[Local branch + commit]
    BR --> PR[GitHub PR]
    API -. SSE live events .-> UI
```

## Key features

| Area | What it does |
|---|---|
| **Agents** | Repository, Investigator, Coding, Test, Security, Reviewer, each with typed JSON output |
| **Grounding** | Agents may only cite files that exist; invalid output gets one corrective retry |
| **Honest testing** | Test agent is deterministic. No execution evidence means `not_run`, and "approve" is downgraded |
| **Safety** | Allowlisted test commands, Docker sandbox (no network, CPU/RAM/time limits), secret files excluded from context, prompt-injection wrapping |
| **Control** | JWT auth, roles, tenant isolation (cross-tenant requests get 404), audit log, approval gate |
| **Model adapter** | `mock` (offline), `ollama` (local), `gemini` (hosted). Switch with one env var |
| **Live view** | Server-Sent Events stream of agent activity |

## Quick start

```powershell
cd apps/api
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pytest -q                      # 12 tests, uses the mock model
uvicorn app.main:app --reload  # open http://127.0.0.1:8000/docs
```

Try it in Swagger (`/docs`): `register` → `Authorize` → create project (`workspace_name: demo-app`) → create task → `GET /tasks/{id}` → approve.

Frontend (optional): `cd apps/web && npm install && npm run dev` → http://localhost:3000

## Configuration (`apps/api/.env`)

```env
LLM_PROVIDER=mock            # mock | ollama | gemini
GEMINI_API_KEY=              # only for gemini
JWT_SECRET=use-a-long-random-string-32-chars-minimum
WORKSPACES_ROOT=../../workspaces
SANDBOX_MODE=disabled        # disabled | docker
GITHUB_TOKEN=                # optional: enables push + PR on approval
```

Never commit `.env`. Use a fine-grained GitHub token limited to one repo.

## Project structure

```
apps/api/app/
  agents/        # llm adapters, base agent, six agents
  orchestrator.py  # LangGraph graph, bounded retries, finalize logic
  runner.py      # task execution, events, approvals
  sandbox.py     # allowlist + Docker isolation
  workspace.py   # safe repo access + context selection
  routers/       # auth, projects, tasks, approvals
apps/web/        # minimal Next.js dashboard
workspaces/demo-app/  # sample repo with a deliberate login bug
```

## Roadmap

- [x] Auth, orgs, roles, tenant isolation
- [x] 6-agent LangGraph pipeline with validation
- [x] Approval gate, audit log, live SSE events
- [x] Gemini adapter, local branch + commit on approval
- [ ] GitHub push + pull request on approval
- [ ] Better code retrieval (BM25 chunking, then embeddings)
- [ ] Celery/SQS workers, Postgres RLS, Alembic
- [ ] Langfuse / OpenTelemetry tracing, cost tracking
- [ ] Execution replay UI, AWS deployment (Terraform)

## Security notes

- Repository content is treated as untrusted data in every prompt.
- Run the Docker sandbox on an isolated host, never inside a container with the Docker socket mounted.
- SSE accepts `?token=` because browsers' EventSource can't set headers. Use short-lived tokens in production.

## Limitations

Early-stage project. Results depend on the model used, and the mock model only works with the bundled demo repo.

## License

MIT (add a `LICENSE` file)
