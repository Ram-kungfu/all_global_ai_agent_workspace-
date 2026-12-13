"""Central configuration loaded from environment (.env)."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # LLM
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_base_url: str = Field(default="https://api.openai.com/v1", alias="LLM_BASE_URL")
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")
    llm_timeout: int = Field(default=60, alias="LLM_TIMEOUT")

    # Embeddings
    embedding_api_key: str = Field(default="", alias="EMBEDDING_API_KEY")
    embedding_base_url: str = Field(default="https://api.openai.com/v1", alias="EMBEDDING_BASE_URL")
    embedding_model: str = Field(default="text-embedding-3-small", alias="EMBEDDING_MODEL")
    embedding_dim: int = Field(default=1536, alias="EMBEDDING_DIM")
    embedding_timeout: int = Field(default=30, alias="EMBEDDING_TIMEOUT")

    # App
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    database_path: str = Field(default="data/workspace.db", alias="DATABASE_PATH")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Features
    enable_slot_extraction: bool = Field(default=True, alias="ENABLE_SLOT_EXTRACTION")
    enable_rag: bool = Field(default=True, alias="ENABLE_RAG")
    rag_top_k: int = Field(default=3, alias="RAG_TOP_K")
    rag_max_chars: int = Field(default=2000, alias="RAG_MAX_CHARS")
    rag_use_embeddings: bool = Field(default=True, alias="RAG_USE_EMBEDDINGS")

    # Webhook alerts
    webhook_enabled: bool = Field(default=True, alias="WEBHOOK_ENABLED")
    slack_webhook_url: str = Field(default="", alias="SLACK_WEBHOOK_URL")
    smtp_host: str = Field(default="smtp.gmail.com", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str = Field(default="", alias="SMTP_USER")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="", alias="SMTP_FROM_EMAIL")
    smtp_to_email: str = Field(default="", alias="SMTP_TO_EMAIL")

    # WhatsApp
    twilio_account_sid: str = Field(default="", alias="TWILIO_ACCOUNT_SID")
    twilio_auth_token: str = Field(default="", alias="TWILIO_AUTH_TOKEN")
    twilio_whatsapp_from: str = Field(default="", alias="TWILIO_WHATSAPP_FROM")
    twilio_whatsapp_to: str = Field(default="", alias="TWILIO_WHATSAPP_TO")
    whatsapp_verify_signature: bool = Field(default=True, alias="WHATSAPP_VERIFY_SIGNATURE")
    whatsapp_default_agent_id: str = Field(default="", alias="WHATSAPP_DEFAULT_AGENT_ID")

    # Documents
    upload_max_mb: int = Field(default=20, alias="UPLOAD_MAX_MB")
    chunk_size: int = Field(default=800, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=120, alias="CHUNK_OVERLAP")
    chunk_min_size: int = Field(default=80, alias="CHUNK_MIN_SIZE")

    # Voice Calls
    voice_enabled: bool = Field(default=False, alias="VOICE_ENABLED")
    twilio_voice_number: str = Field(default="", alias="TWILIO_VOICE_NUMBER")
    whisper_model: str = Field(default="whisper-1", alias="WHISPER_MODEL")
    whisper_language: str = Field(default="", alias="WHISPER_LANGUAGE")
    elevenlabs_api_key: str = Field(default="", alias="ELEVENLABS_API_KEY")
    elevenlabs_voice_id: str = Field(default="", alias="ELEVENLABS_VOICE_ID")
    elevenlabs_model: str = Field(default="eleven_multilingual_v2", alias="ELEVENLABS_MODEL")
    voice_default_agent_id: str = Field(default="", alias="VOICE_DEFAULT_AGENT_ID")
    voice_language: str = Field(default="hi-IN", alias="VOICE_LANGUAGE")
    voice_max_turns: int = Field(default=15, alias="VOICE_MAX_TURNS")
    voice_silence_ms: int = Field(default=1000, alias="VOICE_SILENCE_MS")
    voice_max_recording_sec: int = Field(default=20, alias="VOICE_MAX_RECORDING_SEC")
    voice_human_transfer_number: str = Field(default="", alias="VOICE_HUMAN_TRANSFER_NUMBER")
    voice_record_calls: bool = Field(default=False, alias="VOICE_RECORD_CALLS")

    def resolved_db_path(self) -> Path:
        p = Path(self.database_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def embeddings_ready(self) -> bool:
        return bool(self.rag_use_embeddings and self.embedding_api_key)

    def slack_ready(self) -> bool:
        return bool(self.webhook_enabled and self.slack_webhook_url)

    def email_ready(self) -> bool:
        return bool(
            self.webhook_enabled and self.smtp_user and self.smtp_password
            and self.smtp_from_email and self.smtp_to_email
        )

    def whatsapp_ready(self) -> bool:
        return bool(
            self.twilio_account_sid and self.twilio_auth_token
            and self.twilio_whatsapp_from
        )

    def whatsapp_alert_ready(self) -> bool:
        return bool(self.whatsapp_ready() and self.twilio_whatsapp_to)

    def voice_ready(self) -> bool:
        return bool(
            self.voice_enabled
            and self.twilio_account_sid
            and self.twilio_auth_token
            and self.twilio_voice_number
            and self.elevenlabs_api_key
            and self.elevenlabs_voice_id
            and self.llm_api_key
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
