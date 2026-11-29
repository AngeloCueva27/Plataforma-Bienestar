"""Router de exportación administrativa (INACTIVO — no registrado en app/main.py).

Se corrigen referencias rotas previas (require_roles -> requerir_roles,
RoleEnum.administrador -> RoleEnum.admin, r.fecha -> r.fecha_registro), pero el router
se mantiene desactivado intencionalmente hasta definir política de exportación institucional.
"""

import csv
import io

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.security import requerir_roles
from app.db.session import get_db
from app.models.bienestar import RegistroBienestar
from app.models.user import RoleEnum, User

router = APIRouter(prefix="/admin", tags=["Administración"])


@router.get("/exportar-csv")
def exportar_datos_csv(
    db: Session = Depends(get_db),
    _: User = Depends(requerir_roles([RoleEnum.admin])),
):
    registros = db.query(RegistroBienestar).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "ID",
            "Usuario_ID",
            "Fecha",
            "Horas_Sueño",
            "Nivel_Estrés",
            "Nivel_Ánimo",
            "Horas_Estudio",
            "Nivel_Concentración",
        ]
    )

    for r in registros:
        fecha_iso = r.fecha_registro.isoformat() if r.fecha_registro else ""
        writer.writerow(
            [
                r.id,
                r.usuario_id,
                fecha_iso,
                r.horas_sueno,
                r.nivel_estres,
                r.nivel_animo,
                r.horas_estudio,
                r.nivel_concentracion,
            ]
        )

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=reporte_bienestar.csv"},
    )