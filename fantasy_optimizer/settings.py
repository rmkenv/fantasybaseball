"""Settings — pydantic-settings with Streamlit secrets fallback."""

from __future__ import annotations

import os
from typing import Optional

from pydantic_settings import BaseSettings
from pydantic import Field


def _try_st_secret(key: str) -> Optional[str]:
    """Attempt to read a key from st.secrets; return None if unavailable."""
    try:
        import streamlit as st  # type: ignore
        val = st.secrets.get(key)
        return str(val) if val is not None else None
    except Exception:
        return None


class Settings(BaseSettings):
    """Application settings with Streamlit secrets > env var priority."""

    APP_ENV: str = Field(default="production")
    LOG_LEVEL: str = Field(default="INFO")

    ESPN_LEAGUE_ID: int = Field(default=0)
    ESPN_YEAR: int = Field(default=2026)
    ESPN_S2: str = Field(default="")
    ESPN_SWID: str = Field(default="")
    ESPN_TEAM_ID: Optional[int] = Field(default=None)

    SCORING_FORMAT: str = Field(default="points")

    OLLAMA_BASE_URL: str = Field(default="https://ollama.com/v1")
    OLLAMA_API_KEY: str = Field(default="")
    OLLAMA_MODEL: str = Field(default="qwen3:32b-cloud")

    WAIVER_TOP_N: int = Field(default=15)
    WAIVER_MAX_OWN_PCT: float = Field(default=40.0)

    DB_PATH: str = Field(default="data/fantasy_optimizer.db")

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    def model_post_init(self, __context: object) -> None:
        """Override field values from Streamlit secrets when available."""
        overrides = {
            "ESPN_LEAGUE_ID": int,
            "ESPN_YEAR": int,
            "ESPN_S2": str,
            "ESPN_SWID": str,
            "ESPN_TEAM_ID": lambda v: int(v) if v else None,
            "SCORING_FORMAT": str,
            "OLLAMA_BASE_URL": str,
            "OLLAMA_API_KEY": str,
            "OLLAMA_MODEL": str,
            "WAIVER_TOP_N": int,
            "WAIVER_MAX_OWN_PCT": float,
            "DB_PATH": str,
        }
        for key, cast in overrides.items():
            secret_val = _try_st_secret(key)
            if secret_val is not None:
                try:
                    object.__setattr__(self, key, cast(secret_val))
                except (ValueError, TypeError):
                    pass

    @property
    def espn_base_url(self) -> str:
        return (
            f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/flb"
            f"/seasons/{self.ESPN_YEAR}/segments/0/leagues/{self.ESPN_LEAGUE_ID}"
        )

    @property
    def has_required_secrets(self) -> bool:
        return bool(self.ESPN_S2 and self.ESPN_SWID and self.OLLAMA_API_KEY)


# Singleton
settings = Settings()
