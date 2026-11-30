"""Servicio RFDL-02: Recuperación semántica de recursos autorizados sobre pgvector.

Realiza búsqueda por similitud coseno únicamente sobre documentos marcados como
autorizados y activos (`autorizado = True`, `activo = True`), ajusta `hnsw.ef_search`
en PostgreSQL para mitigar el posfiltrado, aplica un umbral mínimo configurable
(`AI_RETRIEVAL_MIN_SIMILARITY`) y declara de forma explícita cuando no existe
evidencia suficiente (`sin_informacion_suficiente`).
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text

from app.core.inference_executor import InferenceExecutor, get_inference_executor
from app.services.ai_contracts import EstadoRecuperacion, TemaBienestar
from app.services.ai_exceptions import AIServiceError
from app.services.embedding_service import EmbeddingService, get_embedding_service

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {cat.value for cat in TemaBienestar}

MENSAJE_SIN_INFORMACION = (
    "No se encontró información suficiente en los documentos autorizados para responder "
    "con respaldo a esta consulta."
)


def _configure_hnsw_ef_search(db: Any, limit: int, min_ef_search: int = 40) -> None:
    """Ajusta `hnsw.ef_search` en PostgreSQL para reducir pérdida de resultados tras posfiltrado."""
    bind = getattr(db, "bind", None)
    dialect = getattr(bind, "dialect", None)
    if getattr(dialect, "name", None) != "postgresql":
        return

    ef_search = max(int(min_ef_search), int(limit) * 4)
    try:
        db.execute(text(f"SET LOCAL hnsw.ef_search = {ef_search}"))
    except Exception:
        logger.debug("No se pudo aplicar SET LOCAL hnsw.ef_search=%s.", ef_search, exc_info=True)


def _default_vector_query_runner(
    db: Any,
    query_vector: List[float],
    limit: int,
    categoria: Optional[str],
) -> Sequence[Tuple[Any, Any, float]]:
    """Consulta pgvector ordenada por distancia coseno ascendente (usa índice HNSW)."""
    from app.models.ai_models import Documento, FragmentoDocumento

    _configure_hnsw_ef_search(db, limit=limit)

    distance_expr = FragmentoDocumento.embedding.cosine_distance(query_vector).label(
        "cosine_distance"
    )
    stmt = (
        db.query(FragmentoDocumento, Documento, distance_expr)
        .join(Documento, FragmentoDocumento.documento_id == Documento.id)
        .filter(Documento.autorizado.is_(True))
        .filter(Documento.activo.is_(True))
    )

    if categoria is not None:
        stmt = stmt.filter(Documento.categoria == categoria)

    return stmt.order_by(distance_expr.asc()).limit(limit).all()


class RetrievalService:
    """Servicio de búsqueda semántica sobre pgvector con trazabilidad de fuentes (RFDL-02)."""

    def __init__(
        self,
        settings: Optional[Any] = None,
        embedding_service: Optional[EmbeddingService] = None,
        query_runner: Optional[
            Callable[[Any, List[float], int, Optional[str]], Sequence[Tuple[Any, Any, float]]]
        ] = None,
    ) -> None:
        self._settings = settings
        self._embedding_service = embedding_service
        self._query_runner = query_runner or _default_vector_query_runner

    def _get_settings(self) -> Any:
        if self._settings is None:
            from app.core.config import get_settings

            self._settings = get_settings()
        return self._settings

    def _get_embedding_service(self) -> EmbeddingService:
        if self._embedding_service is None:
            self._embedding_service = get_embedding_service()
        return self._embedding_service

    def _validate_parameters(
        self,
        query: str,
        limit: Optional[int],
        categoria: Optional[str],
    ) -> Tuple[str, int, Optional[str]]:
        if not isinstance(query, str) or not query.strip():
            raise AIServiceError(
                "La consulta de búsqueda no puede estar vacía.",
                code="INVALID_SEARCH_INPUT",
                http_status=422,
            )

        cleaned_query = query.strip()
        settings = self._get_settings()
        max_chars = int(getattr(settings, "AI_CLASSIFIER_MAX_INPUT_CHARS", 1000))
        if len(cleaned_query) > max_chars:
            raise AIServiceError(
                f"La consulta excede el límite máximo permitido de {max_chars} caracteres.",
                code="INPUT_TOO_LONG",
                http_status=422,
                details={"max_chars": max_chars, "received_chars": len(cleaned_query)},
            )

        default_limit = int(settings.AI_RETRIEVAL_DEFAULT_LIMIT)
        max_limit = int(settings.AI_RETRIEVAL_MAX_LIMIT)
        effective_limit = default_limit if limit is None else int(limit)
        if effective_limit < 1 or effective_limit > max_limit:
            raise AIServiceError(
                f"El límite de resultados debe estar entre 1 y {max_limit}.",
                code="INVALID_SEARCH_LIMIT",
                http_status=422,
                details={
                    "min_limit": 1,
                    "max_limit": max_limit,
                    "received_limit": effective_limit,
                },
            )

        cleaned_category: Optional[str] = None
        if categoria is not None and str(categoria).strip():
            cleaned_category = str(categoria).strip().lower()
            if cleaned_category not in VALID_CATEGORIES:
                raise AIServiceError(
                    f"Categoría inválida '{cleaned_category}'. Válidas: {sorted(VALID_CATEGORIES)}.",
                    code="INVALID_SEARCH_CATEGORY",
                    http_status=422,
                    details={"categoria": cleaned_category},
                )

        return cleaned_query, effective_limit, cleaned_category

    def search_by_vector(
        self,
        db: Any,
        query_text: str,
        query_vector: List[float],
        *,
        limit: int,
        categoria: Optional[str] = None,
        min_similarity: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Ejecuta la consulta vectorial en PostgreSQL y construye la respuesta estructurada."""
        if db is None:
            raise AIServiceError(
                "Se requiere una sesión de base de datos activa para la recuperación semántica.",
                code="RETRIEVAL_DB_UNAVAILABLE",
                http_status=503,
            )

        settings = self._get_settings()
        threshold = (
            float(settings.AI_RETRIEVAL_MIN_SIMILARITY)
            if min_similarity is None
            else float(min_similarity)
        )
        min_results = int(settings.AI_RETRIEVAL_MIN_RESULTS_FOR_GROUNDING)

        try:
            rows = self._query_runner(db, query_vector, limit, categoria)
        except AIServiceError:
            raise
        except Exception as exc:
            logger.exception("Error ejecutando búsqueda vectorial en pgvector.")
            raise AIServiceError(
                "No fue posible ejecutar la búsqueda semántica en la base de datos.",
                code="RETRIEVAL_QUERY_ERROR",
                http_status=503,
            ) from exc

        resultados: List[Dict[str, Any]] = []
        for fragmento, documento, distance in rows:
            # En pgvector, cosine_distance = 1 - cosine_similarity
            similarity = max(0.0, min(1.0, 1.0 - float(distance)))
            if similarity < threshold:
                continue

            fecha_doc = getattr(documento, "fecha_documento", None)
            resultados.append(
                {
                    "fragmento_id": int(fragmento.id),
                    "documento_id": int(documento.id),
                    "indice_fragmento": int(fragmento.indice_fragmento),
                    "titulo_documento": str(documento.titulo),
                    "fuente": str(documento.fuente),
                    "tipo_documento": str(documento.tipo_documento),
                    "categoria": documento.categoria,
                    "url_o_referencia": documento.url_o_referencia,
                    "es_demostracion": bool(getattr(documento, "es_demostracion", False)),
                    "licencia": getattr(documento, "licencia", None),
                    "fecha_documento": fecha_doc.isoformat() if hasattr(fecha_doc, "isoformat") else fecha_doc,
                    "texto": str(fragmento.texto),
                    "similitud": round(similarity, 4),
                    "metadatos": fragmento.metadatos,
                }
            )

        evidencia_suficiente = len(resultados) >= min_results
        estado = (
            EstadoRecuperacion.OK.value
            if evidencia_suficiente
            else EstadoRecuperacion.SIN_INFORMACION_SUFICIENTE.value
        )

        return {
            "estado": estado,
            "consulta": query_text,
            "categoria_filtrada": categoria,
            "evidencia_suficiente": evidencia_suficiente,
            "total_resultados": len(resultados),
            "umbral_similitud_aplicado": threshold,
            "limite_aplicado": limit,
            "modelo_embeddings": str(settings.AI_EMBEDDING_MODEL),
            "mensaje": None if evidencia_suficiente else MENSAJE_SIN_INFORMACION,
            "resultados": resultados,
        }

    def search(
        self,
        db: Any,
        query: str,
        limit: Optional[int] = None,
        categoria: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Búsqueda síncrona (vectoriza la consulta y consulta pgvector)."""
        cleaned_query, effective_limit, cleaned_category = self._validate_parameters(
            query=query,
            limit=limit,
            categoria=categoria,
        )
        query_vector = self._get_embedding_service().embed_query(cleaned_query)
        return self.search_by_vector(
            db=db,
            query_text=cleaned_query,
            query_vector=query_vector,
            limit=effective_limit,
            categoria=cleaned_category,
        )

    async def search_async(
        self,
        db: Any,
        query: str,
        limit: Optional[int] = None,
        categoria: Optional[str] = None,
        *,
        executor: Optional[InferenceExecutor] = None,
    ) -> Dict[str, Any]:
        """Vectoriza y consulta pgvector sin bloquear el event loop de FastAPI."""
        cleaned_query, effective_limit, cleaned_category = self._validate_parameters(
            query=query,
            limit=limit,
            categoria=categoria,
        )
        exec_instance = executor or get_inference_executor()
        query_vector = await self._get_embedding_service().embed_query_async(
            cleaned_query,
            executor=exec_instance,
        )
        return await run_in_threadpool(
            self.search_by_vector,
            db=db,
            query_text=cleaned_query,
            query_vector=query_vector,
            limit=effective_limit,
            categoria=cleaned_category,
        )


_service_lock = threading.Lock()
_default_retrieval_service: Optional[RetrievalService] = None


def get_retrieval_service() -> RetrievalService:
    """Devuelve la instancia compartida del servicio de recuperación semántica RFDL-02."""
    global _default_retrieval_service
    with _service_lock:
        if _default_retrieval_service is None:
            _default_retrieval_service = RetrievalService()
        return _default_retrieval_service