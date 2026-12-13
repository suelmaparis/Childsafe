"""Reconcile legacy database schema

Revision ID: cd50475ec5a8
Revises: 9230426f9e8a
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cd50475ec5a8"
down_revision: Union[str, Sequence[str], None] = "9230426f9e8a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    tables = set(inspector.get_table_names())

    # -----------------------------------------
    # Validate existing reviewer assignments
    # -----------------------------------------

    report_columns = {
        column["name"]
        for column in inspector.get_columns("reports")
    }

    if "assigned_reviewer_id" in report_columns:
        invalid_assignments = bind.execute(
            sa.text("""
                SELECT COUNT(*)
                FROM reports AS r
                LEFT JOIN reviewers AS rv
                    ON r.assigned_reviewer_id = rv.id
                WHERE r.assigned_reviewer_id IS NOT NULL
                  AND rv.id IS NULL
            """)
        ).scalar()

        if invalid_assignments:
            raise RuntimeError(
                "Invalid reviewer assignments detected."
            )

    # -----------------------------------------
    # Monitoring runs
    # -----------------------------------------

    if "monitoring_runs" not in tables:
        op.create_table(
            "monitoring_runs",
            sa.Column(
                "id", sa.Integer(), nullable=False
            ),
            sa.Column(
                "platform", sa.String(50), nullable=False
            ),
            sa.Column(
                "source_channel", sa.String(100), nullable=False
            ),
            sa.Column(
                "status", sa.String(30), nullable=False
            ),
            sa.Column(
                "candidates_found", sa.Integer(), nullable=False
            ),
            sa.Column(
                "reports_created", sa.Integer(), nullable=False
            ),
            sa.Column(
                "duplicates_skipped", sa.Integer(), nullable=False
            ),
            sa.Column(
                "errors_count", sa.Integer(), nullable=False
            ),
            sa.Column(
                "error_message", sa.Text(), nullable=True
            ),
            sa.Column(
                "started_at",
                sa.DateTime(timezone=True),
                nullable=False,
            ),
            sa.Column(
                "finished_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
            sa.Column(
                "candidates_relevant",
                sa.Integer(),
                nullable=True,
                server_default=sa.text("0"),
            ),
            sa.Column(
                "candidates_ignored",
                sa.Integer(),
                nullable=True,
                server_default=sa.text("0"),
            ),
            sa.PrimaryKeyConstraint("id"),
        )

    inspector = sa.inspect(bind)

    monitoring_columns = {
        column["name"]
        for column in inspector.get_columns("monitoring_runs")
    }

    for column_name in (
        "candidates_relevant",
        "candidates_ignored",
    ):
        if column_name not in monitoring_columns:
            op.add_column(
                "monitoring_runs",
                sa.Column(
                    column_name,
                    sa.Integer(),
                    nullable=True,
                    server_default=sa.text("0"),
                ),
            )

    monitoring_indexes = {
        index["name"]
        for index in inspector.get_indexes("monitoring_runs")
    }

    if "ix_monitoring_runs_id" not in monitoring_indexes:
        op.create_index(
            "ix_monitoring_runs_id",
            "monitoring_runs",
            ["id"],
            unique=False,
        )

    # -----------------------------------------
    # Monitoring worker status
    # -----------------------------------------

    if "monitoring_worker_status" not in tables:
        op.create_table(
            "monitoring_worker_status",
            sa.Column(
                "id", sa.Integer(), nullable=False
            ),
            sa.Column(
                "status",
                sa.String(30),
                nullable=False,
                server_default="stopped",
            ),
            sa.Column(
                "started_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
            sa.Column(
                "last_heartbeat",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
            ),
            sa.PrimaryKeyConstraint("id"),
        )

    # -----------------------------------------
    # Reviewer assignment
    # -----------------------------------------

    inspector = sa.inspect(bind)

    report_columns = {
        column["name"]
        for column in inspector.get_columns("reports")
    }

    foreign_keys = inspector.get_foreign_keys("reports")

    has_assignment_fk = any(
        fk["constrained_columns"] == ["assigned_reviewer_id"]
        and fk["referred_table"] == "reviewers"
        and fk["referred_columns"] == ["id"]
        for fk in foreign_keys
    )

    needs_column = (
        "assigned_reviewer_id" not in report_columns
    )

    if needs_column or not has_assignment_fk:

        if bind.dialect.name == "sqlite":
            foreign_keys_enabled = bind.exec_driver_sql(
                "PRAGMA foreign_keys"
            ).scalar()

            if foreign_keys_enabled:
                raise RuntimeError(
                    "SQLite foreign key enforcement must be "
                    "disabled on the migration connection "
                    "before rebuilding the reports table."
                )

        with op.batch_alter_table("reports") as batch_op:

            if needs_column:
                batch_op.add_column(
                    sa.Column(
                        "assigned_reviewer_id",
                        sa.Integer(),
                        nullable=True,
                    )
                )

            if not has_assignment_fk:
                batch_op.create_foreign_key(
                    "fk_reports_assigned_reviewer_id",
                    "reviewers",
                    ["assigned_reviewer_id"],
                    ["id"],
                )

    # -----------------------------------------
    # Report export audit indexes
    # -----------------------------------------

    inspector = sa.inspect(bind)

    export_indexes = {
        index["name"]
        for index in inspector.get_indexes("report_export_logs")
    }

    required_indexes = {
        "ix_report_export_logs_id": ["id"],
        "ix_report_export_logs_report_id": ["report_id"],
        "ix_report_export_logs_reviewer_id": ["reviewer_id"],
    }

    for index_name, columns in required_indexes.items():
        if index_name not in export_indexes:
            op.create_index(
                index_name,
                "report_export_logs",
                columns,
                unique=False,
            )


def downgrade() -> None:
    raise RuntimeError(
        "Automatic downgrade is not supported for this "
        "legacy schema reconciliation. Restore a verified "
        "database backup if rollback is required."
    )