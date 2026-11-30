import os

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.base import Base

EMBEDDING_DIMENSION = int(os.getenv("AI_EMBEDDING_DIMENSION", "384"))
JSONType = JSON().with_variant(JSONB(), "postgresql")


class RecomendacionIA(Base):
    __tablename__ = "recomendaciones_ia"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    categoria = Column(String(50), nullable=False)  # ej: integral, bienestar_fisico
    prioridad = Column(String(20), nullable=False)  # baja, media, alta
    titulo = Column(String(150), nullable=False)
    contenido = Column(Text, nullable=False)
    disciplinas = Column(JSONType, nullable=False)  # ej: ["Psicología", "Nutrición"]
    disclaimer = Column(Text, nullable=False)
    estado = Column(String(20), default="activa")
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())


class FeedbackRecomendacion(Base):
    __tablename__ = "feedback_recomendaciones"
    id = Column(Integer, primary_key=True, index=True)
    recomendacion_id = Column(Integer, ForeignKey("recomendaciones_ia.id"), nullable=False)
    usuario_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    tipo_feedback = Column(String(50), nullable=False)  # util, no_util, reporte
    comentario = Column(Text, nullable=True)
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())


class ConversacionChat(Base):
    __tablename__ = "conversaciones_chat"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    titulo = Column(String(150), nullable=True)
    estado = Column(String(20), default="activa")
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())


class MensajeChat(Base):
    __tablename__ = "mensajes_chat"
    id = Column(Integer, primary_key=True, index=True)
    conversacion_id = Column(Integer, ForeignKey("conversaciones_chat.id"), nullable=False)
    emisor = Column(String(20), nullable=False)  # usuario, asistente, sistema
    contenido = Column(Text, nullable=False)
    disciplinas = Column(JSONType, nullable=True)
    fuentes = Column(JSONType, nullable=True)
    requiere_apoyo_profesional = Column(Boolean, default=False)
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())


class AlertaBienestar(Base):
    __tablename__ = "alertas_bienestar"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    tipo = Column(String(50), nullable=False)
    nivel = Column(String(20), nullable=False)  # bajo, medio, alto
    regla_activada = Column(String(100), nullable=False)
    titulo = Column(String(150), nullable=False)
    descripcion = Column(Text, nullable=False)
    recomendacion = Column(Text, nullable=False)
    disciplinas = Column(JSONType, nullable=False)
    requiere_apoyo_profesional = Column(Boolean, default=False)
    leida = Column(Boolean, default=False)
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())


class AuditoriaIA(Base):
    __tablename__ = "auditoria_ia"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    modulo = Column(String(50), nullable=False)  # chatbot, recomendaciones, alertas, clasificacion, busqueda
    accion = Column(String(100), nullable=False)
    estado = Column(String(20), nullable=False)  # exitoso, error
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())


class ValidacionEspecialista(Base):
    __tablename__ = "validaciones_especialista"
    id = Column(Integer, primary_key=True, index=True)
    especialista_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recomendacion_id = Column(Integer, ForeignKey("recomendaciones_ia.id"), nullable=True)
    alerta_id = Column(Integer, ForeignKey("alertas_bienestar.id"), nullable=True)
    estado = Column(String(50), nullable=False)  # aprobada, correccion_solicitada
    observacion = Column(Text, nullable=True)
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())


class Documento(Base):
    """Documento autorizado de bienestar universitario para recuperación semántica (RFDL-02)."""

    __tablename__ = "documentos"

    id = Column(Integer, primary_key=True, index=True)
    titulo = Column(String(255), nullable=False)
    fuente = Column(String(255), nullable=False)
    tipo_documento = Column(String(50), nullable=False, default="guia")
    categoria = Column(String(50), nullable=True, index=True)
    url_o_referencia = Column(String(500), nullable=True)
    hash_contenido = Column(String(64), nullable=False, unique=True, index=True)
    autorizado = Column(Boolean, nullable=False, default=True)
    activo = Column(Boolean, nullable=False, default=True)
    licencia = Column(String(150), nullable=True)
    fecha_documento = Column(Date, nullable=True)
    es_demostracion = Column(Boolean, nullable=False, default=False)
    metadatos = Column(JSONType, nullable=True)
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())
    fecha_actualizacion = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    fragmentos = relationship(
        "FragmentoDocumento",
        back_populates="documento",
        cascade="all, delete-orphan",
    )


class FragmentoDocumento(Base):
    """Fragmento segmentado y vectorizado de un documento autorizado (RFDL-02)."""

    __tablename__ = "fragmentos_documento"
    __table_args__ = (
        UniqueConstraint(
            "documento_id",
            "indice_fragmento",
            name="uq_fragmentos_documento_doc_indice",
        ),
        Index(
            "ix_fragmentos_documento_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    documento_id = Column(
        Integer,
        ForeignKey("documentos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    indice_fragmento = Column(Integer, nullable=False)
    texto = Column(Text, nullable=False)
    hash_fragmento = Column(String(64), nullable=False, index=True)
    metadatos = Column(JSONType, nullable=True)
    embedding = Column(Vector(EMBEDDING_DIMENSION), nullable=False)
    fecha_creacion = Column(DateTime(timezone=True), server_default=func.now())

    documento = relationship("Documento", back_populates="fragmentos")