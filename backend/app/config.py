import os
from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    firebase_project_id: str = ""
    firebase_service_account_path: str = ""
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"
    cors_origins: str = "http://localhost:5173,http://localhost:5174"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
