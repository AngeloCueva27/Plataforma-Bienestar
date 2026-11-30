from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.bienestar import RegistroBienestar
from app.models.user import User
from app.schemas.bienestar import RegistroBienestarCreate, RegistroBienestarResponse

router = APIRouter(prefix="/bienestar", tags=["bienestar"])


@router.post("/registrar", response_model=RegistroBienestarResponse, status_code=status.HTTP_201_CREATED)
def crear_registro(
    registro: RegistroBienestarCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    datos = {
        "usuario_id": current_user.id,
        # A. Físico y Nutricional
        "horas_sueno": registro.horas_sueno,
        "comidas_realizadas": registro.comidas_realizadas,
        "vasos_agua": registro.vasos_agua,
        "actividad_fisica": registro.actividad_fisica,
        "minutos_actividad_fisica": registro.minutos_actividad_fisica,
        "nivel_energia": registro.nivel_energia,
        # B. Emocional
        "estado_animo": registro.estado_animo,
        "nivel_animo": registro.nivel_animo,
        "nivel_estres": registro.nivel_estres,
        "emociones_predominantes": registro.emociones_predominantes,
        "notas": registro.notas,
        # C. Académico
        "horas_estudio": registro.horas_estudio,
        "nivel_concentracion": registro.nivel_concentracion,
        "rendimiento_percibido": registro.rendimiento_percibido,
        "pausas_estudio": registro.pausas_estudio,
    }
    if registro.fecha is not None:
        datos["fecha_registro"] = registro.fecha

    nuevo_registro = RegistroBienestar(**datos)
    db.add(nuevo_registro)
    db.commit()
    db.refresh(nuevo_registro)
    return nuevo_registro


@router.get("/historial", response_model=List[RegistroBienestarResponse])
def obtener_historial(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    registros = (
        db.query(RegistroBienestar)
        .filter(RegistroBienestar.usuario_id == current_user.id)
        .order_by(RegistroBienestar.fecha_registro.desc())
        .all()
    )
    return registros