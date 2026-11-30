from datetime import date, datetime, time, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.bienestar import RegistroBienestar
from app.models.user import User

router = APIRouter(tags=["estadisticas"])


@router.get("/estadisticas")
def obtener_estadisticas(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    registros = (
        db.query(RegistroBienestar)
        .filter(RegistroBienestar.usuario_id == current_user.id)
        .all()
    )

    total = len(registros)
    if total == 0:
        return {
            "promedio_sueno": 0,
            "promedio_estres": 0,
            "promedio_estudio": 0,
            "total_registros": 0,
        }

    suma_sueno = sum(r.horas_sueno for r in registros if r.horas_sueno is not None)
    suma_estres = sum(r.nivel_estres for r in registros if r.nivel_estres is not None)
    suma_estudio = sum(r.horas_estudio for r in registros if r.horas_estudio is not None)

    return {
        "promedio_sueno": round(suma_sueno / total, 1),
        "promedio_estres": round(suma_estres / total, 1),
        "promedio_estudio": round(suma_estudio / total, 1),
        "total_registros": total,
    }


@router.get("/estadisticas/semanal")
def obtener_promedios_semanales(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Devuelve los promedios semanales de bienestar del usuario."""
    hace_7_dias = datetime.combine(date.today() - timedelta(days=7), time.min)
    registros = (
        db.query(RegistroBienestar)
        .filter(
            RegistroBienestar.usuario_id == current_user.id,
            RegistroBienestar.fecha_registro >= hace_7_dias,
        )
        .all()
    )

    total = len(registros)
    if total == 0:
        return {
            "promedio_horas_sueno": 0.0,
            "promedio_sueno": 0.0,
            "promedio_estres": 0.0,
            "promedio_animo": 0.0,
            "promedio_estudio": 0.0,
            "total_registros": 0,
        }

    prom_sueno = round(sum(r.horas_sueno for r in registros if r.horas_sueno is not None) / total, 1)
    prom_estres = round(sum(r.nivel_estres for r in registros if r.nivel_estres is not None) / total, 1)
    prom_animo = round(sum(r.nivel_animo for r in registros if r.nivel_animo is not None) / total, 1)
    prom_estudio = round(sum(r.horas_estudio for r in registros if r.horas_estudio is not None) / total, 1)

    return {
        "promedio_horas_sueno": prom_sueno,
        "promedio_sueno": prom_sueno,
        "promedio_estres": prom_estres,
        "promedio_animo": prom_animo,
        "promedio_estudio": prom_estudio,
        "total_registros": total,
    }


@router.get("/estadisticas/historico")
def obtener_historico(
    dias: int = Query(7, description="Número de días hacia atrás"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Devuelve el histórico de registros de bienestar filtrado por días."""
    limite_fecha = datetime.combine(date.today() - timedelta(days=dias), time.min)
    registros = (
        db.query(RegistroBienestar)
        .filter(
            RegistroBienestar.usuario_id == current_user.id,
            RegistroBienestar.fecha_registro >= limite_fecha,
        )
        .order_by(RegistroBienestar.fecha_registro.asc())
        .all()
    )

    items = [
        {
            "fecha": r.fecha_registro.date().isoformat() if r.fecha_registro else None,
            "horas_sueno": r.horas_sueno,
            "nivel_estres": r.nivel_estres,
            "nivel_animo": r.nivel_animo,
            "horas_estudio": r.horas_estudio,
            "minutos_actividad_fisica": r.minutos_actividad_fisica,
        }
        for r in registros
    ]

    return {"dias": items, "total": len(items)}