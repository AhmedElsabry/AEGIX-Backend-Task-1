"""Application settings, read from environment variables / the .env file."""
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_SECRET = "CHANGE_ME_generate_with_openssl_rand_hex_32"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str
    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Only used by `python -m app.seed` and the demo script.
    seed_admin_email: str = "admin@aegix.test"
    seed_admin_password: str | None = None
    seed_supervisor_email: str = "supervisor@aegix.test"
    seed_supervisor_password: str | None = None

    @model_validator(mode="after")
    def _check_secret(self) -> "Settings":
        if self.environment != "test":
            if self.secret_key == PLACEHOLDER_SECRET:
                raise ValueError(
                    "SECRET_KEY is still the placeholder. Generate one with: openssl rand -hex 32"
                )
        if len(self.secret_key) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
