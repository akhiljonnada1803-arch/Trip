from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-change-me-in-production-tripledger-secret-key"
MIN_PROD_JWT_SECRET_LENGTH = 32


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs to SQLAlchemy's psycopg v3 driver."""
    trimmed = url.strip()
    if trimmed.startswith("postgres://"):
        return "postgresql+psycopg://" + trimmed[len("postgres://") :]
    if trimmed.startswith("postgresql://"):
        return "postgresql+psycopg://" + trimmed[len("postgresql://") :]
    return trimmed


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "TripLedger API"
    # development | staging | production
    environment: str = "development"

    database_url: str = "sqlite:///./tripledger.db"
    # Non-transaction-pooled direct/session URL for Alembic migrations (e.g., Supabase port 5432).
    migration_database_url: str | None = None
    # Defaults to True in production (serverless NullPool) and False otherwise.
    db_null_pool: bool | None = None

    # Standalone HS256 secret (MUST be overridden via JWT_SECRET in production).
    jwt_secret: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 days

    # Optional Supabase Auth integration. Leave unset when using standalone FastAPI auth.
    supabase_jwt_secret: str | None = None
    supabase_jwt_audience: str = "authenticated"

    # Private Google Drive storage (organizer-owned OAuth 2.0, server-side ONLY).
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    google_oauth_redirect_uri: str | None = None
    drive_token_encryption_key: str | None = None
    google_drive_root_folder_name: str = "TripLedger"
    drive_oauth_state_ttl_seconds: int = 600
    drive_deep_link_scheme: str = "tripledger://drive-connected"

    # Legacy Supabase Storage fields (retained only for backward compatibility with old records).
    supabase_url: str | None = None
    supabase_service_role_key: str | None = None
    supabase_memories_bucket: str = "trip-memories"
    supabase_tickets_bucket: str = "trip-tickets"
    media_upload_url_ttl_seconds: int = 300
    media_download_url_ttl_seconds: int = 900

    # Comma-separated explicit origins. Wildcards are rejected in production.
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"
    # Bearer-token API does not use cookies; keep False unless cookie auth is added.
    cors_allow_credentials: bool = False

    invitation_expire_hours: int = 72
    # shortcut: no SMTP configured in MVP; safe default False so reset tokens never leak unless opted in locally.
    dev_return_reset_token: bool = False

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() in ("production", "prod")

    @property
    def normalized_database_url(self) -> str:
        return normalize_database_url(self.database_url)

    @property
    def effective_migration_url(self) -> str:
        return normalize_database_url(self.migration_database_url or self.database_url)

    @property
    def use_null_pool(self) -> bool:
        if self.db_null_pool is not None:
            return self.db_null_pool
        return self.is_production

    @property
    def parsed_cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def drive_oauth_configured(self) -> bool:
        return bool(
            self.google_oauth_client_id
            and self.google_oauth_client_secret
            and self.google_oauth_redirect_uri
            and self.drive_token_encryption_key
        )

    @property
    def storage_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)


def validate_production_settings(settings: Settings) -> None:
    """Fail fast on insecure or incompatible configuration when ENVIRONMENT=production."""
    if not settings.is_production:
        return
    errors: list[str] = []
    secret = settings.jwt_secret.strip()
    if not secret or secret == DEV_JWT_SECRET or len(secret) < MIN_PROD_JWT_SECRET_LENGTH:
        errors.append(
            f"JWT_SECRET must be set to a random secret of at least {MIN_PROD_JWT_SECRET_LENGTH} characters."
        )
    if is_sqlite(settings.normalized_database_url):
        errors.append("DATABASE_URL must point to PostgreSQL in production, not SQLite.")
    if settings.dev_return_reset_token:
        errors.append("DEV_RETURN_RESET_TOKEN must be false in production.")
    origins = settings.parsed_cors_origins
    if not origins or "*" in origins:
        errors.append("CORS_ORIGINS must specify explicit allowed origins (wildcard '*' is disallowed).")
    # Validate Google Drive OAuth config if partially set or present.
    drive_fields = (
        settings.google_oauth_client_id,
        settings.google_oauth_client_secret,
        settings.google_oauth_redirect_uri,
        settings.drive_token_encryption_key,
    )
    if any(drive_fields) and not all(drive_fields):
        errors.append(
            "GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, GOOGLE_OAUTH_REDIRECT_URI, "
            "and DRIVE_TOKEN_ENCRYPTION_KEY must all be set together."
        )
    if settings.google_oauth_redirect_uri and not settings.google_oauth_redirect_uri.startswith("https://"):
        errors.append("GOOGLE_OAUTH_REDIRECT_URI must use HTTPS in production.")
    if settings.drive_token_encryption_key:
        try:
            from cryptography.fernet import Fernet

            Fernet(settings.drive_token_encryption_key.encode("utf-8"))
        except Exception:
            errors.append("DRIVE_TOKEN_ENCRYPTION_KEY must be a valid base64 Fernet key.")
    if errors:
        raise RuntimeError("Unsafe production configuration: " + " ".join(errors))


@lru_cache
def get_settings() -> Settings:
    return Settings()


def is_sqlite(url: str | None = None) -> bool:
    target = url or get_settings().database_url
    return target.strip().startswith("sqlite")
