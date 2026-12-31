"""Application configuration via Pydantic BaseSettings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Zero-Cost AI Executive"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    # Fernet key (optional base64url 32-byte key). Auto-generated at master_key_path if blank.
    app_secret_key: str = ""

    # Optional initial dashboard password (empty = passwordless local dev).
    dashboard_password: str = ""
    session_ttl_hours: int = 24
    cookie_secure: bool = False

    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "https://localhost",
        "http://localhost",
        "capacitor://localhost",
    ]

    db_backend: str = "sqlite"
    data_dir: Path = Path("./data")
    db_path: Path = Path("./data/executive.db")
    upload_dir: Path = Path("./data/uploads")
    master_key_path: Path = Path("./data/.master.key")

    max_pdf_size_mb: int = 25
    max_pdf_pages: int = 100

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_default_model: str = "llama3.2"

    wa_sidecar_enabled: bool = False
    wa_sidecar_url: str = "http://127.0.0.1:3001"
    wa_sidecar_token: str = ""

    gmail_oauth_redirect_uri: str = "http://127.0.0.1:8000/api/channels/gmail/oauth/callback"

    # Multi-user registration toggle (default true for local self-hosted platform).
    zcae_allow_registration: bool = True

    # Official OpenAI "Sign in with ChatGPT" (SIWC) OAuth settings.
    # Modes: "open_source_local" (default, no waitlist) | "registered_client" (approval-gated).
    openai_siwc_mode: str = "open_source_local"
    openai_siwc_issuer: str = "https://auth.openai.com"
    openai_siwc_client_id: str = ""
    openai_siwc_redirect_uri: str = ""
    openai_siwc_api_base_url: str = "https://api.openai.com/v1"
    openai_siwc_default_model: str = "gpt-5"
    openai_siwc_approval_url: str = "https://openai.com/form/sign-in-with-chatgpt-interest/"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [part.strip() for part in raw.split(",") if part.strip()]
        return []

    def ensure_dirs(self) -> None:
        """Create required runtime directories if they do not exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.master_key_path.parent.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    """Create a Settings instance from the current environment."""
    return Settings()
