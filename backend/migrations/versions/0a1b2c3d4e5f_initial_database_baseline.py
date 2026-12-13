"""Initial database baseline

Revision ID: 0a1b2c3d4e5f
Revises:
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0a1b2c3d4e5f"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "reports",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "platform",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "url",
            sa.String(length=2048),
            nullable=False,
        ),
        sa.Column(
            "reason",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "description",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "source_type",
            sa.String(length=50),
            nullable=True,
            server_default="unknown",
        ),
        sa.Column(
            "source_channel",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "source_reference",
            sa.String(length=255),
            nullable=True,
        ),
        sa.Column(
            "detection_confidence",
            sa.Float(),
            nullable=True,
        ),
        sa.Column(
            "detection_signals",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "detection_source",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "detection_signal_score",
            sa.Integer(),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_reports_id",
        "reports",
        ["id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_reports_id",
        table_name="reports",
    )

    op.drop_table("reports")