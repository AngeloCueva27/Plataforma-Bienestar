from datetime import date, datetime, time
from typing import Any, Optional, Union
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


class RegistroBienestarCreate(BaseModel):
    fecha: Optional[Union[datetime, date]] = None

    horas_sueno: float = Field(
        validation_alias=AliasChoices("horas_sueno", "horasSueno"),
        ge=0.0,
    )
    comidas_realizadas: Optional[int] = Field(
        validation_alias=AliasChoices("comidas_realizadas", "comidasRealizadas"),
        ge=0,
        le=10,
        default=3,
    )
    vasos_agua: Optional[int] = Field(
        validation_alias=AliasChoices("vasos_agua", "vasosAgua"),
        ge=0,
        le=20,
        default=0,
    )
    actividad_fisica: Optional[str] = Field(
        validation_alias=AliasChoices("actividad_fisica", "actividadFisica", "actividad_fisica_tipo"),
        default="Ninguna",
    )
    minutos_actividad_fisica: Optional[int] = Field(
        validation_alias=AliasChoices(
            "minutos_actividad_fisica",
            "minutosActividadFisica",
            "actividad_fisica_minutos",
        ),
        ge=0,
        default=0,
    )
    nivel_energia: Optional[int] = Field(
        validation_alias=AliasChoices("nivel_energia", "nivelEnergia"),
        ge=1,
        le=10,
        default=5,
    )

    estado_animo: Optional[str] = Field(
        validation_alias=AliasChoices("estado_animo", "estadoAnimo", "emociones"),
        default="Neutral",
    )
    nivel_animo: Optional[int] = Field(
        validation_alias=AliasChoices("nivel_animo", "nivelAnimo"),
        ge=1,
        le=10,
        default=5,
    )
    nivel_estres: int = Field(
        validation_alias=AliasChoices("nivel_estres", "nivelEstres"),
        ge=1,
        le=10,
    )
    emociones_predominantes: Optional[str] = Field(
        validation_alias=AliasChoices(
            "emociones_predominantes",
            "emocionesPredominantes",
            "emociones",
        ),
        default=None,
    )
    notas: Optional[str] = Field(None, max_length=300)

    horas_estudio: float = Field(
        validation_alias=AliasChoices("horas_estudio", "horasEstudio"),
        ge=0.0,
        default=0.0,
    )
    nivel_concentracion: Optional[int] = Field(
        validation_alias=AliasChoices("nivel_concentracion", "nivelConcentracion"),
        ge=1,
        le=10,
        default=5,
    )
    rendimiento_percibido: Optional[int] = Field(
        validation_alias=AliasChoices("rendimiento_percibido", "rendimientoPercibido"),
        ge=1,
        le=10,
        default=5,
    )
    pausas_estudio: Optional[bool] = Field(
        validation_alias=AliasChoices("pausas_estudio", "pausasEstudio"),
        default=False,
    )

    @field_validator("actividad_fisica", mode="before")
    @classmethod
    def coerce_actividad_fisica(cls, v: Any) -> str:
        if isinstance(v, bool):
            return "Sí" if v else "Ninguna"
        if v is None:
            return "Ninguna"
        return str(v)

    @field_validator("fecha", mode="before")
    @classmethod
    def parse_fecha(cls, v: Any) -> Optional[datetime]:
        if v is None:
            return None
        if isinstance(v, datetime):
            return v
        if isinstance(v, date):
            return datetime.combine(v, time.min)
        if isinstance(v, str):
            try:
                return datetime.fromisoformat(v)
            except ValueError:
                return datetime.combine(date.fromisoformat(v), time.min)
        return v

    model_config = ConfigDict(populate_by_name=True)


class RegistroBienestarResponse(BaseModel):
    id: int
    usuario_id: int
    fecha: datetime = Field(validation_alias="fecha_registro")

    horas_sueno: float
    actividad_fisica: str
    nivel_estres: int
    estado_animo: str

    comidas_realizadas: Optional[int] = 3
    vasos_agua: Optional[int] = 0
    minutos_actividad_fisica: Optional[int] = 0
    nivel_energia: Optional[int] = 5
    nivel_animo: Optional[int] = 5
    nivel_concentracion: Optional[int] = 5
    rendimiento_percibido: Optional[int] = 5
    pausas_estudio: Optional[bool] = False

    emociones: str = Field(validation_alias="estado_animo")
    horas_estudio: Optional[float] = 0.0
    notas: Optional[str] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)