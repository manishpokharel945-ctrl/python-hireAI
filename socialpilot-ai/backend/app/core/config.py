"""SocialPilot AI — Core Configuration via Pydantic Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "SocialPilot AI"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = True
    secret_key: str = Field(..., min_length=32)
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.app_env in ("development", "test")

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    # --- Database ---
    database_url: str = "postgresql+asyncpg://socialpilot:socialpilot_dev@localhost:5432/socialpilot"
    database_url_sync: str = "postgresql://socialpilot:socialpilot_dev@localhost:5432/socialpilot"

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # --- JWT / Auth ---
    jwt_secret_key: str = Field(..., min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    # --- Password Policy ---
    password_min_length: int = 8

    # --- Google OAuth (Sign-In) ---
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:5173/auth/google/callback"

    @property
    def google_oauth_enabled(self) -> bool:
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    # --- Token Encryption & Key Rotation ---
    token_encryption_key: str = ""
    token_encryption_key_id: str = "key-001"
    token_encryption_previous_keys: str = ""

    # --- Meta (Facebook & Instagram) ---
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_webhook_verify_token: str = ""
    meta_graph_api_version: str = "v23.0"
    meta_redirect_uri: str = "http://localhost:5173/social-accounts/callback/meta"

    # --- Mock Adapter (strictly dev/test only) ---
    enable_mock_social_adapter: bool = True

    # --- Messaging & Realtime ---
    outbound_message_rate_per_minute: int = 30
    sse_ticket_ttl_seconds: int = 60

    # --- AI / LLM & Embeddings (Milestone 4) ---
    llm_provider: Literal["openai", "gemini", "mock"] = "mock"
    llm_fallback_provider: str = ""
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: str = ""
    llm_fast_model: str = "gpt-4o-mini"
    llm_strong_model: str = "gpt-4o"
    llm_pricing_json: str = (
        '{"gpt-4o-mini":{"input_per_1m":0.15,"output_per_1m":0.60},'
        '"gpt-4o":{"input_per_1m":2.50,"output_per_1m":10.0}}'
    )
    llm_timeout_seconds: int = 25
    llm_circuit_breaker_threshold: int = 5
    llm_circuit_breaker_reset_seconds: int = 60

    embedding_provider: Literal["openai", "gemini", "mock"] = "mock"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimension: int = 1536

    kb_max_upload_mb: int = 10
    kb_chunk_target_tokens: int = 450
    kb_chunk_overlap_tokens: int = 60
    ai_context_window_messages: int = 10

    # --- Email ---
    email_backend: Literal["console", "file", "smtp"] = "console"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@socialpilotai.com"
    smtp_from_name: str = "SocialPilot AI"
    email_file_path: str = "/tmp/emails"

    # --- Storage ---
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "./uploads"
    s3_bucket_name: str = ""
    s3_region: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_endpoint_url: str = ""

    # --- Rate Limiting ---
    rate_limit_per_minute: int = 100
    rate_limit_auth_per_minute: int = 5
    rate_limit_authenticated_per_minute: int = 300

    # --- Logging ---
    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"

    # --- Defaults ---
    default_timezone: str = "Asia/Kathmandu"
    default_currency: str = "NPR"
    default_language: str = "en"

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        """Fail startup if MockAdapter or mock LLM/embedding providers are enabled in production."""
        if self.app_env == "production":
            if self.enable_mock_social_adapter:
                raise ValueError(
                    "ENABLE_MOCK_SOCIAL_ADAPTER must be false when APP_ENV=production"
                )
            if self.llm_provider == "mock" or self.embedding_provider == "mock":
                raise ValueError(
                    "LLM_PROVIDER and EMBEDDING_PROVIDER must not be 'mock' when APP_ENV=production"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
