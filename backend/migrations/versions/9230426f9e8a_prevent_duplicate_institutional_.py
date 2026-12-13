"""prevent duplicate institutional referrals

Revision ID: 9230426f9e8a
Revises: 1981a6203199
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9230426f9e8a"
down_revision: Union[str, Sequence[str], None] = "1981a6203199"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_active_institution_referral",
        "report_actions",
        [
            "report_id",
            "recipient_reviewer_id",
        ],
        unique=True,
        sqlite_where=sa.text(
            "action_type = 'institution_referral' "
            "AND status != 'cancelled'"
        ),
        postgresql_where=sa.text(
            "action_type = 'institution_referral' "
            "AND status != 'cancelled'"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_active_institution_referral",
        table_name="report_actions",
    )