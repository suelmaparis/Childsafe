from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.core.database import Base


class ReportAction(Base):
    __tablename__ = "report_actions"

    __table_args__ = (
        Index(
            "uq_active_institution_referral",
            "report_id",
            "recipient_reviewer_id",
            unique=True,
            sqlite_where=text(
                "action_type = 'institution_referral' "
                "AND status != 'cancelled'"
            ),
            postgresql_where=text(
                "action_type = 'institution_referral' "
                "AND status != 'cancelled'"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    report_id: Mapped[int] = mapped_column(
        ForeignKey("reports.id"),
        nullable=False,
        index=True,
    )

    action_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    external_reference: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    platform: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    destination: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    external_result: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    # ============================================================
    # INSTITUTIONAL REFERRAL
    # ============================================================

    recipient_reviewer_id: Mapped[int | None] = mapped_column(
        ForeignKey("reviewers.id"),
        nullable=True,
        index=True,
    )

    institution_review_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    institution_review_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    institution_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_by_reviewer_id: Mapped[int] = mapped_column(
        ForeignKey("reviewers.id"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(
            timezone.utc
        ),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(
            timezone.utc
        ),
        onupdate=lambda: datetime.now(
            timezone.utc
        ),
        nullable=False,
    )

    report = relationship(
        "Report",
        foreign_keys=[report_id],
    )

    created_by = relationship(
        "Reviewer",
        foreign_keys=[
            created_by_reviewer_id
        ],
    )
    recipient_reviewer = relationship(
        "Reviewer",
        foreign_keys=[recipient_reviewer_id],
    )