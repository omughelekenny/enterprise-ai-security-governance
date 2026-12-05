from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Aegis AI Governance"
    app_version: str = "0.1.0"
    database_url: str = "sqlite:///./aegis.db"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = 120.0
    session_hours: int = 8
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    # Splunk forwarding stays off until both the URL and the token are set.
    splunk_hec_url: str = ""
    splunk_hec_token: SecretStr = SecretStr("")
    splunk_index: str = "aegis"
    splunk_verify_tls: bool = True
    splunk_timeout_seconds: float = 3.0

    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="AEGIS_", extra="ignore"
    )


settings = Settings()
