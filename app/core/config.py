from pydantic import BaseModel
from dotenv import load_dotenv
import os

# Load .env before reading any env vars.
# load_dotenv() is a no-op if the file doesn't exist, so this is safe in all environments.
load_dotenv()

class Settings(BaseModel):
    app_env: str = os.getenv("APP_ENV", "development")
    database_url: str = os.getenv("DATABASE_URL", "")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

settings = Settings()
