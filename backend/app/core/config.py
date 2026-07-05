from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Supabase — new API key names (sb_publishable_ / sb_secret_)
    # Legacy names SUPABASE_KEY / SUPABASE_SERVICE_KEY still accepted.
    SUPABASE_URL: str
    SUPABASE_PUBLISHABLE_KEY: str = Field(
        validation_alias=AliasChoices("SUPABASE_PUBLISHABLE_KEY", "SUPABASE_KEY")
    )
    SUPABASE_SECRET_KEY: str = Field(
        validation_alias=AliasChoices("SUPABASE_SECRET_KEY", "SUPABASE_SERVICE_KEY")
    )
    SUPABASE_JWKS_URL: str = ""

    # Direct Postgres — required for Alembic/SQLAlchemy (Session pooler URI from dashboard)
    DATABASE_URL: str = ""

    # Cloudflare R2 (S3-compatible)
    R2_ACCESS_KEY_ID: str
    R2_SECRET_ACCESS_KEY: str
    R2_ENDPOINT_URL: str
    R2_BUCKET_NAME: str

    # Redis / Celery — required from Phase 1
    REDIS_URL: str = ""
    CELERY_BROKER_URL: str = ""
    CELERY_RESULT_BACKEND: str = ""
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # Gemini (Google AI Studio free tier — LLM + embeddings)
    GEMINI_API_KEY: str = Field(
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY")
    )
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"

    # JWT — set SECRET_KEY in .env (run: python scripts/generate_jwt_secret.py)
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # DuckDB
    DUCKDB_PATH: str = "/data/duckdb/analytics.duckdb"
    DUCKDB_MEMORY_LIMIT: str = "1GB"

    # File limits
    MAX_UPLOAD_SIZE_GB: int = 5
    CHUNK_ROW_COUNT: int = 100_000
    WIDE_DATASET_COLUMN_THRESHOLD: int = 50
    COLUMN_SELECTION_TOP_K: int = 20
    AI_STANDARDISATION_MAX_DISTINCT: int = 500
    AI_STANDARDISATION_SAMPLE_SIZE: int = 200
    SQL_MAX_RESULT_ROWS: int = 10_000
    SQL_MAX_SCAN_ROWS: int = 10_000_000
    EXPORT_SYNC_MAX_MB: int = 100

    @property
    def supabase_jwks_url(self) -> str:
        if self.SUPABASE_JWKS_URL:
            return self.SUPABASE_JWKS_URL
        return f"{self.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"

    class Config:
        env_file = ".env"
        extra = "ignore"
        populate_by_name = True


settings = Settings()