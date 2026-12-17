from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./leadpilot.db"

    openrouter_api_key: str | None = None
    openrouter_model: str = "nvidia/nemotron-3.5-lightning:free"
    openrouter_fallback_model: str = "nvidia/nemotron-3.5-super-vl:free"

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"

    leadpilot_offline: bool = False
    low_confidence_threshold: float = 0.60
    max_automated_messages_per_lead: int = 2
    llm_timeout_seconds: float = 15.0
    llm_max_retries: int = 1

    rate_limit_max_requests: int = 60
    rate_limit_window_seconds: int = 60

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
