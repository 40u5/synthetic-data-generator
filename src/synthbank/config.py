from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "synthbank"
    postgres_password: str = "synthbank_local_dev_only"
    postgres_db: str = "synthbank"

    fpe_key: str = Field(default="0" * 64, min_length=64, max_length=64)
    token_secret: str = Field(default="local_dev_only_token_secret_change_me_now", min_length=32)

    gen_seed: int = 42

    api_host: str = "0.0.0.0"
    api_port: int = 8000

    @property
    def sqlalchemy_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def jdbc_url(self) -> str:
        return f"jdbc:postgresql://{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
