# NEXUS AI

**You describe a bug. A team of AI agents finds the cause, proposes a fix and waits for your approval before anything goes to GitHub.**

## What it does, step by step

1. You pick a project and describe the bug, for example "Investigate the login bug in auth".
2. **Repository agent** finds the relevant files.
3. **Investigator agent** works out the root cause and points to the evidence.
4. **Coding agent** writes a small fix (a "diff": the lines to remove and add).
5. **Test runner** runs the tests on a copy of the code, if the Docker sandbox is on. This step is not AI.
6. **Security agent** and **Reviewer agent** check the fix.
7. **You** approve or reject. Nothing is ever merged automatically.

## Built with

| Part | Technology |
|---|---|
| Web app | Next.js, React, TypeScript |
| API | Python, FastAPI |
| Agent workflow | LangGraph |
| Database | SQLite (local) or PostgreSQL |
| AI model | Mock (offline), Google Gemini or Ollama |

## Try it in 5 minutes (no AI key needed)

Quickest way, from the project folder: `python start.py`. It installs everything, then starts the API and the web app. The manual steps are below.

You need Python, Node.js and Git. Start the API:

```bash
git clone https://github.com/Ashishku1502/nexus-ai
cd nexus-ai/apps/api
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp ../../.env.example .env       # points the API at the demo projects
uvicorn app.main:app --port 8000
```

In a second terminal, from the `nexus-ai` folder, start the web app:

```bash
cd apps/web
npm install
npm run dev
```

Open http://localhost:3000, create an account, choose `demo-app` and run the task.

**What to expect:** mock mode gives fixed, pre-written answers for the bundled demo/eval workspaces. Tests show as "not run" and the recommendation is "request changes", because the sandbox is off.

## Use a real AI model

Set these in the terminal that runs the API, then restart it:

```bash
export LLM_PROVIDER=gemini
export GEMINI_API_KEY=your-key
```

For Ollama, set `LLM_PROVIDER=ollama` and `LLM_MODEL=qwen2.5-coder:7b`.
In PowerShell, write `$env:LLM_PROVIDER="gemini"` instead of `export`.

## Turn on test running

With Docker installed, run this from the `nexus-ai` folder:

```bash
docker build -f infrastructure/docker/sandbox.Dockerfile -t nexus-sandbox:latest infrastructure/docker
```

Then set `SANDBOX_MODE=docker` in `apps/api/.env` and restart the API.

## Open real GitHub pull requests

1. Set `GITHUB_TOKEN` (in `apps/api/.env` or the API terminal) to a token that can write code and pull requests on your test repository.
2. Click **Repo / PR Settings** in the web app (or call `POST`/`PATCH /api/v1/projects`) to set `github_repository` (`owner/repo`) and `default_branch` (e.g. `main`).
3. The workspace files must match the root of that repository.

## Run everything with Docker

```bash
cp .env.example .env
```

Edit `.env` and replace `JWT_SECRET` with a random string of 32 or more characters (`openssl rand -hex 32` makes one). The API will not start with the placeholder. Then:

```bash
docker compose up --build
```

Test running is not available inside Docker Compose. To deploy online, see [docs/DEPLOY.md](docs/DEPLOY.md).

## Run the automated tests

```bash
cd apps/api
pytest -q
```

## Test results with a real AI model

> Recorded by the author. Mock mode cannot reproduce these, and the code has changed since, so re-run before quoting them.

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

## Current limitations

- Tasks run inside the API process. A larger deployment would need a separate task queue.
- Free AI model plans can hit rate limits.
- The example bugs are small, single-purpose Python projects.

## Security

- Each organization can see only its own data.
- Repository text is marked as untrusted before agents read it, which lowers the risk of prompt injection but does not remove it.
- Tests run without network access and with memory, CPU and process limits.
- Use a strong `JWT_SECRET` and change the default database password before deploying.

## License

[MIT](LICENSE)
