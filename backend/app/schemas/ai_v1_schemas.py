"""Esquemas Pydantic v2 para los endpoints /api/v1/ai (RFDL-01, RFDL-02 y RFDL-03)."""

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.services.ai_contracts import (
    EstadoRecuperacion,
    EstadoRespuestaChat,
    TemaBienestar,
)


class AIErrorResponse(BaseModel):
    """Estructura uniforme de errores de dominio para /api/v1/ai/*."""

    status: Literal["error"] = "error"
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None


# ==========================================
# RFDL-01: Clasificación temática
# ==========================================
class ClassifyRequest(BaseModel):
    """Entrada para clasificación temática no diagnóstica (RFDL-01)."""

    texto: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Texto de la consulta del estudiante a clasificar temáticamente.",
    )

    @field_validator("texto")
    @classmethod
    def strip_and_validate_texto(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El texto de la consulta no puede estar vacío.")
        return cleaned


class CategoryScore(BaseModel):
    """Puntuación individual por categoría temática y umbral aplicado."""

    categoria: TemaBienestar
    puntuacion: float = Field(..., ge=0.0, le=1.0)
    umbral_aplicado: float = Field(..., ge=0.0, le=1.0)
    seleccionada: bool


class ClassifyResponse(BaseModel):
    """Salida de clasificación temática (RFDL-01)."""

    estado: Literal["ok", "respaldo"]
    es_diagnostico: bool = False
    aviso_alcance: str = (
        "Clasificación temática informativa; no constituye diagnóstico clínico ni psicológico."
    )
    categorias_seleccionadas: List[CategoryScore] = Field(..., min_length=1)
    todas_las_puntuaciones: List[CategoryScore] = Field(..., min_length=4, max_length=4)
    modelo: str
    umbrales_provisionales: bool = True
    respaldo_activo: bool = False
    motivo_respaldo: Optional[str] = None


# ==========================================
# RFDL-02: Recuperación semántica (pgvector)
# ==========================================
class SearchRequest(BaseModel):
    """Entrada para búsqueda semántica sobre documentos autorizados (RFDL-02)."""

    consulta: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Consulta en lenguaje natural para recuperar fragmentos autorizados.",
    )
    limite: Optional[int] = Field(
        default=None,
        ge=1,
        le=50,
        description="Cantidad máxima de fragmentos a devolver (acotada por AI_RETRIEVAL_MAX_LIMIT).",
    )
    categoria: Optional[TemaBienestar] = Field(
        default=None,
        description="Filtro opcional por categoría temática.",
    )

    @field_validator("consulta")
    @classmethod
    def strip_and_validate_consulta(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("La consulta de búsqueda no puede estar vacía.")
        return cleaned


class RetrievedFragment(BaseModel):
    """Fragmento recuperado con trazabilidad completa del documento autorizado."""

    fragmento_id: int
    documento_id: int
    indice_fragmento: int
    titulo_documento: str
    fuente: str
    tipo_documento: str
    categoria: Optional[str] = None
    url_o_referencia: Optional[str] = None
    es_demostracion: bool = False
    licencia: Optional[str] = None
    fecha_documento: Optional[date] = None
    texto: str
    similitud: float = Field(..., ge=0.0, le=1.0)
    metadatos: Optional[Dict[str, Any]] = None


class SearchResponse(BaseModel):
    """Salida estructurada de recuperación semántica (RFDL-02)."""

    estado: EstadoRecuperacion
    consulta: str
    categoria_filtrada: Optional[str] = None
    evidencia_suficiente: bool
    total_resultados: int = Field(..., ge=0)
    umbral_similitud_aplicado: float = Field(..., ge=0.0, le=1.0)
    limite_aplicado: int = Field(..., ge=1)
    modelo_embeddings: str
    mensaje: Optional[str] = None
    resultados: List[RetrievedFragment] = Field(default_factory=list)


# ==========================================
# RFDL-03: Asistente conversacional fundamentado
# ==========================================
class ChatSourceCitation(BaseModel):
    """Fuente autorizada citada y verificada contra los fragmentos recuperados."""

    fragmento_id: int
    documento_id: int
    indice_fragmento: int
    titulo_documento: str
    fuente: str
    categoria: Optional[str] = None
    url_o_referencia: Optional[str] = None
    es_demostracion: bool = False
    licencia: Optional[str] = None
    fecha_documento: Optional[date] = None
    similitud: float = Field(..., ge=0.0, le=1.0)
    extracto: str


class ChatV1Request(BaseModel):
    """Entrada para el asistente conversacional fundamentado (RFDL-03)."""

    mensaje: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="Consulta o mensaje del estudiante.",
    )
    conversacion_id: Optional[int] = Field(
        default=None,
        ge=1,
        description="ID opcional de una conversación existente del estudiante.",
    )
    categoria: Optional[TemaBienestar] = Field(
        default=None,
        description="Filtro opcional de categoría para la recuperación semántica.",
    )
    limite_fuentes: Optional[int] = Field(
        default=None,
        ge=1,
        le=10,
        description="Cantidad máxima de fragmentos a recuperar para fundamentar la respuesta.",
    )

    @field_validator("mensaje")
    @classmethod
    def strip_and_validate_mensaje(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El mensaje no puede estar vacío.")
        return cleaned


class ChatV1Response(BaseModel):
    """Salida estructurada y trazable del asistente conversacional fundamentado (RFDL-03)."""

    conversacion_id: int
    mensaje_id: int
    estado: EstadoRespuestaChat
    es_diagnostico: bool = False
    aviso_alcance: str = (
        "Orientación educativa basada en documentos autorizados de bienestar universitario; "
        "no constituye diagnóstico clínico ni reemplaza atención profesional."
    )
    respuesta: str
    categorias_tematicas: List[TemaBienestar] = Field(default_factory=list)
    disciplinas: List[str] = Field(default_factory=list)
    requiere_apoyo_profesional: bool = False
    evidencia_suficiente: bool
    citas_validadas: bool
    fuentes: List[ChatSourceCitation] = Field(default_factory=list)
    modelo_llm: Optional[str] = None
    motivo_estado: Optional[str] = None


class ChatHistoryItem(BaseModel):
    """Mensaje persistido en una conversación con sus fuentes asociadas."""

    id: int
    emisor: str
    contenido: str
    disciplinas: List[str] = Field(default_factory=list)
    fuentes: List[Dict[str, Any]] = Field(default_factory=list)
    requiere_apoyo_profesional: bool = False
    fecha_creacion: Optional[datetime] = None


class ChatHistoryResponse(BaseModel):
    """Historial persistido de una conversación del estudiante."""

    conversacion_id: int
    estado: str
    total_mensajes: int = Field(..., ge=0)
    mensajes: List[ChatHistoryItem] = Field(default_factory=list)

class ProgresoSemanalSchema(BaseModel):
    labels: List[str]
    valores: List[int]


class AnalyticsSummaryResponse(BaseModel):
    total_consultas: int
    indice_bienestar_general: int
    alertas_activas: int
    distribucion_disciplinas: Dict[str, int]
    progreso_semanal: ProgresoSemanalSchema