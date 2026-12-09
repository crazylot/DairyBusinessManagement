"""Application configuration, loaded from environment variables / .env."""
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Dairy Billing"
    environment: str = "development"  # development | production | test

    # PostgreSQL in production, e.g. postgresql+psycopg://user:pass@host:5432/db
    # Falls back to a local SQLite file for quick local development.
    database_url: str = "sqlite:///./dairy.db"

    # Security
    secret_key: str = "change-me-in-production-please-use-a-long-random-string"
    access_token_expire_minutes: int = 60 * 24 * 30  # 30 days: owner stays logged in on phone
    jwt_algorithm: str = "HS256"

    # Comma separated list of allowed frontend origins
    cors_origins: str = "http://localhost:3000"

    # First admin user (created on startup only if no user exists)
    admin_username: str = "admin"
    admin_password: str | None = None
    admin_full_name: str = "Owner"

    # Business timezone: "today" for dashboards & invoice dates
    timezone: str = "Asia/Kolkata"

    # Seed default products (Mava, Paneer, ...) on first start
    seed_default_products: bool = True

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        # Supabase/Render give postgres:// or postgresql:// URLs; use psycopg3 driver.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://"):]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://"):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
