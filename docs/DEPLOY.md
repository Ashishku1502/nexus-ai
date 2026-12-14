# Deploying NEXUS AI (Render + Vercel)

## 1. Backend API on Render (`apps/api`)
1. Push this repository to GitHub (already done).
2. In Render, choose **New + → Blueprint** and select this repository (`render.yaml` is at the repo root).
3. Render provisions:
   - `nexus-ai-db` (managed PostgreSQL)
   - `nexus-ai-api` (Docker web service using `apps/api/Dockerfile`, health check `/health`, auto-running `alembic upgrade head` on startup)
4. Set the secret environment variables in Render:
   - `GEMINI_API_KEY`: your Gemini API key
   - `GITHUB_TOKEN` *(optional)*: fine-grained GitHub PAT with `Contents: Read & Write` and `Pull requests: Read & Write`
   - `CORS_ORIGINS`: your Vercel frontend URL (e.g. `https://nexus-ai.vercel.app`)
5. Note your Render API URL (e.g. `https://nexus-ai-api.onrender.com`).

## 2. Frontend Web UI on Vercel (`apps/web`)
1. In Vercel, click **Add New → Project** and import `Ashishku1502/nexus-ai`.
2. Set **Root Directory** to `apps/web`.
3. Add Environment Variable:
   - `NEXT_PUBLIC_API_URL` = `https://nexus-ai-api.onrender.com/api/v1`
4. Click **Deploy**.
5. Copy the deployed `.vercel.app` URL back into Render's `CORS_ORIGINS` env var so browser requests and SSE streams succeed.
