"""Router /api/v1/ai para los requerimientos inteligentes RFDL-01, RFDL-02 y RFDL-03."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.ai_models import ConversacionChat, MensajeChat
from app.models.user import User
from app.schemas.ai_v1_schemas import (
    AIErrorResponse,
    AnalyticsSummaryResponse,
    ChatHistoryResponse,
    ChatV1Request,
    ChatV1Response,
    ClassifyRequest,
    ClassifyResponse,
    SearchRequest,
    SearchResponse,
)
from app.services.classification_service import (
    ClassificationService,
    get_classification_service,
)
from app.services.grounded_chat_service import (
    GroundedChatService,
    get_grounded_chat_service,
)
from app.services.retrieval_service import (
    RetrievalService,
    get_retrieval_service,
)
from app.services.safety_service import SafetyService

settings = get_settings()

router = APIRouter(
    prefix="/api/v1/ai",
    tags=["IA v1 - RFDL"],
)


@router.get("/analytics/summary", response_model=AnalyticsSummaryResponse)
def get_analytics_summary(
    dias: int | None = Query(default=None, ge=1, le=365, description="Filtrar últimos N días"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Calcula métricas transdisciplinarias individuales (estudiante) o institucionales (especialista/admin)."""
    rol_usuario = getattr(current_user, "rol", "estudiante") or "estudiante"

    query = (
        db.query(MensajeChat)
        .join(ConversacionChat, MensajeChat.conversacion_id == ConversacionChat.id)
        .filter(MensajeChat.emisor == "asistente")
    )

    if rol_usuario == "estudiante":
        query = query.filter(ConversacionChat.usuario_id == current_user.id)

    if isinstance(dias, int):
        fecha_limite = datetime.utcnow() - timedelta(days=dias)
        query = query.filter(MensajeChat.fecha_creacion >= fecha_limite)

    mensajes_asistente = query.order_by(MensajeChat.fecha_creacion.asc()).all()

    total_consultas = len(mensajes_asistente)
    alertas_activas = sum(1 for m in mensajes_asistente if m.requiere_apoyo_profesional)

    # Distribución por disciplinas transdisciplinarias
    distribucion = {
        "Salud Física y Nutrición": 0,
        "Psicología": 0,
        "Ciencias de la Educación": 0,
    }
    for msg in mensajes_asistente:
        for disc in (msg.disciplinas or []):
            if disc in distribucion:
                distribucion[disc] += 1

    # Índice de bienestar base (penaliza alertas activas, acotado entre 40 y 100)
    if total_consultas == 0:
        indice_general = 80
    else:
        ratio_alertas = alertas_activas / total_consultas
        indice_general = max(40, min(100, int(round(90 - (ratio_alertas * 45)))))

    # Evolución de las últimas 4 semanas
    ahora = datetime.utcnow()
    labels = ["Sem 1", "Sem 2", "Sem 3", "Sem 4"]
    valores = []
    for i in range(4):
        inicio = ahora - timedelta(days=7 * (4 - i))
        fin = ahora - timedelta(days=7 * (3 - i))
        msgs_semana = [
            m for m in mensajes_asistente
            if m.fecha_creacion and inicio <= m.fecha_creacion.replace(tzinfo=None) < fin
        ]
        if not msgs_semana:
            valores.append(indice_general)
        else:
            alertas_sem = sum(1 for m in msgs_semana if m.requiere_apoyo_profesional)
            puntaje = max(40, min(100, int(round(90 - (alertas_sem / len(msgs_semana)) * 45))))
            valores.append(puntaje)

    return AnalyticsSummaryResponse(
        total_consultas=total_consultas,
        indice_bienestar_general=indice_general,
        alertas_activas=alertas_activas,
        distribucion_disciplinas=distribucion,
        progreso_semanal={"labels": labels, "valores": valores},
    )


@router.post(
    "/classify",
    response_model=ClassifyResponse,
    responses={
        401: {"description": "No autenticado"},
        422: {"model": AIErrorResponse, "description": "Entrada inválida"},
        429: {"description": "Límite de peticiones excedido"},
        503: {"model": AIErrorResponse, "description": "Modelo no disponible"},
    },
    summary="Clasificación temática de consultas (RFDL-01)",
    description=(
        "Clasifica temáticamente una consulta estudiantil en una o más categorías "
        "(bienestar_fisico, bienestar_emocional, bienestar_academico, otro) sin fines diagnósticos."
    ),
)
@limiter.limit(settings.AI_RATE_LIMIT_CLASSIFY)
async def classify_query(
    request: Request,
    payload: ClassifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    classifier: ClassificationService = Depends(get_classification_service),
) -> ClassifyResponse:
    """Clasifica una consulta sin bloquear el event loop de FastAPI."""
    _ = request  # Requerido por slowapi para aplicar límites de tasa.
    result = await classifier.classify_async(payload.texto, allow_fallback=True)

    estado_auditoria = "respaldo" if result.get("respaldo_activo") else "exitoso"
    await run_in_threadpool(
        SafetyService.registrar_auditoria,
        db=db,
        usuario_id=current_user.id,
        modulo="clasificacion",
        accion="rfdl_01_classify",
        estado=estado_auditoria,
    )

    return ClassifyResponse(**result)


@router.post(
    "/search",
    response_model=SearchResponse,
    responses={
        401: {"description": "No autenticado"},
        422: {"model": AIErrorResponse, "description": "Parámetros de búsqueda inválidos"},
        429: {"description": "Límite de peticiones excedido"},
        503: {"model": AIErrorResponse, "description": "Servicio de embeddings o BD no disponible"},
        504: {"model": AIErrorResponse, "description": "Tiempo de inferencia excedido"},
    },
    summary="Búsqueda semántica sobre documentos autorizados (RFDL-02)",
    description=(
        "Recupera fragmentos relevantes de documentos autorizados y activos en pgvector "
        "usando similitud coseno. Si ningún fragmento supera el umbral mínimo, devuelve "
        "estado='sin_informacion_suficiente'."
    ),
)
@limiter.limit(settings.AI_RATE_LIMIT_SEARCH)
async def search_knowledge(
    request: Request,
    payload: SearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    retrieval: RetrievalService = Depends(get_retrieval_service),
) -> SearchResponse:
    """Ejecuta recuperación semántica sin bloquear el event loop durante el embedding ni la BD."""
    _ = request  # Requerido por slowapi para aplicar límites de tasa.
    categoria_val = payload.categoria.value if payload.categoria else None
    result = await retrieval.search_async(
        db=db,
        query=payload.consulta,
        limit=payload.limite,
        categoria=categoria_val,
    )

    estado_auditoria = "exitoso" if result.get("evidencia_suficiente") else "sin_evidencia"
    await run_in_threadpool(
        SafetyService.registrar_auditoria,
        db=db,
        usuario_id=current_user.id,
        modulo="busqueda",
        accion="rfdl_02_search",
        estado=estado_auditoria,
    )

    return SearchResponse(**result)


@router.post(
    "/chat",
    response_model=ChatV1Response,
    responses={
        401: {"description": "No autenticado"},
        404: {"model": AIErrorResponse, "description": "Conversación no encontrada"},
        422: {"model": AIErrorResponse, "description": "Entrada inválida"},
        429: {"description": "Límite de peticiones excedido"},
        503: {"model": AIErrorResponse, "description": "Dependencia no disponible"},
    },
    summary="Asistente conversacional fundamentado con citas (RFDL-03)",
    description=(
        "Orquesta validaciones de seguridad, clasificación temática (RFDL-01), recuperación "
        "semántica sobre documentos autorizados (RFDL-02), generación condicionada con Groq, "
        "verificación de citas y persistencia en conversaciones_chat y mensajes_chat."
    ),
)
@limiter.limit(settings.AI_RATE_LIMIT_CHAT)
async def grounded_chat(
    request: Request,
    payload: ChatV1Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    chat_service: GroundedChatService = Depends(get_grounded_chat_service),
) -> ChatV1Response:
    """Procesa un turno conversacional fundamentado en evidencia autorizada."""
    _ = request  # Requerido por slowapi para aplicar límites de tasa.
    categoria_val = payload.categoria.value if payload.categoria else None
    result = await chat_service.process_message(
        db=db,
        user_id=current_user.id,
        message=payload.mensaje,
        conversation_id=payload.conversacion_id,
        categoria=categoria_val,
        limite_fuentes=payload.limite_fuentes,
    )

    estado_chat = str(result.get("estado", "error"))
    audit_map = {
        "fundamentada": "exitoso",
        "sin_informacion_suficiente": "sin_evidencia",
        "bloqueada_seguridad": "bloqueada",
        "servicio_no_disponible": "error",
    }
    await run_in_threadpool(
        SafetyService.registrar_auditoria,
        db=db,
        usuario_id=current_user.id,
        modulo="chatbot",
        accion="rfdl_03_chat",
        estado=audit_map.get(estado_chat, "error"),
    )

    return ChatV1Response(**result)


@router.get(
    "/chat/{conversacion_id}/history",
    response_model=ChatHistoryResponse,
    responses={
        401: {"description": "No autenticado"},
        404: {"model": AIErrorResponse, "description": "Conversación no encontrada"},
    },
    summary="Historial persistido de conversación fundamentada (RFDL-03)",
)
def get_grounded_chat_history(
    conversacion_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    chat_service: GroundedChatService = Depends(get_grounded_chat_service),
) -> ChatHistoryResponse:
    """Retorna los mensajes y fuentes persistidos de una conversación del usuario autenticado."""
    result = chat_service.get_conversation_history(
        db=db,
        user_id=current_user.id,
        conversation_id=conversacion_id,
    )
    return ChatHistoryResponse(**result)