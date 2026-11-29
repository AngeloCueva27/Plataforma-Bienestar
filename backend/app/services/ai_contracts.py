# backend/app/services/ai_contracts.py
"""Contratos internos (Enums y Protocols) para los servicios RFDL-01, RFDL-02 y RFDL-03."""

from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, Sequence, runtime_checkable


class TemaBienestar(str, Enum):
    """Categorías temáticas no diagnósticas (RFDL-01)."""

    BIENESTAR_FISICO = "bienestar_fisico"
    BIENESTAR_EMOCIONAL = "bienestar_emocional"
    BIENESTAR_ACADEMICO = "bienestar_academico"
    OTRO = "otro"


class EstadoRecuperacion(str, Enum):
    """Estado explícito de la búsqueda semántica (RFDL-02)."""

    OK = "ok"
    SIN_INFORMACION_SUFICIENTE = "sin_informacion_suficiente"


class EstadoRespuestaChat(str, Enum):
    """Estado explícito de la generación fundamentada (RFDL-03)."""

    FUNDAMENTADA = "fundamentada"
    SIN_INFORMACION_SUFICIENTE = "sin_informacion_suficiente"
    SERVICIO_NO_DISPONIBLE = "servicio_no_disponible"
    BLOQUEADA_SEGURIDAD = "bloqueada_seguridad"


@runtime_checkable
class ClassifierServiceProtocol(Protocol):
    def classify(self, text: str) -> Dict[str, Any]:
        """Clasifica temáticamente una consulta estudiantil con puntuaciones y umbrales."""
        ...


@runtime_checkable
class EmbeddingServiceProtocol(Protocol):
    def embed_query(self, text: str) -> List[float]:
        """Genera el vector de embedding normalizado para una consulta."""
        ...

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        """Genera embeddings normalizados en lote para fragmentos de documentos."""
        ...


@runtime_checkable
class ETLServiceProtocol(Protocol):
    def ingest_file(self, db: Any, file_path: str, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Extrae, limpia, segmenta, vectoriza y carga un documento autorizado."""
        ...


@runtime_checkable
class RetrievalServiceProtocol(Protocol):
    def search(
        self,
        db: Any,
        query: str,
        limit: Optional[int] = None,
        categoria: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Recupera fragmentos relevantes por similitud coseno o informa evidencia insuficiente."""
        ...


@runtime_checkable
class GroundedChatServiceProtocol(Protocol):
    async def process_message(
        self,
        db: Any,
        user_id: int,
        message: str,
        conversation_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Orquesta clasificación, recuperación, generación fundamentada, validación y persistencia."""
        ...