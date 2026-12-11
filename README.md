# NEXUS AI — Autonomous AI Developer Workforce (Phases 1–3 + approval gate)

Multi-agent software-engineering platform: Repository → Investigator → Coding → Test → Security → Reviewer,
orchestrated by LangGraph, with human approval. **Propose-only**: nothing is merged or pushed automatically.

## Run locally (no GPU, no Docker needed for agents)
```bash
cd apps/api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export WORKSPACES_ROOT=../../workspaces   # contains demo-app with a deliberate login bug
pytest -q                                  # end-to-end tests with the mock model
uvicorn app.main:app --reload              # http://localhost:8000/docs
```
```bash
cd apps/web && npm install && npm run dev   # http://localhost:3000  (register, then "Run agents")
```
Full stack: `cp .env.example .env && docker compose up --build`.

## Use a real open-source model
`ollama pull qwen2.5-coder:7b`, then `LLM_PROVIDER=ollama LLM_MODEL=qwen2.5-coder:7b`.
Verify license, context length and tool-calling quality for whichever model you choose. Swap providers by editing
`app/agents/llm.py` only.

## Real test execution (Docker sandbox)
`docker build -f infrastructure/docker/sandbox.Dockerfile -t nexus-sandbox .` then `SANDBOX_MODE=docker`.
Runs with `--network none`, dropped capabilities, memory/CPU/PID limits, timeout, allowlisted commands only.
Run the API on a host (not inside a container with the Docker socket mounted) — for AWS, move this to a separate
isolated Fargate/EC2 execution tier. Until tests really execute, results show `not_run` and the recommendation
is downgraded from "approve" — agents cannot claim a pass without evidence.

## What is built vs. next
| Done | Next (per blueprint) |
|---|---|
| Auth (JWT), orgs, RBAC roles, tenant isolation (404 on cross-tenant) | OAuth, Postgres Row-Level Security, Alembic migrations |
| 6 agents, typed JSON output, evidence validation, one corrective retry | pgvector code chunks + embeddings (Phase 4) |
| LangGraph orchestrator, bounded test→fix loop, controlled failures | GitHub App: clone, branch, PR on approval (Phase 4) |
| Prompt-injection hygiene (`<untrusted>` wrapping), secret-file exclusion | Celery/SQS workers (replace FastAPI BackgroundTasks) |
| Docker sandbox, command allowlist, static security rules | Langfuse/OpenTelemetry, token/cost tracking, eval datasets |
| Approval center, audit log, SSE live events, minimal Next.js UI | Execution replay UI, Terraform/ECS, S3 artifacts |

## Security notes
- SSE accepts `?token=` because EventSource can't set headers; issue short-lived stream tokens before production.
- Change `JWT_SECRET`. `create_all` is for dev only.
