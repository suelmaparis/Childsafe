from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.api.auth import require_role
from app.api.reports import (
    get_db,
    parse_ai_reasons,
    normalize_score,
    compare_risk_assessments,
)
from app.models.report_ai_analysis import ReportAIAnalysis
from app.models.reviewer import Reviewer
from app.models.report import Report
from app.models.report_action import ReportAction
from app.models.institution_review_history import (
    InstitutionReviewHistory,
)

from app.schemas.report_action import (
    InstitutionReviewUpdate,
)
from types import SimpleNamespace

from fastapi.responses import StreamingResponse
from app.models.report_export_log import ReportExportLog
from app.services.report_pdf import generate_report_pdf

router = APIRouter(
    prefix="/institution",
    tags=["Institution"],
)


INSTITUTION_REVIEW_TRANSITIONS = {
    "pending": {"under_review"},
    "under_review": {"reviewed"},
    "reviewed": {"confirmed"},
    "confirmed": set(),
}


# ============================================================
# HELPERS
# ============================================================


def institution_reports_query(
    db: Session,
    reviewer_id: int,
):
    return (
        db.query(ReportAction)
        .join(
            Report,
            Report.id == ReportAction.report_id,
        )
        .filter(
            ReportAction.action_type == "institution_referral",
            ReportAction.recipient_reviewer_id == reviewer_id,
            ReportAction.status != "cancelled",
        )
    )


def get_institution_report(
    db: Session,
    action_id: int,
    current_reviewer: Reviewer,
):
    query = db.query(ReportAction).filter(
        ReportAction.id == action_id,
        ReportAction.action_type == "institution_referral",
        ReportAction.recipient_reviewer_id.is_not(None),
    )

    if current_reviewer.role == "institution_reviewer":
        query = query.filter(
            ReportAction.recipient_reviewer_id
            == current_reviewer.id,
            ReportAction.status != "cancelled",
        )

    action = query.first()

    if action is None:
        raise HTTPException(
            status_code=404,
            detail="Institutional report not found.",
        )

    return action


def serialize_institution_report(
    action: ReportAction,
):
    report = action.report

    return {
        "action_id": action.id,
        "report_id": f"CV-{report.id:06d}",
        "platform": report.platform,
        "url": report.url,
        "reason": report.reason,
        "risk_level": report.risk_level,
        "risk_score": report.risk_score,
        "is_immediate_danger": report.is_immediate_danger,

        "institution_review_status": (
            action.institution_review_status
        ),
        "institution_review_notes": (
            action.institution_review_notes
        ),
        "institution_reviewed_at": (
            action.institution_reviewed_at
        ),
        "referred_at": action.created_at,
    }

def serialize_institution_report_detail(
    action: ReportAction,
    db: Session,
):
    report = action.report

    data = serialize_institution_report(action)

    data.update({
        # Report information
        "description": report.description,
        "source_type": report.source_type,
        "source_channel": report.source_channel,
        "source_reference": report.source_reference,
        "review_status": report.review_status,
        "created_at": report.created_at,

        # Geographic information
        "incident_location": report.incident_location,
        "incident_at": report.incident_at,
        "geo_latitude": report.geo_latitude,
        "geo_longitude": report.geo_longitude,
        "geo_location_text": report.geo_location_text,
        "geo_source": report.geo_source,
        "geo_source_url": report.geo_source_url,
        "geo_coordinate_type": report.geo_coordinate_type,
        "geo_verification_status": (
            report.geo_verification_status
        ),

        # Automated detection
        "detection_confidence": (
            report.detection_confidence
        ),
        "detection_signal_score": (
            report.detection_signal_score
        ),
        "detection_signals": report.detection_signals,
        "detection_source": report.detection_source,
    })

    # Latest AI assessment

    latest_ai = (
        db.query(ReportAIAnalysis)
        .filter(
            ReportAIAnalysis.report_id == report.id
        )
        .order_by(
            ReportAIAnalysis.created_at.desc(),
            ReportAIAnalysis.id.desc(),
        )
        .first()
    )

    if latest_ai is None:

        data["ai_assessment"] = {
            "status": "unavailable",
        }

        data["risk_comparison"] = {
            "status": "unavailable",
        }

    else:

        data["ai_assessment"] = {
            "level": latest_ai.level,
            "score": latest_ai.score,
            "reasons": parse_ai_reasons(
                latest_ai.reasons
            ),
            "model": latest_ai.model,
            "created_at": latest_ai.created_at,
        }

        try:

            comparison = compare_risk_assessments(
                rule_level=report.risk_level,
                rule_score=normalize_score(
                    report.risk_score
                ),
                ai_level=latest_ai.level,
                ai_score=normalize_score(
                    latest_ai.score
                ),
            )

        except ValueError as exc:

            raise HTTPException(
                status_code=500,
                detail="Invalid stored risk data.",
            ) from exc

        data["risk_comparison"] = {
            "relationship": comparison.relationship,
            "level_difference": (
                comparison.level_difference
            ),
            "score_difference": (
                comparison.score_difference
            ),
            "needs_attention": (
                comparison.needs_attention
            ),
        }

    return data
# ============================================================
# INSTITUTIONAL RECIPIENTS
# ============================================================


@router.get("/recipients")
def list_institution_recipients(
    current_reviewer: Reviewer = Depends(
        require_role(
            "admin",
            "senior_reviewer",
        )
    ),
    db: Session = Depends(get_db),
):
    recipients = (
        db.query(Reviewer)
        .filter(
            Reviewer.role == "institution_reviewer",
            Reviewer.is_active.is_(True),
        )
        .order_by(Reviewer.username.asc())
        .all()
    )

    return [
        {
            "id": recipient.id,
            "username": recipient.username,
        }
        for recipient in recipients
    ]


# ============================================================
# INSTITUTIONAL REPORTS
# ============================================================


@router.get("/reports")
def list_institution_reports(
    current_reviewer: Reviewer = Depends(
        require_role("institution_reviewer")
    ),
    db: Session = Depends(get_db),
):
    actions = (
        institution_reports_query(
            db,
            current_reviewer.id,
        )
        .order_by(ReportAction.created_at.desc())
        .all()
    )

    return [
        serialize_institution_report(action)
        for action in actions
    ]


# ============================================================
# INSTITUTIONAL REPORT DETAIL
# ============================================================


@router.get("/reports/{action_id}")
def institution_report_detail(
    action_id: int,
    current_reviewer: Reviewer = Depends(
        require_role(
            "institution_reviewer",
            "admin",
            "senior_reviewer",
        )
    ),
    db: Session = Depends(get_db),
):
    action = get_institution_report(
        db,
        action_id,
        current_reviewer,
    )

    return serialize_institution_report_detail(
        action,
        db,
)


# ============================================================
# UPDATE INSTITUTIONAL REVIEW
# ============================================================


@router.patch("/reports/{action_id}/review")
def update_institution_review(
    action_id: int,
    review: InstitutionReviewUpdate,
    current_reviewer: Reviewer = Depends(
        require_role("institution_reviewer")
    ),
    db: Session = Depends(get_db),
):
    action = get_institution_report(
        db,
        action_id,
        current_reviewer,
    )

    previous_status = action.institution_review_status

    allowed_transitions = (
        INSTITUTION_REVIEW_TRANSITIONS.get(
            previous_status,
            set(),
        )
    )

    if review.status not in allowed_transitions:
        raise HTTPException(
            status_code=409,
            detail="Invalid institutional review transition.",
        )

    now = datetime.now(timezone.utc)

    try:
        updated = (
            db.query(ReportAction)
            .filter(
                ReportAction.id == action_id,
                ReportAction.action_type == "institution_referral",
                ReportAction.recipient_reviewer_id
                == current_reviewer.id,
                ReportAction.institution_review_status
                == previous_status,
                ReportAction.status != "cancelled",
            )
            .update(
                {
                    ReportAction.institution_review_status: (
                        review.status
                    ),
                    ReportAction.institution_review_notes: (
                        review.notes
                    ),
                    ReportAction.institution_reviewed_at: now,
                    ReportAction.updated_at: now,
                },
                synchronize_session=False,
            )
        )

        if updated != 1:
            raise HTTPException(
                status_code=409,
                detail="The referral has changed. Reload and retry.",
            )

        history = InstitutionReviewHistory(
            report_action_id=action.id,
            reviewer_id=current_reviewer.id,
            previous_status=previous_status,
            new_status=review.status,
            notes=review.notes,
        )

        db.add(history)
        db.commit()
        db.refresh(action)

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save institutional review.",
        ) from exc

    return serialize_institution_report(action)


# ============================================================
# INSTITUTIONAL REVIEW HISTORY
# ============================================================


@router.get("/reports/{action_id}/history")
def institution_review_history(
    action_id: int,
    current_reviewer: Reviewer = Depends(
        require_role(
            "institution_reviewer",
            "admin",
            "senior_reviewer",
        )
    ),
    db: Session = Depends(get_db),
):
    action = get_institution_report(
        db,
        action_id,
        current_reviewer,
    )

    history = (
        db.query(InstitutionReviewHistory)
        .filter(
            InstitutionReviewHistory.report_action_id
            == action.id,
        )
        .order_by(
            InstitutionReviewHistory.created_at.asc(),
            InstitutionReviewHistory.id.asc(),
        )
        .all()
    )

    return [
        {
            "id": entry.id,
            "previous_status": entry.previous_status,
            "new_status": entry.new_status,
            "notes": entry.notes,
            "created_at": entry.created_at,
            **(
                {"reviewer_id": entry.reviewer_id}
                if current_reviewer.role in {
                    "admin",
                    "senior_reviewer",
                }
                else {}
            ),
        }
        for entry in history
    ]


# ============================================================
# INSTITUTIONAL DASHBOARD METRICS
# ============================================================


@router.get("/metrics")
def institution_metrics(
    current_reviewer: Reviewer = Depends(
        require_role("institution_reviewer")
    ),
    db: Session = Depends(get_db),
):
    actions = institution_reports_query(
        db,
        current_reviewer.id,
    ).all()

    total = len(actions)

    pending = 0
    urgent_pending = 0
    under_review = 0
    reviewed = 0
    confirmed = 0

    risk_distribution = {
        "low": 0,
        "medium": 0,
        "high": 0,
        "critical": 0,
    }

    for action in actions:

        status = action.institution_review_status
        report = action.report

        risk = report.risk_level or "unknown"

        risk_distribution[risk] = (
            risk_distribution.get(risk, 0) + 1
        )

        if status == "pending":
            pending += 1

            if (
                risk == "critical"
                or report.is_immediate_danger
            ):
                urgent_pending += 1

        elif status == "under_review":
            under_review += 1

        elif status == "reviewed":
            reviewed += 1

        elif status == "confirmed":
            confirmed += 1

    confirmation_rate = (
        round((confirmed / total) * 100, 2)
        if total > 0
        else 0.0
    )

    return {
        "total_escalated": total,
        "pending": pending,
        "urgent_pending": urgent_pending,
        "under_review": under_review,
        "reviewed": reviewed,
        "confirmed": confirmed,
        "confirmation_rate": confirmation_rate,
        "risk_distribution": risk_distribution,
    }

# ============================================================
# INSTITUTIONAL PDF EXPORT
# ============================================================


@router.get("/reports/{action_id}/export/pdf")
def export_institution_report_pdf(
    action_id: int,
    current_reviewer: Reviewer = Depends(
        require_role("institution_reviewer")
    ),
    db: Session = Depends(get_db),
):
    action = get_institution_report(
        db,
        action_id,
        current_reviewer,
    )

    report = action.report

    latest_analysis = (
        db.query(ReportAIAnalysis)
        .filter(
            ReportAIAnalysis.report_id == report.id,
        )
        .order_by(
            ReportAIAnalysis.created_at.desc(),
            ReportAIAnalysis.id.desc(),
        )
        .first()
    )

    history = (
        db.query(InstitutionReviewHistory)
        .filter(
            InstitutionReviewHistory.report_action_id
            == action.id,
        )
        .order_by(
            InstitutionReviewHistory.created_at.asc(),
            InstitutionReviewHistory.id.asc(),
        )
        .all()
    )

    # Explicitly authorized report fields.
    allowed_fields = (
        "id",
        "platform",
        "created_at",
        "source_type",
        "source_channel",
        "source_reference",
        "risk_level",
        "risk_score",
        "review_status",
        "is_immediate_danger",
        "incident_location",
        "geo_latitude",
        "geo_longitude",
        "geo_location_text",
        "geo_source",
        "geo_verification_status",
        "detection_source",
        "detection_confidence",
        "detection_signals",
        "detection_signal_score",
        "reason",
        "url",
        "description",
    )

    pdf_report = SimpleNamespace(
        **{
            field: getattr(report, field, None)
            for field in allowed_fields
        },
        status=report.review_status,
    )

    pdf_buffer = generate_report_pdf(
        pdf_report,
        ai_analyses=(
            [latest_analysis]
            if latest_analysis is not None
            else []
        ),
        institution_context={
            "username": current_reviewer.username,
            "status": action.institution_review_status,
            "referred_at": action.created_at,
            "reviewed_at": action.institution_reviewed_at,
            "history": history,
        },
    )

    export_log = ReportExportLog(
        report_id=report.id,
        reviewer_id=current_reviewer.id,
        export_format="pdf",
    )

    db.add(export_log)
    db.commit()

    filename = (
        f"ChildSafe_CV-{report.id:06d}_Institution.pdf"
    )

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            ),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )