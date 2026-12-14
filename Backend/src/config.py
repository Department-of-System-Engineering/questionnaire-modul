from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parent / ".env"

class Settings(BaseSettings):
    """Application settings, read from environment variables and the `.env` file."""
    database_url: str
    base_url: str = "http://localhost:8080"   # participant UI; used if .env has no BASE_URL

    model_config = SettingsConfigDict(env_file=_ENV_FILE)

settings = Settings()