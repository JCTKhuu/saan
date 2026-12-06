from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SAAN_", env_file=("../.env", ".env"), extra="ignore"
    )

    database_url: str = "postgresql+asyncpg://saan:saan@localhost:5432/saan"
    blob_dir: Path = Path("./data/blobs")
    environment: str = "development"
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None
    cors_origins: list[str] = []
    max_upload_mb: int = 20

    @property
    def psycopg_conninfo(self) -> str:
        """Database URL without the SQLAlchemy driver suffix, for psycopg/procrastinate."""
        return self.database_url.replace("+asyncpg", "", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
