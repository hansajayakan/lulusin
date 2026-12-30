import os
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SECRET_KEY = "dev-secret-key-ibikkg-simta-ai-change-in-production-2026"


class Settings(BaseSettings):
    APP_NAME: str = "Lulusin"
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    # Domain induk kampus. Seluruh subdomain otomatis diizinkan
    # (mis. @student.kwikkiangie.ac.id). Bisa lebih dari satu, pisahkan dengan koma.
    ALLOWED_EMAIL_DOMAIN: str = "kwikkiangie.ac.id"

    # Keamanan sesi & akun demo
    COOKIE_SECURE: bool = False          # set True saat aplikasi di-deploy dengan HTTPS
    SEED_DEMO_USER: bool = False         # True hanya untuk demo; kredensialnya tampil di halaman login
    DEMO_USER_PASSWORD: str = ""         # wajib diisi bila SEED_DEMO_USER aktif
    LOGIN_MAX_ATTEMPTS: int = 5          # batas gagal login sebelum dikunci sementara
    LOGIN_LOCK_MINUTES: int = 15

    # Admin awal (bootstrap). Jika ADMIN_EMAIL sudah terdaftar -> otomatis dijadikan admin saat server start.
    # Jika belum terdaftar dan ADMIN_PASSWORD diisi -> akun admin dibuat.
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""

    # Unggah pedoman (PDF) oleh Admin
    MAX_GUIDELINE_UPLOAD_MB: int = 30
    MAX_GUIDELINE_PAGES: int = 500
    # Asal (origin) tambahan yang dipercaya untuk request POST/DELETE, pisahkan dengan koma
    # (hanya perlu bila di belakang reverse proxy/domain berbeda)
    TRUSTED_ORIGINS: str = ""

    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(BASE_DIR / 'simta_ai_dev.db').as_posix()}",
    )

    # Konfigurasi LLM & Embedding untuk Chatbot RAG
    LLM_PROVIDER: str = "local"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"

    # Ketahanan LLM (Chatbot): retry, circuit breaker, dan batas pesan per pengguna
    LLM_MAX_RETRIES: int = 2                 # percobaan ulang tambahan untuk 429/5xx/timeout
    LLM_RETRY_BASE_S: float = 1.0            # jeda awal backoff eksponensial
    LLM_BREAKER_FAILS: int = 3               # gagal beruntun (non-kuota) sebelum LLM dilewati sementara
    LLM_BREAKER_COOLDOWN_S: float = 60.0
    LLM_QUOTA_COOLDOWN_S: float = 120.0      # jeda saat kuota/rate limit (429) terdeteksi
    CHAT_RATE_LIMIT_PER_MIN: int = 8         # pesan Chatbot per pengguna per menit (0 = tanpa batas)

    # Standar Pedoman IBI Kwik Kian Gie
    PAPER_A4_WIDTH_CM: float = 21.0
    PAPER_A4_HEIGHT_CM: float = 29.7
    MARGIN_LEFT_CM: float = 3.0
    MARGIN_RIGHT_CM: float = 2.5
    MARGIN_TOP_CM: float = 2.5
    MARGIN_BOTTOM_CM: float = 2.5
    TOLERANCE_CM: float = 0.05
    STANDARD_FONT_SIZE_PT: float = 12.0
    STANDARD_LINE_SPACING: float = 2.0

    # Path data & knowledge base
    KNOWLEDGE_CHUNKS_PATH: Path = BASE_DIR / "knowledge_base" / "pedoman_chunks.json"
    EMBEDDINGS_CACHE_PATH: Path = BASE_DIR / "knowledge_base" / "pedoman_embeddings.json"
    KBBI_NONSTANDARD_PATH: Path = BASE_DIR / "data" / "kbbi_nonstandard.json"
    GUIDELINE_UPLOAD_DIR: Path = BASE_DIR / "knowledge_base" / "uploads"
    KBBI_LEMMA_PATH: Path = BASE_DIR / "data" / "kbbi_lemma.txt"
    KBBI_COMMON_PATH: Path = BASE_DIR / "data" / "kbbi_common_words.txt"
    FOREIGN_TERMS_PATH: Path = BASE_DIR / "data" / "foreign_terms.txt"
    ENGLISH_WORDS_PATH: Path = BASE_DIR / "data" / "english_words.txt"
    ENGLISH_NAME_WORDS_PATH: Path = BASE_DIR / "data" / "english_name_words.txt"
    PRODUCT_NAMES_PATH: Path = BASE_DIR / "data" / "product_names.txt"

    @field_validator("APP_NAME")
    @classmethod
    def _legacy_app_name(cls, v: str) -> str:
        # File .env lama masih berisi nama sementara "SIMTA AI Assistant ..."; otomatis diganti nama baru.
        return "Lulusin" if v.strip().lower().startswith("simta ai") else (v.strip() or "Lulusin")

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

if settings.SECRET_KEY == DEFAULT_SECRET_KEY or len(settings.SECRET_KEY) < 32:
    print(
        "[PERINGATAN] SECRET_KEY masih default/terlalu pendek. "
        "Isi SECRET_KEY acak (>= 32 karakter) di .env sebelum deploy."
    )