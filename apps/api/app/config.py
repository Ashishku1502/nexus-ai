from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./nexus.db"
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60

    llm_provider: str = "mock"  # mock | gemini | ollama
    gemini_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5-coder:7b"
    llm_timeout_seconds: int = 120

    workspaces_root: str = "./workspaces"
    sandbox_mode: str = "disabled"  # disabled | docker
    sandbox_image: str = "nexus-sandbox:latest"
    sandbox_timeout_seconds: int = 300
    sandbox_memory: str = "1g"
    sandbox_cpus: str = "1.0"
    max_agent_iterations: int = 2
    github_token: str = ""
    cors_origins: str = "http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
