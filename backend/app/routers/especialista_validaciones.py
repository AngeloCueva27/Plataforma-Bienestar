from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.ai_models import AlertaBienestar, RecomendacionIA, ValidacionEspecialista
from app.models.user import User
from app.schemas.validacion_especialista import ValidacionEspecialistaCreate

router = APIRouter(prefix="/api/especialista/validaciones", tags=["Panel Especialistas"])


ROLES_ESPECIALISTAS = {"especialista", "admin", "psicologo", "nutricionista", "educador"}


def _validar_rol_especialista(current_user: User) -> None:
    rol = (getattr(current_user, "rol", "") or "").strip().lower()
    if rol not in ROLES_ESPECIALISTAS:
        raise HTTPException(
            status_code=403,
            detail="Acceso restringido a especialistas y administradores.",
        )


@router.get("/casos-pendientes")
def obtener_casos_anonimos(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Obtiene alertas críticas y recomendaciones pendientes de forma anónima para revisión."""
    _validar_rol_especialista(current_user)

    validaciones = db.query(
        ValidacionEspecialista.alerta_id,
        ValidacionEspecialista.recomendacion_id,
    ).all()
    alertas_validadas = {v.alerta_id for v in validaciones if v.alerta_id is not None}
    recs_validadas = {v.recomendacion_id for v in validaciones if v.recomendacion_id is not None}

    alertas = (
        db.query(AlertaBienestar)
        .order_by(AlertaBienestar.fecha_creacion.desc())
        .limit(20)
        .all()
    )
    recomendaciones = (
        db.query(RecomendacionIA)
        .order_by(RecomendacionIA.fecha_creacion.desc())
        .limit(20)
        .all()
    )

    casos = []

    for alerta in alertas:
        if alerta.id in alertas_validadas:
            continue
        casos.append(
            {
                "codigo_anonimo": f"EST-ANON-{alerta.usuario_id}",
                "tipo": "Alerta Crítica IA" if alerta.requiere_apoyo_profesional else "Alerta IA",
                "entidad": "alerta",
                "nivel": alerta.nivel,
                "categoria": alerta.tipo,
                "disciplinas": alerta.disciplinas,
                "contenido_ia": f"{alerta.titulo}\n{alerta.descripcion}\n\nOrientación IA: {alerta.recomendacion}",
                "id_referencia": alerta.id,
            }
        )

    for rec in recomendaciones:
        if rec.id in recs_validadas:
            continue
        casos.append(
            {
                "codigo_anonimo": f"EST-ANON-{rec.usuario_id}",
                "tipo": "Recomendación IA",
                "entidad": "recomendacion",
                "nivel": "medio",
                "categoria": rec.categoria,
                "disciplinas": rec.disciplinas,
                "contenido_ia": rec.contenido,
                "id_referencia": rec.id,
            }
        )

    return casos


@router.post("/")
def registrar_validacion(
    payload: ValidacionEspecialistaCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Guarda la aprobación o corrección del especialista y marca la alerta como atendida."""
    _validar_rol_especialista(current_user)

    nueva_validacion = ValidacionEspecialista(
        especialista_id=current_user.id,
        recomendacion_id=payload.recomendacion_id,
        alerta_id=payload.alerta_id,
        estado=payload.estado,
        observacion=payload.observacion,
    )
    db.add(nueva_validacion)

    if payload.alerta_id is not None:
        alerta = (
            db.query(AlertaBienestar)
            .filter(AlertaBienestar.id == payload.alerta_id)
            .first()
        )
        if alerta is not None:
            alerta.leida = True

    db.commit()
    return {"mensaje": "Validación registrada correctamente."}