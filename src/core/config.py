from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Aegis AI Governance"
    app_version: str = "0.1.0"
    database_url: str = "sqlite:///./aegis.db"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = 120.0

    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="AEGIS_", extra="ignore"
    )


settings = Settings()
