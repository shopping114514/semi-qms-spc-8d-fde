"""Application settings loaded from environment variables or .env."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    use_mock_llm: bool = True
    database_path: str = "data/semi_qms.db"
    edition: str = "Antigravity Edition"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.database_path)
        return p if p.is_absolute() else BASE_DIR / p


settings = Settings()
