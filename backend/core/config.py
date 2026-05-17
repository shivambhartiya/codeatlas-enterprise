import tempfile
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    AI_PROVIDER: str = "auto"
    BOB_API_KEY: str = ""
    BOBSHELL_API_KEY: str = ""
    BOB_API_URL: str = ""
    BOB_TEAM_ID: str = ""
    BOB_MODEL_ID: str = "ibm-bob-inference"
    BOB_SHELL_COMMAND: str = "bob"
    BOB_TIMEOUT_SECONDS: int = 600
    BOB_MAX_PARALLEL_REQUESTS: int = 2
    WATSONX_API_KEY: str = ""
    WATSONX_PROJECT_ID: str = ""
    WATSONX_URL: str = "https://us-south.ml.cloud.ibm.com"
    WATSONX_MODEL_ID: str = "ibm/granite-13b-instruct-v2"
    WATSONX_CODE_MODEL_ID: str = "ibm/granite-20b-code-instruct"
    REPO_TEMP_DIR: str = Field(default_factory=lambda: f"{tempfile.gettempdir()}/codeatlas_repos")
    MAX_CONTEXT_TOKENS: int = 4000
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost:5174", "https://codeatlas.vercel.app"]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


settings = Settings()
