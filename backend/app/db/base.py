# app/db/base.py
from sqlalchemy.orm import declarative_base

Base = declarative_base()

# Importar todos los modelos para registrar sus relaciones en SQLAlchemy y Alembic
from app.models.user import User  # noqa: E402, F401
from app.models.bienestar import RegistroBienestar  # noqa: E402, F401
from app.models.meta import MetaBienestar  # noqa: E402, F401
from app.models.ai_models import (  # noqa: E402, F401
    AlertaBienestar,
    AuditoriaIA,
    ConversacionChat,
    Documento,
    FeedbackRecomendacion,
    FragmentoDocumento,
    MensajeChat,
    RecomendacionIA,
    ValidacionEspecialista,
)