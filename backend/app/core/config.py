"""Central application settings (12-factor: everything comes from environment variables)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "IntelliPulse AI"
    ENV: str = "development"  # development | production | test
    DEBUG: bool = False

    # --- Database -----------------------------------------------------------
    # SQLite works out of the box for local development.
    # Production: postgresql+psycopg2://user:pass@host:5432/intellipulse
    DATABASE_URL: str = f"sqlite:///{BACKEND_DIR / 'intellipulse.db'}"

    # --- Security -----------------------------------------------------------
    SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_ALGORITHM: str = "HS256"
    REGISTRATION_OPEN: bool = True
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"
    RATE_LIMIT_PER_MINUTE: int = 240
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20
    CHAT_RATE_LIMIT_PER_MINUTE: int = 30

    # --- Storage & upload limits --------------------------------------------
    STORAGE_DIR: str = str(BACKEND_DIR / "storage")
    MAX_UPLOAD_MB: int = 50
    MAX_ROWS: int = 1_000_000
    MAX_COLUMNS: int = 300
    ALLOWED_EXTENSIONS: str = ".csv,.tsv,.xlsx,.xls,.json"
    # External ingestion (REST API / database). Private/loopback targets are blocked
    # unless this is true (needed for local demos with a local database).
    ALLOW_LOCAL_SOURCES: bool = False
    EXTERNAL_FETCH_TIMEOUT: int = 20

    # --- LLM (provider independent) -----------------------------------------
    # offline  : no LLM; deterministic rule-based planner (works with no API key)
    # openai   : any OpenAI-compatible API (OpenAI, Azure-compatible gateways, Groq, vLLM...)
    # ollama   : local models through Ollama's OpenAI-compatible endpoint
    # anthropic: Anthropic Messages API
    LLM_PROVIDER: str = "offline"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: str | None = None
    LLM_API_KEY: str | None = None
    LLM_TIMEOUT: int = 60
    LLM_TEMPERATURE: float = 0.0

    # --- Embeddings / vector search ------------------------------------------
    # hashing              : deterministic, dependency-free (default)
    # sentence-transformers: local semantic model (pip install sentence-transformers)
    # openai               : OpenAI-compatible /embeddings endpoint
    EMBEDDING_BACKEND: str = "hashing"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    EMBEDDING_DIM: int = 384
    VECTOR_BACKEND: str = "auto"  # auto | numpy | pgvector

    # --- Text-to-SQL safety ---------------------------------------------------
    SQL_ROW_LIMIT: int = 1000
    SQL_TIMEOUT_SECONDS: int = 10

    # --- ML ------------------------------------------------------------------
    MAX_TRAIN_ROWS: int = 150_000
    MLFLOW_TRACKING_URI: str | None = None
    DRIFT_SHARE_THRESHOLD: float = 0.3
    PERFORMANCE_DEGRADATION_THRESHOLD: float = 0.10

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_extensions(self) -> set[str]:
        return {e.strip().lower() for e in self.ALLOWED_EXTENSIONS.split(",") if e.strip()}

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
