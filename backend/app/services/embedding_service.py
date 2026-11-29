"""Servicio de embeddings multilingües para RFDL-02 y pipeline ETL.

Utiliza un modelo preentrenado de SentenceTransformers configurable por variables de entorno
(por defecto sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2), generando vectores
L2-normalizados compatibles con similitud coseno en pgvector.
"""

from __future__ import annotations

import logging
import math
import os
import threading
from typing import Any, Callable, List, Optional, Sequence

from app.core.inference_executor import InferenceExecutor, get_inference_executor
from app.services.ai_exceptions import (
    AIServiceError,
    ModelLoadError,
    ModelUnavailableError,
)

logger = logging.getLogger(__name__)


def _default_model_loader(model_name: str, device: str, hf_home: str) -> Any:
    """Carga el modelo SentenceTransformer de forma controlada usando la caché configurada."""
    os.environ.setdefault("HF_HOME", hf_home)
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise ModelLoadError(
            "La librería 'sentence-transformers' no está instalada en el entorno del servidor."
        ) from exc

    try:
        return SentenceTransformer(model_name, device=device)
    except Exception as exc:
        raise ModelLoadError(
            f"No fue posible cargar el modelo de embeddings configurado ({model_name})."
        ) from exc


def _to_float_list(raw_vector: Any) -> List[float]:
    if hasattr(raw_vector, "tolist"):
        raw_vector = raw_vector.tolist()
    return [float(v) for v in raw_vector]


def _l2_normalize(vector: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0 or not math.isfinite(norm):
        raise ModelUnavailableError(
            "El modelo de embeddings produjo un vector nulo o no finito."
        )
    return [v / norm for v in vector]


class EmbeddingService:
    """Genera embeddings densos normalizados para consultas y fragmentos de documentos."""

    def __init__(
        self,
        settings: Optional[Any] = None,
        model_loader: Optional[Callable[[str, str, str], Any]] = None,
        model: Optional[Any] = None,
    ) -> None:
        self._settings = settings
        self._model_loader = model_loader or _default_model_loader
        self._model = model
        self._lock = threading.Lock()

    def _get_settings(self) -> Any:
        if self._settings is None:
            from app.core.config import get_settings

            self._settings = get_settings()
        return self._settings

    def _get_or_load_model(self) -> Any:
        if self._model is not None:
            return self._model

        with self._lock:
            if self._model is None:
                settings = self._get_settings()
                self._model = self._model_loader(
                    settings.AI_EMBEDDING_MODEL,
                    settings.AI_DEVICE,
                    settings.HF_HOME,
                )
            return self._model

    def preload(self) -> None:
        """Precarga opcional del modelo de embeddings en memoria."""
        self._get_or_load_model()

    def _validate_and_normalize_vectors(
        self, raw_vectors: Any, expected_count: int
    ) -> List[List[float]]:
        settings = self._get_settings()
        expected_dim = int(settings.AI_EMBEDDING_DIMENSION)

        if hasattr(raw_vectors, "tolist"):
            raw_vectors = raw_vectors.tolist()

        if not isinstance(raw_vectors, list) or len(raw_vectors) != expected_count:
            raise ModelUnavailableError(
                "La cantidad de embeddings devuelta por el modelo no coincide con las entradas."
            )

        normalized: List[List[float]] = []
        for vec in raw_vectors:
            floats = _to_float_list(vec)
            if len(floats) != expected_dim:
                raise ModelUnavailableError(
                    f"Dimensión de embedding incompatible: se esperaba {expected_dim}, "
                    f"se recibió {len(floats)}.",
                    details={"expected_dim": expected_dim, "received_dim": len(floats)},
                )
            normalized.append(_l2_normalize(floats))
        return normalized

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        """Genera embeddings L2-normalizados en lote para fragmentos de documentos."""
        if not texts:
            return []

        cleaned_texts: List[str] = []
        for idx, text in enumerate(texts):
            if not isinstance(text, str) or not text.strip():
                raise AIServiceError(
                    f"El texto en la posición {idx} está vacío y no puede vectorizarse.",
                    code="INVALID_EMBEDDING_INPUT",
                    http_status=422,
                )
            cleaned_texts.append(text.strip())

        settings = self._get_settings()
        model = self._get_or_load_model()
        batch_size = int(settings.AI_EMBEDDING_BATCH_SIZE)

        try:
            raw_vectors = model.encode(
                cleaned_texts,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        except AIServiceError:
            raise
        except Exception as exc:
            raise ModelUnavailableError(
                "Ocurrió un fallo durante la generación de embeddings en lote."
            ) from exc

        return self._validate_and_normalize_vectors(
            raw_vectors, expected_count=len(cleaned_texts)
        )

    def embed_query(self, text: str) -> List[float]:
        """Genera el embedding L2-normalizado para una consulta individual."""
        if not isinstance(text, str) or not text.strip():
            raise AIServiceError(
                "La consulta para generar embedding no puede estar vacía.",
                code="INVALID_EMBEDDING_INPUT",
                http_status=422,
            )
        vectors = self.embed_documents([text.strip()])
        return vectors[0]

    async def embed_query_async(
        self,
        text: str,
        *,
        executor: Optional[InferenceExecutor] = None,
    ) -> List[float]:
        """Ejecuta embed_query fuera del event loop principal de FastAPI."""
        exec_instance = executor or get_inference_executor()
        return await exec_instance.run(self.embed_query, text)

    async def embed_documents_async(
        self,
        texts: Sequence[str],
        *,
        executor: Optional[InferenceExecutor] = None,
    ) -> List[List[float]]:
        """Ejecuta embed_documents fuera del event loop principal de FastAPI."""
        exec_instance = executor or get_inference_executor()
        return await exec_instance.run(self.embed_documents, list(texts))


_service_lock = threading.Lock()
_default_embedding_service: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    """Devuelve la instancia compartida del servicio de embeddings."""
    global _default_embedding_service
    with _service_lock:
        if _default_embedding_service is None:
            _default_embedding_service = EmbeddingService()
        return _default_embedding_service