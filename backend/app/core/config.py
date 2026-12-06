from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator


class Settings(BaseSettings):
    app_name: str = "VEXION API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    frontend_origins: str = "http://localhost:5173"
    # Exact Base44 preview origin; keep this explicit (never use a wildcard).
    base44_preview_origin: str = "https://preview--vexion-next-core.base44.app"
    database_url: str = "postgresql+psycopg://businessbrain:businessbrain@localhost:5432/businessbrain"
    jwt_secret_key: str = "development-only-change-me"
    access_token_expire_minutes: int = 30
    s3_endpoint_url: str = ""
    s3_region: str = "auto"
    s3_bucket: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_upload_url_expire_seconds: int = 300
    s3_download_url_expire_seconds: int = 60
    quarantine_upload_ttl_hours: int = 24
    clamav_host: str = ""
    clamav_port: int = 3310
    clamav_timeout_seconds: int = 60
    frontend_base_url: str = "http://localhost:5173"
    api_base_url: str = "https://businessbrain-api.onrender.com"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    payfast_merchant_id: str = ""
    payfast_merchant_key: str = ""
    payfast_passphrase: str = ""
    payfast_sandbox: bool = True
    # EFT bank details and operator allowlist are configured only as Render secrets/env vars.
    billing_admin_emails: str = ""
    eft_bank_name: str = ""
    eft_account_holder: str = ""
    eft_account_number: str = ""
    eft_account_type: str = ""
    eft_branch_code: str = ""
    eft_payment_reference_prefix: str = "VEX"
    eft_invoice_due_days: int = 7

    @property
    def platform_billing_admin_email_set(self) -> set[str]:
        return {value.strip().lower() for value in self.billing_admin_emails.split(",") if value.strip()}

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_driver(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql+psycopg2://"):
            return value.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
        return value

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        configured = [origin.strip().rstrip("/") for origin in self.frontend_origins.split(",") if origin.strip()]
        preview = self.base44_preview_origin.strip().rstrip("/")
        if preview and preview not in configured:
            configured.append(preview)
        return configured

    @property
    def public_frontend_base_url(self) -> str:
        configured = self.frontend_base_url.strip().rstrip("/")
        if self.app_env.lower() == "production" and not configured.startswith("https://"):
            return next((origin.rstrip("/") for origin in self.cors_origins if origin.startswith("https://")), "")
        return configured


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
