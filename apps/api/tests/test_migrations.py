from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

EXPECTED_TABLES = {
    "organizations",
    "users",
    "organization_members",
    "projects",
    "tasks",
    "agent_runs",
    "approvals",
    "audit_logs",
    "task_events",
    "alembic_version",
}


def test_alembic_upgrade_and_downgrade(tmp_path):
    db_path = tmp_path / "migrated.db"
    url = f"sqlite:///{db_path}"
    api_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["skip_logging"] = True

    command.upgrade(cfg, "head")
    eng = create_engine(url)
    assert EXPECTED_TABLES.issubset(set(inspect(eng).get_table_names()))

    command.downgrade(cfg, "base")
    assert set(inspect(eng).get_table_names()) <= {"alembic_version"}

    command.upgrade(cfg, "head")
    assert EXPECTED_TABLES.issubset(set(inspect(eng).get_table_names()))
