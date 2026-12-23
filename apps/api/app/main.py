from contextlib import asynccontextmanager
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from .config import get_settings
from .db import engine
from .routers import approvals, auth, projects, tasks


def _run_migrations() -> None:
    api_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    cfg.attributes["skip_logging"] = True
    tables = set(inspect(engine).get_table_names())
    if tables and "alembic_version" not in tables:
        command.stamp(cfg, "head")
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if not s.database_url.startswith("sqlite") and (
            s.jwt_secret.startswith(("change-me", "replace-with")) or len(s.jwt_secret) < 32):
        raise RuntimeError("Set JWT_SECRET to a random string of 32+ characters")
    _run_migrations()
    yield


app = FastAPI(title="NEXUS AI", version="0.1.0", lifespan=lifespan)
_origins = [o.strip().rstrip("/") for o in get_settings().cors_origins.split(",") if o.strip()]
# Local development (SQLite): the web app may be opened as localhost or 127.0.0.1, on any port.
_local = (r"http://(localhost|127\.0\.0\.1)(:\d+)?"
          if get_settings().database_url.startswith("sqlite") else None)
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_origin_regex=_local,
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth.router, projects.router, tasks.router, approvals.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"status": "ready"}
