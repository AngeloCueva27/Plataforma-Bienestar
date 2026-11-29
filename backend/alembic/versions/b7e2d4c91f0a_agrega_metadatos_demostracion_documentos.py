"""agrega licencia, fecha_documento y es_demostracion a documentos

Revision ID: b7e2d4c91f0a
Revises: a8c4e9f21b3d
Create Date: 2026-11-29 18:30:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e2d4c91f0a"
down_revision: Union[str, Sequence[str], None] = "a8c4e9f21b3d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Agrega campos de trazabilidad documental y rotulación de demostración."""
    op.add_column(
        "documentos",
        sa.Column("licencia", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "documentos",
        sa.Column("fecha_documento", sa.Date(), nullable=True),
    )
    op.add_column(
        "documentos",
        sa.Column(
            "es_demostracion",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    """Revierte las columnas agregadas a documentos."""
    op.drop_column("documentos", "es_demostracion")
    op.drop_column("documentos", "fecha_documento")
    op.drop_column("documentos", "licencia")