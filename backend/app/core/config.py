"""Configuración centralizada de la plataforma mediante Pydantic Settings.

Las credenciales y el modelo LLM (SECRET_KEY, GROQ_API_KEY, GROQ_MODEL) se leen
exclusivamente desde variables de entorno; no incluyen secretos ni modelos Groq por defecto.
"""

from functools import lru_cache
from typing import Dict, Literal, Optional

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.services.ai_exceptions import LLMUnavailableError

INSECURE_SECRET_PLACEHOLDERS = {
    "tu_clave_secreta_super_segura",
    "super_secret_key_bienestar_universitario_2026",
    "changeme",
    "secret",
    "cambiar_secret_key",
}


class Settings(BaseSettings):
    """Configuración tipada del backend y módulos RFDL-01, RFDL-02 y RFDL-03."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    # --- Seguridad y base de datos ---
    DATABASE_URL: Optional[str] = Field(default=None)
    DB_AUTO_CREATE_ALL: bool = Field(default=False)
    SECRET_KEY: Optional[SecretStr] = Field(default=None)
    JWT_ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=1440, ge=5, le=43200)

    # --- Proveedor LLM externo (Groq) ---
    # Sin valor predeterminado para GROQ_MODEL: debe configurarse explícitamente en .env.
    GROQ_API_KEY: Optional[SecretStr] = Field(default=None)
    GROQ_MODEL: Optional[str] = Field(default=None)
    GROQ_TIMEOUT_SECONDS: float = Field(default=20.0, gt=0.0, le=120.0)
    GROQ_CHAT_TEMPERATURE: float = Field(default=0.2, ge=0.0, le=1.0)
    GROQ_CHAT_MAX_TOKENS: int = Field(default=512, ge=64, le=4096)

    # --- RFDL-01: Clasificación temática (no diagnóstica) ---
    AI_CLASSIFIER_MODEL: str = Field(
        default="MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
    )
    AI_CLASSIFIER_HYPOTHESIS_TEMPLATE: str = Field(
        default="Esta consulta estudiantil trata sobre {}."
    )
    AI_CLASSIFIER_MULTI_LABEL: bool = Field(default=True)
    AI_CLASSIFIER_THRESHOLD_FISICO: float = Field(default=0.45, ge=0.0, le=1.0)
    AI_CLASSIFIER_THRESHOLD_EMOCIONAL: float = Field(default=0.45, ge=0.0, le=1.0)
    AI_CLASSIFIER_THRESHOLD_ACADEMICO: float = Field(default=0.45, ge=0.0, le=1.0)
    AI_CLASSIFIER_THRESHOLD_OTRO: float = Field(default=0.50, ge=0.0, le=1.0)
    AI_CLASSIFIER_MAX_INPUT_CHARS: int = Field(default=1000, ge=50, le=5000)

    # --- RFDL-02: Embeddings, ETL y recuperación semántica ---
    AI_EMBEDDING_MODEL: str = Field(
        default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )
    AI_EMBEDDING_DIMENSION: int = Field(default=384, ge=32, le=4096)
    AI_EMBEDDING_BATCH_SIZE: int = Field(default=32, ge=1, le=256)
    # Ajustados a la ventana de 128 tokens de paraphrase-multilingual-MiniLM-L12-v2
    AI_ETL_CHUNK_SIZE: int = Field(default=300, ge=100, le=2000)
    AI_ETL_CHUNK_OVERLAP: int = Field(default=50, ge=0, le=500)
    AI_ETL_MIN_CHUNK_CHARS: int = Field(default=50, ge=20, le=500)
    AI_ETL_MAX_CHUNK_TOKENS: int = Field(default=110, ge=32, le=512)
    AI_RETRIEVAL_DEFAULT_LIMIT: int = Field(default=5, ge=1, le=50)
    AI_RETRIEVAL_MAX_LIMIT: int = Field(default=10, ge=1, le=50)
    AI_RETRIEVAL_MIN_SIMILARITY: float = Field(default=0.35, ge=0.0, le=1.0)
    AI_RETRIEVAL_MIN_RESULTS_FOR_GROUNDING: int = Field(default=1, ge=1, le=10)

    # --- RFDL-03: Asistente conversacional fundamentado ---
    AI_CHAT_HISTORY_LIMIT: int = Field(default=6, ge=0, le=20)
    AI_CHAT_MAX_CONTEXT_CHARS: int = Field(default=4000, ge=500, le=16000)
    AI_CHAT_MAX_INPUT_CHARS: int = Field(default=800, ge=50, le=4000)
    AI_CHAT_MAX_RESPONSE_CHARS: int = Field(default=1200, ge=100, le=4000)

    # --- Ejecución de modelos, concurrencia y rate limiting ---
    AI_PRELOAD_MODELS: bool = Field(default=False)
    AI_INFERENCE_MAX_WORKERS: int = Field(default=2, ge=1, le=16)
    AI_INFERENCE_MAX_CONCURRENT: int = Field(default=2, ge=1, le=16)
    AI_INFERENCE_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0.0, le=300.0)
    AI_DEVICE: Literal["cpu", "cuda", "mps"] = Field(default="cpu")
    HF_HOME: str = Field(default="/app/.cache/huggingface")
    AI_RATE_LIMIT_CLASSIFY: str = Field(default="30/minute")
    AI_RATE_LIMIT_SEARCH: str = Field(default="30/minute")
    AI_RATE_LIMIT_CHAT: str = Field(default="15/minute")

    @field_validator("GROQ_MODEL", mode="before")
    @classmethod
    def normalize_groq_model(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_cross_fields(self) -> "Settings":
        if self.AI_ETL_CHUNK_OVERLAP >= self.AI_ETL_CHUNK_SIZE:
            raise ValueError("AI_ETL_CHUNK_OVERLAP debe ser menor que AI_ETL_CHUNK_SIZE.")
        if self.AI_RETRIEVAL_DEFAULT_LIMIT > self.AI_RETRIEVAL_MAX_LIMIT:
            raise ValueError(
                "AI_RETRIEVAL_DEFAULT_LIMIT no puede superar AI_RETRIEVAL_MAX_LIMIT."
            )
        return self

    @property
    def classifier_thresholds(self) -> Dict[str, float]:
        return {
            "bienestar_fisico": self.AI_CLASSIFIER_THRESHOLD_FISICO,
            "bienestar_emocional": self.AI_CLASSIFIER_THRESHOLD_EMOCIONAL,
            "bienestar_academico": self.AI_CLASSIFIER_THRESHOLD_ACADEMICO,
            "otro": self.AI_CLASSIFIER_THRESHOLD_OTRO,
        }

    def get_secret_key(self) -> str:
        """Devuelve SECRET_KEY desde el entorno; falla si falta, es corta o es insegura."""
        raw = self.SECRET_KEY.get_secret_value().strip() if self.SECRET_KEY else ""
        if not raw:
            raise RuntimeError(
                "La variable de entorno SECRET_KEY no está configurada. "
                "Define una clave aleatoria de al menos 32 caracteres."
            )
        if raw.lower() in INSECURE_SECRET_PLACEHOLDERS or len(raw) < 32:
            raise RuntimeError(
                "SECRET_KEY es insegura o demasiado corta (mínimo 32 caracteres y sin valores de ejemplo)."
            )
        return raw

    def get_groq_api_key(self) -> Optional[str]:
        if not self.GROQ_API_KEY:
            return None
        val = self.GROQ_API_KEY.get_secret_value().strip()
        return val or None

    def get_groq_model(self) -> Optional[str]:
        if not self.GROQ_MODEL:
            return None
        val = self.GROQ_MODEL.strip()
        return val or None

    def require_groq_model(self) -> str:
        """Devuelve GROQ_MODEL o lanza error claro si no fue configurado en el entorno."""
        model = self.get_groq_model()
        if not model:
            raise LLMUnavailableError(
                "La variable de entorno GROQ_MODEL no está configurada. "
                "Define explícitamente un modelo activo en Groq que soporte salida JSON.",
                code="GROQ_MODEL_NOT_CONFIGURED",
            )
        return model


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve la instancia cacheada de Settings."""
    return Settings()