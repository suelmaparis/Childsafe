import json
from datetime import datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)
from pydantic import (
    BaseModel,
    Field,
    HttpUrl,
    field_validator,
)
from sqlalchemy import or_, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.api.auth import require_role
from app.core.database import SessionLocal
from app.geo.location_resolver import resolve_location

from app.models.report import Report
from app.models.report_ai_analysis import ReportAIAnalysis
from app.models.report_review import ReportReview
from app.models.reviewer import Reviewer
from app.models.report_action import ReportAction
from app.models.report_evidence import ReportEvidence
from app.models.institution_review_history import (
    InstitutionReviewHistory,
)

from app.schemas.report_action import (
    ReportActionCreate,
    ReportActionUpdate,
    ReportActionResponse,
    InstitutionReviewUpdate,
)
from app.schemas.report_evidence import (
    ReportEvidenceCreate,
    ReportEvidenceResponse,
)

from app.services.public_report_deduplication import (
    normalize_public_report_url,
    public_report_reference,
)
from app.services.ai_risk_assessment import (
    AI_MODEL,
    assess_risk_with_ai,
)
from app.services.review_queue_priority import (
    determine_queue_priority,
)
from app.services.review_state_machine import (
    validate_review_transition,
)
from app.services.review_triage import (
    determine_review_priority,
)
from app.services.risk_assessment import assess_risk
from app.services.risk_comparison import (
    compare_risk_assessments,
)
from app.services.review_alerts import (
    get_review_alerts,
)

ALLOWED_EVIDENCE_TYPES = {
    "url_snapshot",
    "platform_reference",
    "content_hash",
    "reviewer_note",
    "external_case_reference",
    "other",
}
ALLOWED_ACTION_TYPES = {
    "platform_report",
    "icca_referral",
    "police_referral",
    "institution_referral",
    "takedown_request",
    "evidence_preservation",
    "internal_escalation",
    "other",
}

ALLOWED_ACTION_STATUSES = {
    "pending",
    "in_progress",
    "completed",
    "failed",
    "cancelled",
}
ACTION_STATUS_TRANSITIONS = {
    "pending": {
        "in_progress",
        "cancelled",
    },

    "in_progress": {
        "completed",
        "failed",
        "cancelled",
    },

    "completed": set(),
    "failed": set(),
    "cancelled": set(),
}
EXTERNAL_ACTION_TYPES = {
    "platform_report",
    "icca_referral",
    "police_referral",
    "institution_referral",
    "takedown_request",
}
router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)

limiter = Limiter(
    key_func=get_remote_address
)
# ============================================================
# REQUEST MODELS
# ============================================================


class ReportCreate(BaseModel):
    platform: str
    url: str
    reason: str
    description: str

    source_type: str = "unknown"
    source_channel: str | None = None
    source_reference: str | None = None

    detection_confidence: float | None = None
    detection_signals: list[str] | None = None
    detection_source: str | None = None
    detection_signal_score: int | None = None
    school_signals: dict[str, bool] | None = None
    visual_assessment: dict | None = None
    @field_validator("visual_assessment")
    @classmethod
    def validate_visual_assessment(cls, value):
        if value is None:
            return None

        if not isinstance(value, dict):
            raise ValueError(
                "Visual assessment must be a dictionary."
            )

        score = value.get("score")
        level = value.get("level")
        reasons = value.get("reasons")
        details = value.get("details")

        if type(score) is not int or not 0 <= score <= 100:
            raise ValueError("Invalid visual risk score.")

        expected_level = (
            "critical" if score >= 70
            else "high" if score >= 40
            else "medium" if score >= 20
            else "low"
        )

        if level != expected_level:
            raise ValueError("Invalid visual risk level.")

        if (
            not isinstance(reasons, list)
            or not all(isinstance(r, str) for r in reasons)
        ):
            raise ValueError("Invalid visual risk reasons.")

        if not isinstance(details, dict):
            raise ValueError("Invalid visual risk details.")

        return value
    # ChildSafeCV Geo — Informações geográficas recebidas
    incident_location: str | None = None
    reporter_location: str | None = None

    @field_validator("school_signals", mode="before")
    @classmethod
    def validate_school_signals(cls, value):
        if value is None:
            return None

        expected_keys = {
            "school_context",
            "school_uniform_mentioned",
            "school_schedule_mentioned",
        }

        if (
            not isinstance(value, dict)
            or set(value) != expected_keys
            or any(
                type(flag) is not bool
                for flag in value.values()
            )
        ):
            raise ValueError(
                "school_signals must contain exactly "
                "the three supported boolean indicators."
            )

        return value

class ReportSubmissionCreate(BaseModel):
    model_config = {"extra": "forbid"}

    platform: str
    url: HttpUrl
    reason: str
    description: str

    # ChildSafeCV Geo
    incident_location: str | None = Field(
        default=None,
        max_length=200,
    )

    reporter_location: str | None = Field(
        default=None,
        max_length=200,
    )

class PublicReportCreate(BaseModel):
    platform: str

    url: HttpUrl

    reason: str

    description: str = Field(
        min_length=10,
        max_length=2000,
    )

    @field_validator("platform")
    @classmethod
    def validate_platform(
        cls,
        value: str,
    ) -> str:
        allowed_platforms = {
            "Instagram",
            "Facebook",
            "TikTok",
            "YouTube",
            "X",
            "Other",
        }

        value = value.strip()

        if value not in allowed_platforms:
            raise ValueError(
                "Unsupported platform."
            )

        return value

    @field_validator("reason")
    @classmethod
    def validate_reason(
        cls,
        value: str,
    ) -> str:
        allowed_reasons = {
            "potential_child_exposure",
            "location_exposure",
            "privacy_concern",
            "suspected_exploitation",
            "sexualized_content",
            "other",
        }

        value = value.strip()

        if value not in allowed_reasons:
            raise ValueError(
                "Unsupported report reason."
            )

        return value

    @field_validator("description")
    @classmethod
    def clean_description(
        cls,
        value: str,
    ) -> str:
        value = value.strip()

        if not value:
            raise ValueError(
                "Description cannot be empty."
            )

        return value
class ReportReviewCreate(BaseModel):
    model_config = {"extra": "forbid"}

    new_status: str
    decision: str
    notes: str

class ReportAssignmentCreate(BaseModel):
    reviewer_id: int
# ============================================================
# DATABASE DEPENDENCY
# ============================================================


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()

def ensure_report_access(
    report: Report,
    reviewer: Reviewer,
):
    if reviewer.role not in {
        "admin",
        "senior_reviewer",
        "reviewer",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Access to internal reports "
                "is not allowed."
            ),
        )

    if reviewer.role == "reviewer":
        if report.review_status not in {
            "pending",
            "under_review",
            "reviewed",
        }:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Reviewer is not allowed "
                    "to access this report."
                ),
            )
# ============================================================
# HELPERS
# ============================================================
def is_public_report_duplicate_error(exc: HTTPException) -> bool:
    """
    Identify a unique-index violation for public reports.
    """
    original_error = exc.__cause__

    if not isinstance(original_error, IntegrityError):
        return False

    database_error = original_error.orig

    # PostgreSQL: unique_violation
    if getattr(database_error, "sqlstate", None) == "23505":
        constraint = getattr(
            getattr(database_error, "diag", None),
            "constraint_name",
            None,
        )

        return constraint == "uq_reports_public_submission"

    # SQLite: identify the affected unique column.
    if getattr(database_error, "sqlite_errorname", None) == "SQLITE_CONSTRAINT_UNIQUE":
        return (
            "reports.source_reference"
            in str(database_error)
        )

    return False

def normalize_score(
    score: int,
) -> int:
    """
    Normalize a score to the current 0-100 scale.

    Historical records may contain scores greater than 100
    because an older version of the deterministic rule engine
    allowed cumulative scores above 100.

    The stored historical value is not modified.
    """

    return max(
        0,
        min(int(score), 100),
    )


def parse_ai_reasons(
    value: str,
) -> list[str]:
    """
    Safely deserialize AI reasons stored as JSON text.

    Invalid historical JSON must not break an entire endpoint.
    """

    try:
        parsed = json.loads(value)

    except (
        json.JSONDecodeError,
        TypeError,
    ):
        return [str(value)]

    if isinstance(parsed, list):
        return [
            str(item)
            for item in parsed
        ]

    return [str(parsed)]


def get_latest_ai_analysis(
    db: Session,
    report_id: int,
) -> ReportAIAnalysis | None:
    """
    Return the newest AI analysis for a report.
    """

    return (
        db.query(ReportAIAnalysis)
        .filter(
            ReportAIAnalysis.report_id
            == report_id
        )
        .order_by(
            ReportAIAnalysis.created_at.desc()
        )
        .first()
    )


# ============================================================
# CREATE REPORT
# ============================================================

def create_report_record(
    report: ReportCreate,
    db: Session,

):
    """
    Create a child-safety report.

    The deterministic assessment is the primary layer.

    AI is a secondary assessment layer and does not make
    enforcement or final review decisions.

    AI failure must not prevent a report from being received.
    """

    # --------------------------------------------------------
    # 1. Deterministic assessment
    # --------------------------------------------------------

    assessment = assess_risk(
        report.reason,
        report.description,
    )
        # Combinar a avaliação textual com a visual.
    # Uma imagem de baixo risco nunca reduz o risco textual.
    if report.visual_assessment is not None:
        visual = report.visual_assessment

        visual_score = visual.get("score")

        if (
            type(visual_score) is int
            and 0 <= visual_score <= 100
            and visual_score > assessment.score
        ):
            assessment.score = visual_score

            if visual_score >= 70:
                assessment.level = "critical"
            elif visual_score >= 40:
                assessment.level = "high"
            elif visual_score >= 20:
                assessment.level = "medium"
            else:
                assessment.level = "low"
    # --------------------------------------------------------
    # 2. Secondary AI assessment
    # --------------------------------------------------------

    ai_assessment = None

    try:
        ai_assessment = assess_risk_with_ai(
            report.reason,
            report.description,
        )
    except Exception:
        # AI is an optional secondary layer.
        # A failure here must not prevent report creation.
        print("AI risk assessment unavailable.")

    # --------------------------------------------------------
    # 3. Initial deterministic triage
    # --------------------------------------------------------

    triage = determine_review_priority(
        assessment.level
    )
    # --------------------------------------------------------
    # 4. Compare deterministic and AI assessments
    # --------------------------------------------------------

    risk_comparison = None

    if ai_assessment is not None:
        risk_comparison = compare_risk_assessments(
            rule_level=assessment.level,
            rule_score=assessment.score,
            ai_level=ai_assessment.level,
            ai_score=ai_assessment.score,
        )
    # --------------------------------------------------------
    # ChildSafeCV Geo — Identificação geográfica preliminar
    # --------------------------------------------------------

    geo_analysis = resolve_location(
        report.incident_location or report.description
    )
    # Uma referência geográfica não confirma o local do incidente.
    # Guardamos apenas a primeira referência como indício textual.
    geo_matches = geo_analysis.get("locations", [])

    geo_location_text = (
        geo_matches[0]["name"]
        if geo_matches
        else None
    )
    # --------------------------------------------------------
    # 5. Create report
    # --------------------------------------------------------

    new_report = Report(
        platform=report.platform,
        url=report.url,
        reason=report.reason,
        description=report.description,

        source_type=report.source_type,
        source_channel=report.source_channel,
        source_reference=report.source_reference,

        detection_confidence=(
            report.detection_confidence
        ),

        detection_signals=(
            json.dumps(
                report.detection_signals
            )
            if report.detection_signals is not None
            else None
        ),

        detection_signal_score=(
            report.detection_signal_score
        ),

        detection_source=(
            report.detection_source
        ),

        school_signals=(
            json.dumps(report.school_signals)
            if report.school_signals is not None
            else None
        ),
               # ChildSafeCV Geo — Localizações declaradas
        incident_location=report.incident_location,
        reporter_location=report.reporter_location,

        # Referência geográfica identificada automaticamente
        geo_location_text=geo_location_text,
        geo_source=(
            (
                "reporter_declared"
                if report.incident_location
                else "publication_text"
            )
            if geo_location_text
            else None
        ),
        geo_verification_status=(
            "pending"
            if geo_location_text
            else None
        ),

        # Não atribuir coordenadas sem confirmação
        geo_latitude=None,
        geo_longitude=None,
        geo_source_url=None,
        geo_coordinate_type=None,

        risk_level=assessment.level,
        risk_score=assessment.score,
        review_status="pending",
)

    db.add(new_report)

    ai_analysis = None

    try:
        # Obtain report ID without committing yet.
        db.flush()

        # ----------------------------------------------------
        # 6. Save AI analysis when available
        # ----------------------------------------------------

        if ai_assessment is not None:
            ai_analysis = ReportAIAnalysis(
                report_id=new_report.id,
                model=AI_MODEL,
                level=ai_assessment.level,
                score=ai_assessment.score,
                reasons=json.dumps(
                    ai_assessment.reasons
                ),
            )

            db.add(ai_analysis)

        # ----------------------------------------------------
        # 7. Commit report + AI analysis atomically
        # ----------------------------------------------------

        db.commit()

        db.refresh(new_report)

        if ai_analysis is not None:
            db.refresh(ai_analysis)

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save report.",
        ) from exc

    # --------------------------------------------------------
    # 8. Build response
    # --------------------------------------------------------

    response = {
        "report_id": (
            f"CV-{new_report.id:06d}"
        ),
        "status": new_report.status,
        "message": (
            "Report received successfully."
        ),
        "report": {
            "report_id": (
                f"CV-{new_report.id:06d}"
            ),
            "platform": new_report.platform,
            "url": new_report.url,
            "reason": new_report.reason,
            "description": (
                new_report.description
            ),

            "source_type": new_report.source_type,
            "source_channel": new_report.source_channel,
            "source_reference": new_report.source_reference,

            "status": new_report.status,

            # Deterministic assessment
            "risk_level": (
                new_report.risk_level
            ),
            "risk_score": (
                new_report.risk_score
            ),
            "risk_reasons": (
                assessment.reasons
            ),

            # Initial deterministic triage
            "review_status": (
                new_report.review_status
            ),
            "review_priority": (
                triage.priority
            ),
            "recommended_queue": (
                triage.recommended_queue
            ),

            "created_at": (
                new_report.created_at
            ),
            # ChildSafeCV Geo — Geographic information
            "incident_location": new_report.incident_location,
            "geo_location_text": new_report.geo_location_text,
            "geo_source": new_report.geo_source,
            "geo_verification_status": (
                new_report.geo_verification_status
            ),
        },
    }

    # --------------------------------------------------------
    # 9. Risk comparison response
    # --------------------------------------------------------

    if risk_comparison is not None:
        response["report"]["risk_comparison"] = {
            "relationship": (
                risk_comparison.relationship
            ),
            "level_difference": (
                risk_comparison.level_difference
            ),
            "score_difference": (
                risk_comparison.score_difference
            ),
            "needs_attention": (
                risk_comparison.needs_attention
            ),
        }

    else:
        response["report"]["risk_comparison"] = {
            "status": "unavailable",
        }

    # --------------------------------------------------------
    # 10. AI assessment response
    # --------------------------------------------------------

    if (
        ai_assessment is not None
        and ai_analysis is not None
    ):
        response["report"]["ai_assessment"] = {
            "level": ai_analysis.level,
            "score": ai_analysis.score,
            "reasons": (
                ai_assessment.reasons
            ),
            "model": ai_analysis.model,
            "created_at": (
                ai_analysis.created_at
            ),
        }

    else:
        response["report"]["ai_assessment"] = {
            "status": "unavailable",
        }

    return response

@router.post("/")
@limiter.limit("5/minute")
def create_report(
    request: Request,
    report: ReportSubmissionCreate,
    db: Session = Depends(get_db),
):
    internal_report = ReportCreate(
        platform=report.platform,
        url=str(report.url),
        reason=report.reason,
        description=report.description,

        # ChildSafeCV Geo
        incident_location=report.incident_location,
        reporter_location=report.reporter_location,
    )

    return create_report_record(
        report=internal_report,
        db=db,
    )

@router.post("/public")
@limiter.limit("5/minute")
def create_public_report(
    request: Request,
    report: PublicReportCreate,
    db: Session = Depends(get_db),
):
    report_url = str(report.url)

    reference = public_report_reference(
        report.platform,
        report_url,
    )

    # 1. Look for reports created with the new reference.
    existing_report = (
        db.query(Report)
        .filter(
            Report.source_type == "public_report",
            Report.source_channel == "public_web_form",
            Report.source_reference == reference,
        )
        .order_by(Report.id.asc())
        .first()
    )

    # 2. Also check older public reports without a reference.
    if existing_report is None:
        normalized_url = normalize_public_report_url(
            report_url
        )

        old_reports = (
            db.query(Report)
            .filter(
                Report.source_type == "public_report",
                Report.source_channel == "public_web_form",
                Report.source_reference.is_(None),
            )
            .order_by(Report.id.asc())
            .all()
        )

        for old_report in old_reports:
            if (
                old_report.platform.strip().lower()
                == report.platform.strip().lower()
                and normalize_public_report_url(
                    old_report.url
                ) == normalized_url
            ):
                existing_report = old_report
                break

    # 3. Return the existing case without creating a duplicate.
    if existing_report is not None:
        return {
            "report_id": f"CV-{existing_report.id:06d}",
            "status": existing_report.status,
            "message": "Report submitted successfully.",
        }

    # 4. Create a new public report.
    internal_report = ReportCreate(
        platform=report.platform,
        url=report_url,
        reason=report.reason,
        description=report.description,
        source_type="public_report",
        source_channel="public_web_form",
        source_reference=reference,
    )
    try:
        result = create_report_record(
            report=internal_report,
            db=db,
        )

    except HTTPException as exc:
        db.rollback()

        # Recover only from a public-report duplicate.
        if not is_public_report_duplicate_error(exc):
            raise

        existing_report = (
                db.query(Report)
                .filter(
                    Report.source_type == "public_report",
                    Report.source_channel == "public_web_form",
                    Report.source_reference == reference,
                )
                .order_by(Report.id.asc())
                .first()
            )

            # If no matching report exists, preserve the error.
        if existing_report is None:
                raise

        return {
                "report_id": f"CV-{existing_report.id:06d}",
                "status": existing_report.status,
                "message": "Report submitted successfully.",
            }

    return {
        "report_id": result["report_id"],
        "status": result["status"],
        "message": "Report submitted successfully.",
    }
# ============================================================
# LIST REPORTS
# ============================================================

@router.get("/")
def list_reports(
    current_reviewer: Reviewer = Depends(
        require_role(
            "admin",
            "senior_reviewer",
            "reviewer",
        )
    ),
    db: Session = Depends(get_db),
):
    query = db.query(
        Report
    )

    if current_reviewer.role == "reviewer":
        query = query.filter(
            or_(
                Report.assigned_reviewer_id
                == current_reviewer.id,

                (
                    Report.assigned_reviewer_id
                    .is_(None)
                    & (
                        Report.review_status
                        == "pending"
                    )
                ),
            )
        )

    reports = (
        query
        .order_by(
            Report.created_at.desc()
        )
        .all()
    )

    return [
        {
            "report_id": (
                f"CV-{report.id:06d}"
            ),
            "platform": report.platform,
            "url": report.url,
            "reason": report.reason,
            "description": report.description,

            "source_type": report.source_type,
            "source_channel": (
                report.source_channel
            ),
            "source_reference": (
                report.source_reference
            ),

            "assigned_reviewer_id": (
                report.assigned_reviewer_id
            ),
             "assigned_reviewer_username": (
                report.assigned_reviewer.username
                if report.assigned_reviewer is not None
                else None
            ),
            "status": report.status,
            "risk_level": report.risk_level,
            "risk_score": report.risk_score,
            "review_status": (
                report.review_status
            ),
            # ChildSafeCV Geo
            "incident_location": report.incident_location,
            "geo_location_text": report.geo_location_text,
            "geo_source": report.geo_source,
            "geo_verification_status": (
                report.geo_verification_status
            ),
            "created_at": report.created_at,
        }
        for report in reports
    ]
# ============================================================
# REVIEW QUEUE
# ============================================================

@router.get("/review-queue")
def review_queue(
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Report)
        .filter(
            Report.review_status
            == "pending"
        )
    )

    # --------------------------------------------------------
    # Reviewer assignment restriction
    # --------------------------------------------------------

    if current_reviewer.role == "reviewer":
        query = query.filter(
            or_(
                Report.assigned_reviewer_id
                == current_reviewer.id,

                Report.assigned_reviewer_id
                .is_(None),
            )
        )

    reports = (
        query
        .order_by(
            Report.risk_score.desc(),
            Report.created_at.asc(),
        )
        .all()
    )

    queue_items = []

    for report in reports:

        ai_analysis = get_latest_ai_analysis(
            db=db,
            report_id=report.id,
        )

        # Historical scores may exceed 100.
        comparison_rule_score = normalize_score(
            report.risk_score
        )

        if ai_analysis is not None:
            ai_level = ai_analysis.level

            comparison_ai_score = (
                normalize_score(
                    ai_analysis.score
                )
            )

        else:
            ai_level = None
            comparison_ai_score = None

        try:
            queue_priority = (
                determine_queue_priority(
                    risk_level=report.risk_level,
                    risk_score=(
                        comparison_rule_score
                    ),
                    ai_level=ai_level,
                    ai_score=(
                        comparison_ai_score
                    ),
                )
            )

        except ValueError as exc:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Invalid risk data found "
                    f"for report {report.id}: "
                    f"{exc}"
                ),
            ) from exc

        item = {
    "report_id": (
        f"CV-{report.id:06d}"
    ),

    "platform": report.platform,
    "url": report.url,
    "reason": report.reason,

    "description": (
        report.description
    ),

    "source_type": (
        report.source_type
    ),

    "source_channel": (
        report.source_channel
    ),

    "source_reference": (
        report.source_reference
    ),

    "assigned_reviewer_id": (
        report.assigned_reviewer_id
    ),

    "assigned_reviewer_username": (
        report.assigned_reviewer.username
        if report.assigned_reviewer is not None
        else None
    ),

    "status": report.status,

    "risk_level": (
        report.risk_level
    ),

    "risk_score": (
        report.risk_score
    ),

    "review_status": (
        report.review_status
    ),

    "queue_priority": (
        queue_priority.priority
    ),

    "queue_priority_score": (
        queue_priority.priority_score
    ),

    "queue_priority_reason": (
        queue_priority.reason
    ),

    "created_at": (
        report.created_at
    ),
}

        if ai_analysis is not None:
            item["ai_assessment"] = {
                "level": ai_analysis.level,
                "score": ai_analysis.score,
                "reasons": parse_ai_reasons(
                    ai_analysis.reasons
                ),
                "model": ai_analysis.model,
                "created_at": (
                    ai_analysis.created_at
                ),
            }

        else:
            item["ai_assessment"] = {
                "status": "unavailable",
            }

        queue_items.append(
            item
        )

    # Highest-priority reports first.
    queue_items.sort(
        key=lambda item: (
            -item[
                "queue_priority_score"
            ],
            -normalize_score(
                item["risk_score"]
            ),
            item["created_at"],
        )
    )

    return queue_items
# ============================================================
# REVIEW REPORT
# ============================================================


@router.patch("/{report_id}/review")
def review_report(
    report_id: int,
    review: ReportReviewCreate,
    db: Session = Depends(get_db),
    current_reviewer: Reviewer = Depends(
    require_role(
        "admin",
        "senior_reviewer",
        "reviewer",
    )
),
):
    allowed_statuses = {
        "under_review",
        "reviewed",
        "confirmed",
        "dismissed",
        "escalated",
    }

    # --------------------------------------------------------
    # Validate target status
    # --------------------------------------------------------

    if review.new_status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail={
                "error": (
                    "Invalid review status."
                ),
                "allowed_statuses": sorted(
                    allowed_statuses
                ),
            },
        )

    # --------------------------------------------------------
    # Find report
    # --------------------------------------------------------

    report = db.get(
    Report,
    report_id,
)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

# --------------------------------------------------------
# Assignment access control
# --------------------------------------------------------

    if (
        current_reviewer.role == "reviewer"
        and report.assigned_reviewer_id is not None
        and report.assigned_reviewer_id
        != current_reviewer.id
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "This report is assigned "
                "to another reviewer."
            ),
        )

    previous_status = (
        report.review_status
    )

# --------------------------------------------------------
# Validate workflow transition
# --------------------------------------------------------

    transition = (
        validate_review_transition(
            previous_status=previous_status,
            new_status=review.new_status,
        )
    )

    if not transition.allowed:
        raise HTTPException(
            status_code=409,
            detail={
                "error": transition.reason,
                "review_status": (
                    previous_status
                ),
            },
        )

# --------------------------------------------------------
# Automatically claim an unassigned report
# --------------------------------------------------------

    if (
        current_reviewer.role == "reviewer"
        and report.assigned_reviewer_id is None
        and review.new_status == "under_review"
    ):
        updated = (
            db.query(Report)
            .filter(
                Report.id == report_id,
                (
                    Report.assigned_reviewer_id.is_(None)
                    | (
                        Report.assigned_reviewer_id
                        == current_reviewer.id
                    )
                ),
            )
            .update(
                {
                    Report.assigned_reviewer_id:
                        current_reviewer.id
                },
                synchronize_session=False,
            )
        )

        if updated != 1:
            db.rollback()

            raise HTTPException(
                status_code=409,
                detail=(
                    "This report is already assigned "
                    "to another reviewer."
                ),
            )

        db.refresh(report)
# --------------------------------------------------------
# Create human review history
# --------------------------------------------------------

    review_record = ReportReview(
        report_id=report.id,
        previous_status=previous_status,
        new_status=review.new_status,
        decision=review.decision,
        notes=review.notes,
        reviewer=current_reviewer.username,
    )
    report.review_status = (
        review.new_status
    )

    db.add(review_record)

    try:
        db.commit()

        db.refresh(report)
        db.refresh(review_record)

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to save review.",
        ) from exc

    return {
        "report_id": (
            f"CV-{report.id:06d}"
        ),

        "review": {
            "previous_status": (
                review_record.previous_status
            ),
            "new_status": (
                review_record.new_status
            ),
            "decision": (
                review_record.decision
            ),
            "notes": (
                review_record.notes
            ),
            "reviewer": (
                review_record.reviewer
            ),
            "created_at": (
                review_record.created_at
            ),
        },

        "report": {
            "platform": report.platform,
            "url": report.url,
            "reason": report.reason,
            "risk_level": (
                report.risk_level
            ),
            "risk_score": (
                report.risk_score
            ),
            "review_status": (
                report.review_status
            ),
            "assigned_reviewer_id": (
                report.assigned_reviewer_id
            ),
        },
    }


# ============================================================
# REVIEW HISTORY
# ============================================================


@router.get("/{report_id}/reviews")
def get_report_reviews(
    report_id: int,
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    report = db.get(
        Report,
        report_id,
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    reviews = (
        db.query(ReportReview)
        .filter(
            ReportReview.report_id
            == report_id
        )
        .order_by(
            ReportReview.created_at.asc()
        )
        .all()
    )

    return [
        {
            "review_id": review.id,
            "previous_status": (
                review.previous_status
            ),
            "new_status": (
                review.new_status
            ),
            "decision": review.decision,
            "notes": review.notes,
            "reviewer": review.reviewer,
            "created_at": (
                review.created_at
            ),
        }
        for review in reviews
    ]

@router.get(
    "/review-alerts",
)
def list_review_alerts(
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    alerts = get_review_alerts(
        db
    )

    return {
        "count": len(
            alerts
        ),
        "alerts": alerts,
    }
# ============================================================
# AUDIT
# ============================================================


@router.get("/{report_id}/audit")
def get_report_audit(
    report_id: int,
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):

    """
    Read-only audit view for a report.

    Includes:
    - original report
    - deterministic assessment
    - latest AI assessment
    - AI analysis history
    - risk comparison
    - computed queue priority
    - human review history
    """

    # --------------------------------------------------------
    # Find report
    # --------------------------------------------------------

    report = db.get(
        Report,
        report_id,
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    # --------------------------------------------------------
    # AI history
    # --------------------------------------------------------

    ai_analyses = (
        db.query(ReportAIAnalysis)
        .filter(
            ReportAIAnalysis.report_id
            == report_id
        )
        .order_by(
            ReportAIAnalysis.created_at.asc()
        )
        .all()
    )

    ai_history = [
        {
            "analysis_id": analysis.id,
            "model": analysis.model,
            "level": analysis.level,
            "score": analysis.score,
            "reasons": parse_ai_reasons(
                analysis.reasons
            ),
            "created_at": (
                analysis.created_at
            ),
        }
        for analysis in ai_analyses
    ]

    latest_ai = (
        ai_analyses[-1]
        if ai_analyses
        else None
    )

    # Historical stored scores are preserved,
    # while current comparison logic uses 0-100.
    comparison_rule_score = normalize_score(
        report.risk_score
    )

    # --------------------------------------------------------
    # AI assessment + comparison
    # --------------------------------------------------------

    if latest_ai is not None:
        comparison_ai_score = (
            normalize_score(
                latest_ai.score
            )
        )

        ai_assessment = {
            "level": latest_ai.level,
            "score": latest_ai.score,
            "reasons": parse_ai_reasons(
                latest_ai.reasons
            ),
            "model": latest_ai.model,
            "created_at": (
                latest_ai.created_at
            ),
        }

        try:
            comparison = (
                compare_risk_assessments(
                    rule_level=(
                        report.risk_level
                    ),
                    rule_score=(
                        comparison_rule_score
                    ),
                    ai_level=(
                        latest_ai.level
                    ),
                    ai_score=(
                        comparison_ai_score
                    ),
                )
            )

            queue_priority = (
                determine_queue_priority(
                    risk_level=(
                        report.risk_level
                    ),
                    risk_score=(
                        comparison_rule_score
                    ),
                    ai_level=(
                        latest_ai.level
                    ),
                    ai_score=(
                        comparison_ai_score
                    ),
                )
            )

        except ValueError as exc:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Invalid stored risk data: "
                    f"{exc}"
                ),
            ) from exc

        comparison_data = {
            "relationship": (
                comparison.relationship
            ),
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

    else:
        ai_assessment = {
            "status": "unavailable",
        }

        comparison_data = {
            "status": "unavailable",
        }

        try:
            queue_priority = (
                determine_queue_priority(
                    risk_level=(
                        report.risk_level
                    ),
                    risk_score=(
                        comparison_rule_score
                    ),
                )
            )

        except ValueError as exc:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Invalid stored risk data: "
                    f"{exc}"
                ),
            ) from exc

    # --------------------------------------------------------
    # Human review history
    # --------------------------------------------------------

    reviews = (
        db.query(ReportReview)
        .filter(
            ReportReview.report_id
            == report_id
        )
        .order_by(
            ReportReview.created_at.asc()
        )
        .all()
    )

    review_history = [
        {
            "review_id": review.id,
            "previous_status": (
                review.previous_status
            ),
            "new_status": (
                review.new_status
            ),
            "decision": (
                review.decision
            ),
            "notes": review.notes,
            "reviewer": (
                review.reviewer
            ),
            "created_at": (
                review.created_at
            ),
        }
        for review in reviews
    ]
    actions = (
    db.query(ReportAction)
    .filter(
        ReportAction.report_id
        == report_id
    )
    .order_by(
        ReportAction.created_at.asc()
    )
    .all()
)

    action_history = [
    {
        "id": action.id,
        "action_type": (
            action.action_type
        ),
        "status": action.status,
        "notes": action.notes,
        "external_reference": (
            action.external_reference
        ),

        "created_by_reviewer_id": (
            action.created_by_reviewer_id
        ),
        "created_by_username": (
            action.created_by.username
            if action.created_by is not None
            else None
        ),
        "created_at": (
            action.created_at
        ),
        "updated_at": (
            action.updated_at
        ),
        "platform": (
            action.platform
        ),

        "destination": (
            action.destination
        ),

        "external_result": (
            action.external_result
        ),

        "submitted_at": (
            action.submitted_at
        ),

        "responded_at": (
            action.responded_at
        ),
                "recipient_reviewer_id": (
            action.recipient_reviewer_id
        ),

        "recipient_reviewer_username": (
            action.recipient_reviewer.username
            if action.recipient_reviewer is not None
            else None
        ),

        "institution_review_status": (
            action.institution_review_status
        ),
    }
    for action in actions
]
    evidence_items = (
    db.query(ReportEvidence)
    .filter(
        ReportEvidence.report_id
        == report_id
    )
    .order_by(
        ReportEvidence.created_at.asc()
    )
    .all()
)

    evidence_history = [
        {
            "id": evidence.id,
            "evidence_type": (
                evidence.evidence_type
            ),
            "source_url": (
                evidence.source_url
            ),
            "platform": (
                evidence.platform
            ),
            "external_reference": (
                evidence.external_reference
            ),
            "content_hash": (
                evidence.content_hash
            ),
            "notes": (
                evidence.notes
            ),
            "captured_by_reviewer_id": (
                evidence.captured_by_reviewer_id
            ),
            "captured_by_username": (
                evidence.captured_by.username
                if evidence.captured_by is not None
                else None
            ),
            "captured_at": (
                evidence.captured_at
            ),
            "created_at": (
                evidence.created_at
            ),
        }
        for evidence in evidence_items
    ]
    return {
            "report_id": (
                f"CV-{report.id:06d}"
            ),

            "report": {
                "id": report.id,
                "platform": report.platform,
                "url": report.url,
                "reason": report.reason,

                "description": (
                    report.description
                ),

                "source_type": (
                    report.source_type
                ),

                "source_channel": (
                    report.source_channel
                ),

                "source_reference": (
                    report.source_reference
                ),

                "assigned_reviewer_id": (
                    report.assigned_reviewer_id
                ),

                "assigned_reviewer_username": (
                    report.assigned_reviewer.username
                    if report.assigned_reviewer is not None
                    else None
                ),
                "status": report.status,

                "created_at": (
                    report.created_at
                ),

                # ChildSafeCV Geo — Geographic information
                "incident_location": (
                    report.incident_location
                ),
                "geo_location_text": (
                    report.geo_location_text
                ),
                "geo_source": (
                    report.geo_source
                ),
                "geo_verification_status": (
                    report.geo_verification_status
                ),

            },

            "detection": {
                "confidence": (
                    report.detection_confidence
                ),

                "signal_score": (
                    report.detection_signal_score
                ),

                "signals": (
                    json.loads(
                        report.detection_signals
                    )
                    if report.detection_signals
                    else []
                ),

                "source": (
                    report.detection_source
                ),
            },

            "school_signals": (
                json.loads(report.school_signals)
                if report.school_signals
                else None
            ),

            "deterministic_assessment": {
                "level": report.risk_level,
                "score": report.risk_score,
            },

            "ai_assessment": (
                ai_assessment
            ),

            "ai_analysis_history": (
                ai_history
            ),

            "risk_comparison": (
                comparison_data
            ),

            "review": {
                "current_status": (
                    report.review_status
                ),

                "review_count": len(
                    review_history
                ),

                "history": (
                    review_history
                ),

            },

            "queue_priority": {
                "active": (
                    report.review_status
                    == "pending"
                ),

                "priority": (
                    queue_priority.priority
                ),

                "priority_score": (
                    queue_priority.priority_score
                ),

                "reason": (
                    queue_priority.reason
                ),
            },
            "actions": {
            "count": len(
                action_history
            ),
            "history": (
                action_history
            ),
        },
         "evidence": {
            "count": len(
                evidence_history
            ),
            "history": (
                evidence_history
            ),
        },

    }

@router.post(
    "/{report_id}/actions",
    response_model=ReportActionResponse,
    status_code=201,
)
def create_report_action(
    report_id: int,
    action_data: ReportActionCreate,
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    report = (
        db.query(Report)
        .filter(
            Report.id == report_id
        )
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    if (
        action_data.action_type
        not in ALLOWED_ACTION_TYPES
    ):
        raise HTTPException(
            status_code=422,
            detail="Invalid action type.",
        )

    if (
        action_data.action_type
        in EXTERNAL_ACTION_TYPES
        and report.review_status
        not in {
            "confirmed",
            "escalated",
        }
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "External actions require "
                "a confirmed or escalated report."
            ),
        )

    if (
        action_data.action_type
        in EXTERNAL_ACTION_TYPES
        and current_reviewer.role
        not in {
            "senior_reviewer",
            "admin",
        }
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "Only senior reviewers or "
                "administrators may create "
                "external actions."
            ),
        )
    # ========================================================
    # VALIDATE INSTITUTIONAL REFERRAL
    # ========================================================

    recipient = None

    if action_data.action_type == "institution_referral":

        if current_reviewer.role not in {
            "admin",
            "senior_reviewer",
        }:
            raise HTTPException(
                status_code=403,
                detail="Institutional referral is not allowed.",
            )

        if report.review_status != "escalated":
            raise HTTPException(
                status_code=409,
                detail="The report must be escalated.",
            )

        if action_data.recipient_reviewer_id is None:
            raise HTTPException(
                status_code=422,
                detail="An institutional recipient is required.",
            )

        recipient = db.get(
            Reviewer,
            action_data.recipient_reviewer_id,
        )

        if (
            recipient is None
            or recipient.role != "institution_reviewer"
            or not recipient.is_active
        ):
            raise HTTPException(
                status_code=422,
                detail="Invalid institutional recipient.",
            )
        existing_referral = (
            db.query(ReportAction)
            .filter(
                ReportAction.report_id == report.id,
                ReportAction.action_type == "institution_referral",
                ReportAction.recipient_reviewer_id == recipient.id,
                ReportAction.status != "cancelled",
            )
            .first()
        )

        if existing_referral is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "This report has already been "
                    "referred to this institution."
                ),
            )
    elif action_data.recipient_reviewer_id is not None:
        raise HTTPException(
            status_code=422,
            detail=(
                "A recipient is only allowed "
                "for institutional referrals."
            ),
        )
    action = ReportAction(
        report_id=report.id,
        action_type=action_data.action_type,
        status="pending",
        notes=action_data.notes,
        external_reference=action_data.external_reference,
        platform=action_data.platform,
        destination=action_data.destination,
        external_result=action_data.external_result,

        recipient_reviewer_id=(
            recipient.id
            if recipient is not None
            else None
        ),

        institution_review_status=(
            "pending"
            if recipient is not None
            else None
        ),

        created_by_reviewer_id=current_reviewer.id,
    )

    try:
        db.add(action)
        db.flush()

        if recipient is not None:
            history = InstitutionReviewHistory(
                report_action_id=action.id,
                reviewer_id=current_reviewer.id,
                previous_status=None,
                new_status="pending",
                notes=None,
            )

            db.add(history)

        db.commit()
        db.refresh(action)

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to create report action.",
        ) from exc

    return action

@router.get(
    "/{report_id}/actions",
    response_model=list[
        ReportActionResponse
    ],
)
def list_report_actions(
    report_id: int,
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    report = (
        db.query(Report)
        .filter(
            Report.id == report_id
        )
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    return (
        db.query(ReportAction)
        .filter(
            ReportAction.report_id
            == report_id
        )
        .order_by(
            ReportAction.created_at.asc()
        )
        .all()
    )
@router.patch(
    "/{report_id}/actions/{action_id}",
    response_model=ReportActionResponse,
)
def update_report_action(
    report_id: int,
    action_id: int,
    action_data: ReportActionUpdate,
    current_reviewer: Reviewer = Depends(
        require_role(
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    action = (
        db.query(ReportAction)
        .filter(
            ReportAction.id == action_id,
            ReportAction.report_id
            == report_id,
        )
        .first()
    )

    if action is None:
        raise HTTPException(
            status_code=404,
            detail="Report action not found.",
        )

    if (
        action_data.status
        not in ALLOWED_ACTION_STATUSES
    ):
        raise HTTPException(
            status_code=422,
            detail="Invalid action status.",
        )
    current_status = (
    action.status
)

    new_status = (
        action_data.status
    )

    allowed_next_statuses = (
        ACTION_STATUS_TRANSITIONS.get(
            current_status,
            set(),
        )
    )

    if (
        new_status != current_status
        and new_status
        not in allowed_next_statuses
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Invalid action status transition: "
                f"{current_status} -> {new_status}."
            ),
        )
    previous_status = (
    action.status
)

    new_status = (
        action_data.status
    )


    action.status = new_status

    action.notes = (
        action_data.notes
    )

    action.external_reference = (
        action_data.external_reference
    )

    action.platform = (
        action_data.platform
    )

    action.destination = (
        action_data.destination
    )

    action.external_result = (
        action_data.external_result
    )
    if (
    action.action_type
    in EXTERNAL_ACTION_TYPES
    and previous_status == "pending"
    and new_status == "in_progress"
    and action.submitted_at is None
):
      action.submitted_at = (
        datetime.now(
            timezone.utc
        )
    )


    if (
        action.action_type
        in EXTERNAL_ACTION_TYPES
        and new_status
        in {
            "completed",
            "failed",
        }
        and action.responded_at is None
    ):
        action.responded_at = (
            datetime.now(
                timezone.utc
            )
        )

    db.commit()
    db.refresh(action)

    return action
# ============================================================
# ADMIN METRICS
# ============================================================


@router.get("/admin/metrics")
def get_admin_metrics(
    days: int | None = None,
    current_reviewer: Reviewer = Depends(
        require_role(
            "admin",
            "senior_reviewer",
        )
    ),
    db: Session = Depends(get_db),
):
    """
    Return operational metrics for the ChildSafe review system.

    Accessible only to administrators and senior reviewers.

    Report totals and distributions are calculated with SQL
    aggregation instead of loading every report into memory.

    Optional period filter:
    - days: include only reports created within the last 1-365 days.
    """

    # ---------------------------------------------------------
    # Optional period filter
    # ---------------------------------------------------------

    if days is not None:
        if days < 1 or days > 365:
            raise HTTPException(
                status_code=422,
                detail="days must be between 1 and 365.",
            )

        period_start = (
            datetime.now(timezone.utc)
            - timedelta(days=days)
        )
    else:
        period_start = None

    # ---------------------------------------------------------
    # Total reports
    # ---------------------------------------------------------

    total_query = db.query(
        func.count(Report.id)
    )

    if period_start is not None:
        total_query = total_query.filter(
            Report.created_at >= period_start
        )

    total_reports = (
        total_query.scalar()
        or 0
    )

    # ---------------------------------------------------------
    # Review-status distribution
    # ---------------------------------------------------------

    review_status_query = db.query(
        Report.review_status,
        func.count(Report.id),
    )

    if period_start is not None:
        review_status_query = (
            review_status_query.filter(
                Report.created_at >= period_start
            )
        )

    review_status_rows = (
        review_status_query
        .group_by(Report.review_status)
        .all()
    )

    review_status_counts = {
        "pending": 0,
        "under_review": 0,
        "reviewed": 0,
        "confirmed": 0,
        "dismissed": 0,
        "escalated": 0,
    }

    for status, count in review_status_rows:
        if status in review_status_counts:
            review_status_counts[status] = count

    # ---------------------------------------------------------
    # Risk-level distribution
    # ---------------------------------------------------------

    risk_query = db.query(
        Report.risk_level,
        func.count(Report.id),
    )

    if period_start is not None:
        risk_query = risk_query.filter(
            Report.created_at >= period_start
        )

    risk_rows = (
        risk_query
        .group_by(Report.risk_level)
        .all()
    )

    risk_distribution = {
        "low": 0,
        "medium": 0,
        "high": 0,
        "critical": 0,
    }

    for risk_level, count in risk_rows:
        if risk_level in risk_distribution:
            risk_distribution[risk_level] = count

    # ---------------------------------------------------------
    # Latest AI assessment per report
    # ---------------------------------------------------------
    #
    # Use one subquery to identify the newest AI analysis ID
    # for each report, avoiding an N+1 query pattern.
    # ---------------------------------------------------------

    latest_ai_subquery = (
        db.query(
            ReportAIAnalysis.report_id.label(
                "report_id"
            ),
            func.max(
                ReportAIAnalysis.id
            ).label(
                "latest_analysis_id"
            ),
        )
        .group_by(
            ReportAIAnalysis.report_id
        )
        .subquery()
    )

    # ---------------------------------------------------------
    # Urgent pending reports
    # ---------------------------------------------------------

    pending_query = (
        db.query(
            Report,
            ReportAIAnalysis,
        )
        .outerjoin(
            latest_ai_subquery,
            latest_ai_subquery.c.report_id
            == Report.id,
        )
        .outerjoin(
            ReportAIAnalysis,
            ReportAIAnalysis.id
            == latest_ai_subquery.c.latest_analysis_id,
        )
        .filter(
            Report.review_status == "pending"
        )
    )

    if period_start is not None:
        pending_query = pending_query.filter(
            Report.created_at >= period_start
        )

    pending_rows = pending_query.all()

    urgent_pending = 0

    for report, ai_analysis in pending_rows:
        ai_level = (
            ai_analysis.level
            if ai_analysis is not None
            else None
        )

        ai_score = (
            normalize_score(
                ai_analysis.score
            )
            if ai_analysis is not None
            else None
        )

        queue_priority = determine_queue_priority(
            risk_level=report.risk_level,
            risk_score=normalize_score(
                report.risk_score
            ),
            ai_level=ai_level,
            ai_score=ai_score,
        )

        if queue_priority.priority == "urgent":
            urgent_pending += 1
         # ---------------------------------------------------------
    # Outcome rates
    # ---------------------------------------------------------
    # ---------------------------------------------------------
    # Outcome rates
    # ---------------------------------------------------------

    confirmed_reports = (
        review_status_counts["confirmed"]
    )

    escalated_reports = (
        review_status_counts["escalated"]
    )

    if total_reports > 0:
        confirmation_rate = round(
            (
                confirmed_reports
                / total_reports
            )
            * 100,
            2,
        )

        escalation_rate = round(
            (
                escalated_reports
                / total_reports
            )
            * 100,
            2,
        )

    else:
        confirmation_rate = 0.0
        escalation_rate = 0.0

    # ---------------------------------------------------------
    # Response
    # ---------------------------------------------------------

    return {
        "total_reports": total_reports,
        "pending": (
            review_status_counts["pending"]
        ),
        "under_review": (
            review_status_counts[
                "under_review"
            ]
        ),
        "reviewed": (
            review_status_counts["reviewed"]
        ),
        "confirmed": (
            review_status_counts["confirmed"]
        ),
        "dismissed": (
            review_status_counts["dismissed"]
        ),
        "escalated": (
            review_status_counts["escalated"]
        ),
        "risk_distribution": (
            risk_distribution
        ),
        "urgent_pending": urgent_pending,
        "confirmation_rate": (
            confirmation_rate
        ),
        "escalation_rate": (
            escalation_rate
        ),
    }
# ============================================================
# ADMIN METRICS TREND
# ============================================================


@router.get("/admin/metrics/trend")
def get_admin_metrics_trend(
    days: int = 30,
    current_reviewer: Reviewer = Depends(
        require_role(
            "admin",
            "senior_reviewer",
        )
    ),
    db: Session = Depends(get_db),
):
    """
    Return a daily report trend for the ChildSafe dashboard.

    Accessible only to administrators and senior reviewers.

    The result includes every calendar day in the requested
    period, including days with zero reports.
    """

    if days < 1 or days > 365:
        raise HTTPException(
            status_code=422,
            detail=(
                "days must be between 1 and 365."
            ),
        )

    now = datetime.now(timezone.utc)
    today = now.date()

    start_date = (
        today
        - timedelta(days=days - 1)
    )

    period_start = datetime.combine(
        start_date,
        datetime.min.time(),
        tzinfo=timezone.utc,
    )

    # ---------------------------------------------------------
    # Reports created during the period
    # ---------------------------------------------------------

    reports = (
        db.query(Report)
        .filter(
            Report.created_at >= period_start
        )
        .all()
    )

    # ---------------------------------------------------------
    # Initialize every day with zero values
    # ---------------------------------------------------------

    daily_metrics = {}

    for day_offset in range(days):
        current_date = (
            start_date
            + timedelta(days=day_offset)
        )

        daily_metrics[current_date] = {
            "date": current_date.isoformat(),
            "created": 0,
            "confirmed": 0,
            "escalated": 0,
        }

    # ---------------------------------------------------------
    # Aggregate reports by creation date
    # ---------------------------------------------------------

    for report in reports:
        report_date = report.created_at.date()

        if report_date not in daily_metrics:
            continue

        daily_metrics[
            report_date
        ]["created"] += 1

        if report.review_status == "confirmed":
            daily_metrics[
                report_date
            ]["confirmed"] += 1

        if report.review_status == "escalated":
            daily_metrics[
                report_date
            ]["escalated"] += 1

    return list(
        daily_metrics.values()
    )
# ============================================================
# ADMIN REVIEW TREND
# ============================================================


@router.get("/admin/review-trend")
def get_admin_review_trend(
    days: int = 30,
    current_reviewer: Reviewer = Depends(
        require_role(
            "admin",
            "senior_reviewer",
        )
    ),
    db: Session = Depends(get_db),
):
    """
    Return daily human-review decision activity.

    Unlike /admin/metrics/trend, which groups reports by
    report creation date, this endpoint groups review events
    by the date on which the human decision was recorded.

    Accessible only to administrators and senior reviewers.
    """

    if days < 1 or days > 365:
        raise HTTPException(
            status_code=422,
            detail="days must be between 1 and 365.",
        )

    now = datetime.now(timezone.utc)
    today = now.date()

    start_date = (
        today
        - timedelta(days=days - 1)
    )

    period_start = datetime.combine(
        start_date,
        datetime.min.time(),
        tzinfo=timezone.utc,
    )

    # ---------------------------------------------------------
    # Review events in requested period
    # ---------------------------------------------------------

    review_events = (
        db.query(ReportReview)
        .filter(
            ReportReview.created_at >= period_start
        )
        .all()
    )

    # ---------------------------------------------------------
    # Initialize every calendar day
    # ---------------------------------------------------------

    daily_metrics = {}

    for day_offset in range(days):
        current_date = (
            start_date
            + timedelta(days=day_offset)
        )

        daily_metrics[current_date] = {
            "date": current_date.isoformat(),
            "review_events": 0,
            "confirmed": 0,
            "dismissed": 0,
            "escalated": 0,
        }

    # ---------------------------------------------------------
    # Aggregate human-review events
    # ---------------------------------------------------------

    for review in review_events:
        review_date = (
            review.created_at.date()
        )

        if review_date not in daily_metrics:
            continue

        daily_metrics[
            review_date
        ]["review_events"] += 1

        if review.new_status == "confirmed":
            daily_metrics[
                review_date
            ]["confirmed"] += 1

        elif review.new_status == "dismissed":
            daily_metrics[
                review_date
            ]["dismissed"] += 1

        elif review.new_status == "escalated":
            daily_metrics[
                review_date
            ]["escalated"] += 1

    return list(
        daily_metrics.values()
    )
# ============================================================
# GET SINGLE REPORT
# ============================================================


@router.get("/{report_id}")
def get_report(
    report_id: int,
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    report = db.get(
        Report,
        report_id,
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    return {
        "report_id": (
            f"CV-{report.id:06d}"
        ),
        "platform": report.platform,
        "url": report.url,
        "reason": report.reason,
        "description": (
            report.description
        ),
        "status": report.status,
        "risk_level": (
            report.risk_level
        ),
        "risk_score": (
            report.risk_score
        ),
        "review_status": (
            report.review_status
        ),
        "created_at": (
            report.created_at
        ),
        # ChildSafeCV Geo — Geographic information
        "incident_location": report.incident_location,
        "geo_location_text": report.geo_location_text,
        "geo_source": report.geo_source,
        "geo_verification_status": (
            report.geo_verification_status
        ),
    }
@router.patch("/{report_id}/assign")
def assign_report(
    report_id: int,
    assignment: ReportAssignmentCreate,
    current_reviewer: Reviewer = Depends(
        require_role(
            "admin",
            "senior_reviewer",
            "reviewer",
        )
    ),
    db: Session = Depends(get_db),
):
    report = db.get(
        Report,
        report_id,
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    # Regular reviewers can only assign themselves.
    if current_reviewer.role == "reviewer":
        if assignment.reviewer_id != current_reviewer.id:
            raise HTTPException(
                status_code=403,
                detail=(
                    "You can only assign reports "
                    "to yourself."
                ),
            )

    reviewer = db.get(
        Reviewer,
        assignment.reviewer_id,
    )

    if reviewer is None:
        raise HTTPException(
            status_code=404,
            detail="Reviewer not found.",
        )

    if not reviewer.is_active:
        raise HTTPException(
            status_code=409,
            detail="Reviewer is inactive.",
        )

    if reviewer.role not in {
        "reviewer",
        "senior_reviewer",
    }:
        raise HTTPException(
            status_code=400,
            detail=(
                "Report can only be assigned "
                "to a reviewer."
            ),
        )

    # Prevent regular reviewers from taking
    # reports assigned to another reviewer.
    if current_reviewer.role == "reviewer":
        updated = (
            db.query(Report)
            .filter(
                Report.id == report_id,
                (
                    Report.assigned_reviewer_id.is_(None)
                    | (
                        Report.assigned_reviewer_id
                        == current_reviewer.id
                    )
                ),
            )
            .update(
                {
                    Report.assigned_reviewer_id: reviewer.id
                },
                synchronize_session=False,
            )
        )

        if updated != 1:
            db.rollback()

            raise HTTPException(
                status_code=409,
                detail=(
                    "This report is already assigned "
                    "to another reviewer."
                ),
            )

    else:
        report.assigned_reviewer_id = reviewer.id

    db.commit()
    db.refresh(report)

    return {
        "status": "assigned",
        "report_id": (
            f"CV-{report.id:06d}"
        ),
        "assigned_reviewer": {
            "id": reviewer.id,
            "username": reviewer.username,
            "role": reviewer.role,
        },
    }
@router.post(
    "/{report_id}/evidence",
    response_model=ReportEvidenceResponse,
    status_code=201,
)
def create_report_evidence(
    report_id: int,
    evidence_data: ReportEvidenceCreate,
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    report = (
        db.query(Report)
        .filter(
            Report.id == report_id
        )
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    if (
        evidence_data.evidence_type
        not in ALLOWED_EVIDENCE_TYPES
    ):
        raise HTTPException(
            status_code=422,
            detail="Invalid evidence type.",
        )

    evidence = ReportEvidence(
        report_id=report.id,
        evidence_type=(
            evidence_data.evidence_type
        ),
        source_url=(
            evidence_data.source_url
        ),
        platform=(
            evidence_data.platform
        ),
        external_reference=(
            evidence_data.external_reference
        ),
        content_hash=(
            evidence_data.content_hash
        ),
        notes=(
            evidence_data.notes
        ),
        captured_by_reviewer_id=(
            current_reviewer.id
        ),
    )

    db.add(evidence)
    db.commit()
    db.refresh(evidence)

    return evidence

@router.get(
    "/{report_id}/evidence",
    response_model=list[
        ReportEvidenceResponse
    ],
)
def list_report_evidence(
    report_id: int,
    current_reviewer: Reviewer = Depends(
        require_role(
            "reviewer",
            "senior_reviewer",
            "admin",
        )
    ),
    db: Session = Depends(get_db),
):
    report = (
        db.query(Report)
        .filter(
            Report.id == report_id
        )
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    return (
        db.query(ReportEvidence)
        .filter(
            ReportEvidence.report_id
            == report_id
        )
        .order_by(
            ReportEvidence.created_at.asc()
        )
        .all()
    )

# ============================================================
# EXPORTAÇÃO CONFIDENCIAL DE DENÚNCIA EM PDF
# ============================================================

@router.get("/{report_id}/export/pdf")
def export_report_pdf(
    report_id: int,
    current_reviewer: Reviewer = Depends(
        require_role("admin", "senior_reviewer")
    ),
    db: Session = Depends(get_db),
):
    from fastapi.responses import StreamingResponse

    from app.models.report_export_log import ReportExportLog
    from app.services.report_pdf import generate_report_pdf

    report = db.get(Report, report_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    ai_analyses = (
        db.query(ReportAIAnalysis)
        .filter(ReportAIAnalysis.report_id == report_id)
        .order_by(ReportAIAnalysis.created_at.asc())
        .all()
    )

    reviews = (
        db.query(ReportReview)
        .filter(ReportReview.report_id == report_id)
        .order_by(ReportReview.created_at.asc())
        .all()
    )

    actions = (
        db.query(ReportAction)
        .filter(ReportAction.report_id == report_id)
        .order_by(ReportAction.created_at.asc())
        .all()
    )

    evidences = (
        db.query(ReportEvidence)
        .filter(ReportEvidence.report_id == report_id)
        .order_by(ReportEvidence.created_at.asc())
        .all()
    )

    pdf_buffer = generate_report_pdf(
        report,
        ai_analyses=ai_analyses,
        reviews=reviews,
        actions=actions,
        evidences=evidences,
    )

    # Regista que a exportação foi preparada.
    # Não confirma que o download foi concluído.
    export_log = ReportExportLog(
        report_id=report.id,
        reviewer_id=current_reviewer.id,
        export_format="pdf",
    )

    db.add(export_log)
    db.commit()

    filename = f"ChildSafe_CV-{report.id:06d}.pdf"

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
