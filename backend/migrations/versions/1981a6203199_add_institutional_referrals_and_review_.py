
"""add institutional referrals and review history

Revision ID: 1981a6203199
Revises: cb5bbfb3f969
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "1981a6203199"
down_revision: Union[str, Sequence[str], None] = "cb5bbfb3f969"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("report_actions") as batch_op:
        batch_op.add_column(
            sa.Column(
                "recipient_reviewer_id",
                sa.Integer(),
                nullable=True,
            )
        )

        batch_op.add_column(
            sa.Column(
                "institution_review_status",
                sa.String(length=30),
                nullable=True,
            )
        )

        batch_op.add_column(
            sa.Column(
                "institution_review_notes",
                sa.Text(),
                nullable=True,
            )
        )

        batch_op.add_column(
            sa.Column(
                "institution_reviewed_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )

        batch_op.create_foreign_key(
            "fk_report_actions_recipient_reviewer_id",
            "reviewers",
            ["recipient_reviewer_id"],
            ["id"],
        )

        batch_op.create_index(
            "ix_report_actions_recipient_reviewer_id",
            ["recipient_reviewer_id"],
            unique=False,
        )

    op.create_table(
        "institution_review_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "report_action_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "reviewer_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "previous_status",
            sa.String(length=30),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            sa.String(length=30),
            nullable=False,
        ),
        sa.Column(
            "notes",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["report_action_id"],
            ["report_actions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["reviewers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_institution_review_history_id",
        "institution_review_history",
        ["id"],
        unique=False,
    )

    op.create_index(
        "ix_institution_review_history_report_action_id",
        "institution_review_history",
        ["report_action_id"],
        unique=False,
    )

    op.create_index(
        "ix_institution_review_history_reviewer_id",
        "institution_review_history",
        ["reviewer_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_institution_review_history_reviewer_id",
        table_name="institution_review_history",
    )

    op.drop_index(
        "ix_institution_review_history_report_action_id",
        table_name="institution_review_history",
    )

    op.drop_index(
        "ix_institution_review_history_id",
        table_name="institution_review_history",
    )

    op.drop_table("institution_review_history")

    with op.batch_alter_table("report_actions") as batch_op:
        batch_op.drop_index(
            "ix_report_actions_recipient_reviewer_id"
        )

        batch_op.drop_constraint(
            "fk_report_actions_recipient_reviewer_id",
            type_="foreignkey",
        )

        batch_op.drop_column("institution_reviewed_at")
        batch_op.drop_column("institution_review_notes")
        batch_op.drop_column("institution_review_status")
        batch_op.drop_column("recipient_reviewer_id")
