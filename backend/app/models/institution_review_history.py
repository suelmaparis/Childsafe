from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    Text,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.core.database import Base


class InstitutionReviewHistory(Base):
    __tablename__ = "institution_review_history"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    report_action_id: Mapped[int] = mapped_column(
        ForeignKey("report_actions.id"),
        nullable=False,
        index=True,
    )

    reviewer_id: Mapped[int] = mapped_column(
        ForeignKey("reviewers.id"),
        nullable=False,
        index=True,
    )

    previous_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    new_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(
            timezone.utc
        ),
        nullable=False,
    )

    report_action = relationship(
        "ReportAction",
        foreign_keys=[report_action_id],
    )

    reviewer = relationship(
        "Reviewer",
        foreign_keys=[reviewer_id],
    )