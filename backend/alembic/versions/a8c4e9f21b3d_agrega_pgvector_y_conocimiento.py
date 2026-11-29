"""agrega_pgvector_y_conocimiento

Revision ID: a8c4e9f21b3d
Revises: 5d7b898a1dbb
Create Date: 2026-11-27 16:45:00.000000

"""
import os
from typing import Sequence, Union

from alembic import op
from pgvector.sqlalchemy import Vector
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a8c4e9f21b3d"
down_revision: Union[str, Sequence[str], None] = "5d7b898a1dbb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EMBEDDING_DIMENSION = int(os.getenv("AI_EMBEDDING_DIMENSION", "384"))


def upgrade() -> None:
    """Habilita pgvector, crea tablas de documentos/fragmentos y agrega fuentes en mensajes_chat."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "documentos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("titulo", sa.String(length=255), nullable=False),
        sa.Column("fuente", sa.String(length=255), nullable=False),
        sa.Column(
            "tipo_documento",
            sa.String(length=50),
            nullable=False,
            server_default="guia",
        ),
        sa.Column("categoria", sa.String(length=50), nullable=True),
        sa.Column("url_o_referencia", sa.String(length=500), nullable=True),
        sa.Column("hash_contenido", sa.String(length=64), nullable=False),
        sa.Column(
            "autorizado",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "metadatos",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "fecha_creacion",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.Column(
            "fecha_actualizacion",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_documentos_id"), "documentos", ["id"], unique=False)
    op.create_index(
        op.f("ix_documentos_categoria"), "documentos", ["categoria"], unique=False
    )
    op.create_index(
        op.f("ix_documentos_hash_contenido"),
        "documentos",
        ["hash_contenido"],
        unique=True,
    )

    op.create_table(
        "fragmentos_documento",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("documento_id", sa.Integer(), nullable=False),
        sa.Column("indice_fragmento", sa.Integer(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("hash_fragmento", sa.String(length=64), nullable=False),
        sa.Column(
            "metadatos",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("embedding", Vector(EMBEDDING_DIMENSION), nullable=False),
        sa.Column(
            "fecha_creacion",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["documento_id"],
            ["documentos.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "documento_id",
            "indice_fragmento",
            name="uq_fragmentos_documento_doc_indice",
        ),
    )
    op.create_index(
        op.f("ix_fragmentos_documento_id"),
        "fragmentos_documento",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_fragmentos_documento_documento_id"),
        "fragmentos_documento",
        ["documento_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_fragmentos_documento_hash_fragmento"),
        "fragmentos_documento",
        ["hash_fragmento"],
        unique=False,
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_fragmentos_documento_embedding_hnsw "
        "ON fragmentos_documento USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )

    op.add_column(
        "mensajes_chat",
        sa.Column(
            "fuentes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Revierte las tablas de conocimiento y la columna fuentes (mantiene la extensión vector)."""
    op.drop_column("mensajes_chat", "fuentes")

    op.execute("DROP INDEX IF EXISTS ix_fragmentos_documento_embedding_hnsw")
    op.drop_index(
        op.f("ix_fragmentos_documento_hash_fragmento"),
        table_name="fragmentos_documento",
    )
    op.drop_index(
        op.f("ix_fragmentos_documento_documento_id"),
        table_name="fragmentos_documento",
    )
    op.drop_index(
        op.f("ix_fragmentos_documento_id"),
        table_name="fragmentos_documento",
    )
    op.drop_table("fragmentos_documento")

    op.drop_index(op.f("ix_documentos_hash_contenido"), table_name="documentos")
    op.drop_index(op.f("ix_documentos_categoria"), table_name="documentos")
    op.drop_index(op.f("ix_documentos_id"), table_name="documentos")
    op.drop_table("documentos")