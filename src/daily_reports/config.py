from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str = "postgresql+asyncpg://reports:reports@localhost:5432/reports"

    bot_token: str = ""
    manager_telegram_id: int = 0

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_max_tokens: int = 16000
    model_transcribe: str = "openai/whisper-large-v3-turbo"
    model_filter: str = "openai/gpt-5-nano"
    model_check: str = "anthropic/claude-sonnet-5.5"
    model_compose: str = "anthropic/claude-haiku-5.5"
    reasoning_filter: str = ""
    reasoning_check: str = "high"
    reasoning_compose: str = "medium"

    s3_endpoint_url: str = ""
    s3_region: str = ""
    s3_bucket: str = ""
    s3_prefix: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

    timezone: str = "Europe/Kyiv"
    weekend_days: list[int] = [5, 6]

    mcp_domain: str = "mcp.localhost"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


settings = Settings()
