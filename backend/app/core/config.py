"""Configuración centralizada del backend y módulos de IA (RFDL-01, RFDL-02, RFDL-03).

Todas las claves sensibles, identificadores de modelos, umbrales y límites de uso
se cargan desde variables de entorno para evitar valores fijos en el código.
"""

from functools import lru_cache
from typing import Dict, Literal, Optional

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parámetros de configuración validados mediante Pydantic Settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Base de datos ---
    DATABASE_URL: str = Field(
        default="postgresql://postgres:postgres@db:5432/bienestardb",
        description="Cadena de conexión SQLAlchemy a PostgreSQL.",
    )

    # --- Groq (LLM para RFDL-03 y servicios existentes) ---
    GROQ_API_KEY: Optional[SecretStr] = Field(
        default=None,
        description="Clave API de Groq (solo por variable de entorno; nunca en código).",
    )
    GROQ_MODEL: str = Field(
        default="llama3-70b-8192",
        description="Identificador del modelo en Groq.",
    )
    GROQ_TIMEOUT_SECONDS: float = Field(default=20.0, gt=0.0, le=120.0)
    GROQ_CHAT_TEMPERATURE: float = Field(default=0.2, ge=0.0, le=1.0)
    GROQ_CHAT_MAX_TOKENS: int = Field(default=512, ge=64, le=4096)

    # --- RFDL-01: Clasificación temática (no diagnóstica) ---
    # Nota: Los umbrales por defecto son provisionales y deben calibrarse tras evaluación.
    AI_CLASSIFIER_MODEL: str = Field(
        default="MoritzLaurer/mDeBERTa-v3-base-mnli-xnli",
        description="Modelo Transformer preentrenado para clasificación temática zero-shot.",
    )
    AI_CLASSIFIER_HYPOTHESIS_TEMPLATE: str = Field(
        default="Esta consulta estudiantil trata sobre {}.",
    )
    AI_CLASSIFIER_MULTI_LABEL: bool = Field(default=True)
    AI_CLASSIFIER_THRESHOLD_FISICO: float = Field(default=0.45, ge=0.0, le=1.0)
    AI_CLASSIFIER_THRESHOLD_EMOCIONAL: float = Field(default=0.45, ge=0.0, le=1.0)
    AI_CLASSIFIER_THRESHOLD_ACADEMICO: float = Field(default=0.45, ge=0.0, le=1.0)
    AI_CLASSIFIER_THRESHOLD_OTRO: float = Field(default=0.50, ge=0.0, le=1.0)
    AI_CLASSIFIER_MAX_INPUT_CHARS: int = Field(default=1000, ge=50, le=5000)

    # --- RFDL-02: Embeddings, ETL y recuperación semántica ---
    AI_EMBEDDING_MODEL: str = Field(
        default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        description="Modelo de embeddings multilingüe para similitud coseno.",
    )
    AI_EMBEDDING_DIMENSION: int = Field(default=384, ge=64, le=4096)
    AI_EMBEDDING_BATCH_SIZE: int = Field(default=32, ge=1, le=256)
    AI_ETL_CHUNK_SIZE: int = Field(default=700, ge=150, le=4000)
    AI_ETL_CHUNK_OVERLAP: int = Field(default=120, ge=0, le=1000)
    AI_ETL_MIN_CHUNK_CHARS: int = Field(default=80, ge=20, le=1000)
    AI_RETRIEVAL_DEFAULT_LIMIT: int = Field(default=5, ge=1, le=20)
    AI_RETRIEVAL_MAX_LIMIT: int = Field(default=10, ge=1, le=50)
    AI_RETRIEVAL_MIN_SIMILARITY: float = Field(default=0.35, ge=0.0, le=1.0)
    AI_RETRIEVAL_MIN_RESULTS_FOR_GROUNDING: int = Field(default=1, ge=1, le=10)

    # --- RFDL-03: Asistente conversacional fundamentado ---
    AI_CHAT_HISTORY_LIMIT: int = Field(default=6, ge=0, le=20)
    AI_CHAT_MAX_CONTEXT_CHARS: int = Field(default=4000, ge=500, le=16000)
    AI_CHAT_MAX_INPUT_CHARS: int = Field(default=800, ge=50, le=4000)
    AI_CHAT_MAX_RESPONSE_CHARS: int = Field(default=1200, ge=100, le=4000)

    # --- Ejecución de inferencia, caché y límites de uso ---
    AI_PRELOAD_MODELS: bool = Field(default=False)
    AI_INFERENCE_MAX_WORKERS: int = Field(default=2, ge=1, le=16)
    AI_INFERENCE_MAX_CONCURRENT: int = Field(default=2, ge=1, le=16)
    AI_INFERENCE_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0.0, le=300.0)
    AI_DEVICE: Literal["cpu", "cuda", "mps"] = Field(default="cpu")
    HF_HOME: str = Field(default="/app/.cache/huggingface")

    AI_RATE_LIMIT_CLASSIFY: str = Field(default="30/minute")
    AI_RATE_LIMIT_SEARCH: str = Field(default="30/minute")
    AI_RATE_LIMIT_CHAT: str = Field(default="15/minute")

    @model_validator(mode="after")
    def validate_cross_fields(self) -> "Settings":
        if self.AI_ETL_CHUNK_OVERLAP >= self.AI_ETL_CHUNK_SIZE:
            raise ValueError(
                "AI_ETL_CHUNK_OVERLAP debe ser estrictamente menor que AI_ETL_CHUNK_SIZE."
            )
        if self.AI_ETL_MIN_CHUNK_CHARS > self.AI_ETL_CHUNK_SIZE:
            raise ValueError(
                "AI_ETL_MIN_CHUNK_CHARS no puede ser mayor que AI_ETL_CHUNK_SIZE."
            )
        if self.AI_RETRIEVAL_DEFAULT_LIMIT > self.AI_RETRIEVAL_MAX_LIMIT:
            raise ValueError(
                "AI_RETRIEVAL_DEFAULT_LIMIT no puede superar AI_RETRIEVAL_MAX_LIMIT."
            )
        return self

    def get_groq_api_key(self) -> Optional[str]:
        """Devuelve la clave de Groq solo cuando se requiere inicializar el cliente."""
        if self.GROQ_API_KEY is None:
            return None
        value = self.GROQ_API_KEY.get_secret_value().strip()
        return value or None

    @property
    def classifier_thresholds(self) -> Dict[str, float]:
        """Mapa de umbrales configurables por categoría temática (RFDL-01)."""
        return {
            "bienestar_fisico": self.AI_CLASSIFIER_THRESHOLD_FISICO,
            "bienestar_emocional": self.AI_CLASSIFIER_THRESHOLD_EMOCIONAL,
            "bienestar_academico": self.AI_CLASSIFIER_THRESHOLD_ACADEMICO,
            "otro": self.AI_CLASSIFIER_THRESHOLD_OTRO,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna una instancia en caché de Settings."""
    return Settings()