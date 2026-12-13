import pytest

from app.models.report import Report
from app.models.report_action import ReportAction
from app.models.reviewer import Reviewer
from app.models.institution_review_history import (
    InstitutionReviewHistory,
)
from app.services.auth import hash_password
import json

from datetime import datetime, timezone
from app.models.report_ai_analysis import ReportAIAnalysis
from io import BytesIO

from pypdf import PdfReader

from app.models.report_export_log import ReportExportLog

# ============================================================
# FIXTURES
# ============================================================


@pytest.fixture
def create_account(db_session, client):

    def factory(username, role, is_active=True):
        password = "InstitutionPassword123!"

        account = Reviewer(
            username=username,
            password_hash=hash_password(password),
            role=role,
            is_active=is_active,
        )

        db_session.add(account)
        db_session.commit()
        db_session.refresh(account)

        headers = None

        if is_active:
            response = client.post(
                "/auth/login",
                data={
                    "username": username,
                    "password": password,
                },
            )

            assert response.status_code == 200

            headers = {
                "Authorization": (
                    f"Bearer {response.json()['access_token']}"
                )
            }

        return account, headers

    return factory


@pytest.fixture
def institution_a(create_account):
    return create_account(
        "institution_a",
        "institution_reviewer",
    )


@pytest.fixture
def institution_b(create_account):
    return create_account(
        "institution_b",
        "institution_reviewer",
    )


@pytest.fixture
def senior_account(create_account):
    return create_account(
        "test_senior",
        "senior_reviewer",
    )


@pytest.fixture
def create_report(db_session):

    def factory(
        review_status="escalated",
        risk_level="high",
        immediate_danger=False,
    ):
        report = Report(
            platform="Instagram",
            url="https://example.com/institution-test",
            reason="potential_child_exposure",
            description="Internal test description.",
            source_type="unknown",
            status="received",
            risk_level=risk_level,
            risk_score=80,
            review_status=review_status,
            is_immediate_danger=immediate_danger,
        )

        db_session.add(report)
        db_session.commit()
        db_session.refresh(report)

        return report

    return factory


@pytest.fixture
def escalated_report(create_report):
    return create_report()


@pytest.fixture
def create_referral(client, admin_auth_headers):

    def factory(report_id, recipient_id, headers=None):
        return client.post(
            f"/reports/{report_id}/actions",
            headers=(
                headers
                if headers is not None
                else admin_auth_headers
            ),
            json={
                "action_type": "institution_referral",
                "recipient_reviewer_id": recipient_id,
                "notes": "Confidential internal notes.",
            },
        )

    return factory


@pytest.fixture
def referral(
    create_referral,
    escalated_report,
    institution_a,
):
    account, _ = institution_a

    response = create_referral(
        escalated_report.id,
        account.id,
    )

    assert response.status_code == 201, response.text

    return response.json()


# ============================================================
# ACCOUNT CREATION AND RECIPIENTS
# ============================================================


def test_admin_can_create_institution_account(
    client,
    admin_auth_headers,
):
    response = client.post(
        "/auth/reviewers",
        headers=admin_auth_headers,
        json={
            "username": "new_institution",
            "password": "InstitutionPassword123!",
            "role": "institution_reviewer",
        },
    )

    assert response.status_code in {200, 201}

    login = client.post(
        "/auth/login",
        data={
            "username": "new_institution",
            "password": "InstitutionPassword123!",
        },
    )

    assert login.status_code == 200

    me = client.get(
        "/auth/me",
        headers={
            "Authorization": (
                f"Bearer {login.json()['access_token']}"
            )
        },
    )

    assert me.status_code == 200
    assert me.json()["role"] == "institution_reviewer"


def test_list_active_institution_recipients(
    client,
    admin_auth_headers,
    institution_a,
    institution_b,
    create_account,
):
    inactive, _ = create_account(
        "inactive_institution",
        "institution_reviewer",
        is_active=False,
    )

    response = client.get(
        "/institution/recipients",
        headers=admin_auth_headers,
    )

    assert response.status_code == 200

    ids = {
        item["id"]
        for item in response.json()
    }

    assert ids == {
        institution_a[0].id,
        institution_b[0].id,
    }

    assert inactive.id not in ids


def test_senior_can_list_recipients(
    client,
    senior_account,
):
    _, headers = senior_account

    response = client.get(
        "/institution/recipients",
        headers=headers,
    )

    assert response.status_code == 200


def test_institution_cannot_list_recipients(
    client,
    institution_a,
):
    _, headers = institution_a

    response = client.get(
        "/institution/recipients",
        headers=headers,
    )

    assert response.status_code == 403


# ============================================================
# REFERRAL CREATION
# ============================================================


def test_admin_can_create_referral(
    referral,
    institution_a,
    db_session,
):
    account, _ = institution_a

    assert referral["recipient_reviewer_id"] == account.id
    assert referral["institution_review_status"] == "pending"

    history = (
        db_session.query(InstitutionReviewHistory)
        .filter_by(report_action_id=referral["id"])
        .all()
    )

    assert len(history) == 1
    assert history[0].previous_status is None
    assert history[0].new_status == "pending"


def test_senior_can_create_referral(
    create_referral,
    escalated_report,
    institution_a,
    senior_account,
):
    account, _ = institution_a
    _, headers = senior_account

    response = create_referral(
        escalated_report.id,
        account.id,
        headers=headers,
    )

    assert response.status_code == 201


def test_reviewer_cannot_create_referral(
    create_referral,
    escalated_report,
    institution_a,
    auth_headers,
):
    account, _ = institution_a

    response = create_referral(
        escalated_report.id,
        account.id,
        headers=auth_headers,
    )

    assert response.status_code == 403


def test_invalid_recipient_is_rejected(
    create_referral,
    escalated_report,
):
    response = create_referral(
        escalated_report.id,
        999999,
    )

    assert response.status_code == 422


def test_inactive_recipient_is_rejected(
    create_referral,
    escalated_report,
    create_account,
):
    account, _ = create_account(
        "inactive_recipient",
        "institution_reviewer",
        is_active=False,
    )

    response = create_referral(
        escalated_report.id,
        account.id,
    )

    assert response.status_code == 422


def test_non_institution_recipient_is_rejected(
    create_referral,
    escalated_report,
    reviewer_user,
):
    response = create_referral(
        escalated_report.id,
        reviewer_user.id,
    )

    assert response.status_code == 422


def test_non_escalated_report_cannot_be_referred(
    create_referral,
    create_report,
    institution_a,
):
    report = create_report(
        review_status="confirmed",
    )

    account, _ = institution_a

    response = create_referral(
        report.id,
        account.id,
    )

    assert response.status_code == 409


# ============================================================
# INSTITUTIONAL DATA ISOLATION
# ============================================================


def test_institution_sees_only_own_reports(
    client,
    referral,
    institution_a,
    institution_b,
):
    _, headers_a = institution_a
    _, headers_b = institution_b

    response_a = client.get(
        "/institution/reports",
        headers=headers_a,
    )

    response_b = client.get(
        "/institution/reports",
        headers=headers_b,
    )

    assert response_a.status_code == 200
    assert response_b.status_code == 200

    assert len(response_a.json()) == 1
    assert response_a.json()[0]["action_id"] == referral["id"]

    assert response_b.json() == []


def test_institution_can_open_own_report(
    client,
    referral,
    institution_a,
):
    _, headers = institution_a

    response = client.get(
        f"/institution/reports/{referral['id']}",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["action_id"] == referral["id"]
    assert data["institution_review_status"] == "pending"

        # Report information
    assert "description" in data
    assert "source_type" in data
    assert "source_channel" in data
    assert "source_reference" in data
    assert "review_status" in data

    # Geographic information
    assert "incident_location" in data
    assert "incident_at" in data
    assert "geo_latitude" in data
    assert "geo_longitude" in data
    assert "geo_location_text" in data
    assert "geo_source" in data
    assert "geo_source_url" in data
    assert "geo_coordinate_type" in data
    assert "geo_verification_status" in data

    # Automated detection
    assert "detection_confidence" in data
    assert "detection_signal_score" in data
    assert "detection_signals" in data
    assert "detection_source" in data

    # AI assessment
    assert "ai_assessment" in data
    assert "risk_comparison" in data
    assert "notes" not in data
    assert "reporter_location" not in data
    assert "created_by_reviewer_id" not in data

    assert "Confidential internal notes." not in response.text


def test_institution_cannot_open_another_report(
    client,
    referral,
    institution_b,
):
    _, headers = institution_b

    response = client.get(
        f"/institution/reports/{referral['id']}",
        headers=headers,
    )

    assert response.status_code == 404


def test_institution_cannot_update_another_report(
    client,
    referral,
    institution_b,
):
    _, headers = institution_b

    response = client.patch(
        f"/institution/reports/{referral['id']}/review",
        headers=headers,
        json={
            "status": "under_review",
        },
    )

    assert response.status_code == 404


def test_institution_cannot_read_another_history(
    client,
    referral,
    institution_b,
):
    _, headers = institution_b

    response = client.get(
        f"/institution/reports/{referral['id']}/history",
        headers=headers,
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "endpoint",
    [
        "/reports/",
        "/reports/review-queue",
        "/reports/admin/metrics",
        "/reports/admin/metrics/trend",
        "/reports/admin/review-trend",
        "/auth/reviewers",
    ],
)
def test_institution_cannot_access_internal_endpoints(
    client,
    institution_a,
    endpoint,
):
    _, headers = institution_a

    response = client.get(
        endpoint,
        headers=headers,
    )

    assert response.status_code == 403


def test_institution_cannot_access_internal_report(
    client,
    escalated_report,
    institution_a,
):
    _, headers = institution_a

    response = client.get(
        f"/reports/{escalated_report.id}",
        headers=headers,
    )

    assert response.status_code == 403


def test_institution_cannot_change_internal_review(
    client,
    escalated_report,
    institution_a,
):
    _, headers = institution_a

    response = client.patch(
        f"/reports/{escalated_report.id}/review",
        headers=headers,
        json={
            "new_status": "confirmed",
            "decision": "confirmed",
            "notes": "Unauthorized internal review.",
        },
    )

    assert response.status_code == 403


# ============================================================
# INSTITUTIONAL REVIEW WORKFLOW
# ============================================================


def test_complete_institutional_review(
    client,
    referral,
    institution_a,
    escalated_report,
    db_session,
):
    _, headers = institution_a

    for status in [
        "under_review",
        "reviewed",
        "confirmed",
    ]:
        response = client.patch(
            f"/institution/reports/{referral['id']}/review",
            headers=headers,
            json={
                "status": status,
                "notes": f"Institutional status: {status}",
            },
        )

        assert response.status_code == 200, response.text

        assert (
            response.json()["institution_review_status"]
            == status
        )

        assert (
            response.json()["institution_reviewed_at"]
            is not None
        )

    db_session.expire_all()

    report = db_session.get(
        Report,
        escalated_report.id,
    )

    action = db_session.get(
        ReportAction,
        referral["id"],
    )

    assert report.review_status == "escalated"
    assert action.institution_review_status == "confirmed"

    response = client.get(
        f"/institution/reports/{referral['id']}/history",
        headers=headers,
    )

    assert response.status_code == 200

    history = response.json()

    assert [
        item["new_status"]
        for item in history
    ] == [
        "pending",
        "under_review",
        "reviewed",
        "confirmed",
    ]

    assert [
        item["previous_status"]
        for item in history
    ] == [
        None,
        "pending",
        "under_review",
        "reviewed",
    ]


def test_invalid_review_transition(
    client,
    referral,
    institution_a,
):
    _, headers = institution_a

    response = client.patch(
        f"/institution/reports/{referral['id']}/review",
        headers=headers,
        json={
            "status": "confirmed",
        },
    )

    assert response.status_code == 409


def test_admin_can_read_institutional_history(
    client,
    referral,
    admin_auth_headers,
):
    response = client.get(
        f"/institution/reports/{referral['id']}/history",
        headers=admin_auth_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["new_status"] == "pending"
    assert "reviewer_id" in response.json()[0]


def test_senior_can_read_institutional_history(
    client,
    referral,
    senior_account,
):
    _, headers = senior_account

    response = client.get(
        f"/institution/reports/{referral['id']}/history",
        headers=headers,
    )

    assert response.status_code == 200


def test_admin_cannot_update_institutional_review(
    client,
    referral,
    admin_auth_headers,
):
    response = client.patch(
        f"/institution/reports/{referral['id']}/review",
        headers=admin_auth_headers,
        json={
            "status": "under_review",
        },
    )

    assert response.status_code == 403


def test_senior_cannot_update_institutional_review(
    client,
    referral,
    senior_account,
):
    _, headers = senior_account

    response = client.patch(
        f"/institution/reports/{referral['id']}/review",
        headers=headers,
        json={
            "status": "under_review",
        },
    )

    assert response.status_code == 403


# ============================================================
# INSTITUTIONAL METRICS
# ============================================================


def test_institution_metrics_are_isolated(
    client,
    referral,
    institution_a,
    institution_b,
):
    _, headers_a = institution_a
    _, headers_b = institution_b

    response_a = client.get(
        "/institution/metrics",
        headers=headers_a,
    )

    response_b = client.get(
        "/institution/metrics",
        headers=headers_b,
    )

    assert response_a.status_code == 200
    assert response_b.status_code == 200

    metrics_a = response_a.json()
    metrics_b = response_b.json()

    assert metrics_a["total_escalated"] == 1
    assert metrics_a["pending"] == 1
    assert metrics_a["confirmed"] == 0
    assert metrics_a["confirmation_rate"] == 0.0
    assert metrics_a["risk_distribution"]["high"] == 1

    assert metrics_b["total_escalated"] == 0
    assert metrics_b["pending"] == 0
    assert metrics_b["confirmed"] == 0
    assert metrics_b["confirmation_rate"] == 0.0

    assert sum(
        metrics_b["risk_distribution"].values()
    ) == 0


def test_urgent_pending_metrics(
    client,
    create_report,
    create_referral,
    institution_a,
):
    account, headers = institution_a

    report = create_report(
        risk_level="critical",
        immediate_danger=True,
    )

    referral_response = create_referral(
        report.id,
        account.id,
    )

    assert referral_response.status_code == 201

    response = client.get(
        "/institution/metrics",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["urgent_pending"] == 1


def test_confirmation_rate_after_review(
    client,
    referral,
    institution_a,
):
    _, headers = institution_a

    for status in [
        "under_review",
        "reviewed",
        "confirmed",
    ]:
        response = client.patch(
            f"/institution/reports/{referral['id']}/review",
            headers=headers,
            json={"status": status},
        )

        assert response.status_code == 200

    response = client.get(
        "/institution/metrics",
        headers=headers,
    )

    assert response.status_code == 200

    metrics = response.json()

    assert metrics["total_escalated"] == 1
    assert metrics["pending"] == 0
    assert metrics["confirmed"] == 1
    assert metrics["confirmation_rate"] == 100.0

    # ============================================================
# DUPLICATE REFERRALS
# ============================================================


def test_duplicate_institutional_referral_is_rejected(
    referral,
    create_referral,
    escalated_report,
    institution_a,
):
    account, _ = institution_a

    response = create_referral(
        escalated_report.id,
        account.id,
    )

    assert response.status_code == 409


def test_same_report_can_be_referred_to_multiple_institutions(
    client,
    referral,
    create_referral,
    escalated_report,
    institution_a,
    institution_b,
):
    _, headers_a = institution_a
    account_b, headers_b = institution_b

    response = create_referral(
        escalated_report.id,
        account_b.id,
    )

    assert response.status_code == 201

    referral_b = response.json()

    assert referral_b["id"] != referral["id"]

    response = client.patch(
        f"/institution/reports/{referral['id']}/review",
        headers=headers_a,
        json={"status": "under_review"},
    )

    assert response.status_code == 200

    response_b = client.get(
        f"/institution/reports/{referral_b['id']}",
        headers=headers_b,
    )

    assert response_b.status_code == 200

    assert (
        response_b.json()["institution_review_status"]
        == "pending"
    )


def test_deactivated_institution_loses_access(
    client,
    referral,
    institution_a,
    db_session,
):
    account, headers = institution_a

    account.is_active = False
    db_session.commit()

    response = client.get(
        "/institution/reports",
        headers=headers,
    )

    assert response.status_code in {401, 403}


def test_cancelled_referral_is_not_visible(
    client,
    referral,
    institution_a,
    db_session,
):
    _, headers = institution_a

    action = db_session.get(
        ReportAction,
        referral["id"],
    )

    action.status = "cancelled"
    db_session.commit()

    response = client.get(
        "/institution/reports",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == []

    detail = client.get(
        f"/institution/reports/{referral['id']}",
        headers=headers,
    )

    assert detail.status_code == 404

    metrics = client.get(
        "/institution/metrics",
        headers=headers,
    )

    assert metrics.status_code == 200
    assert metrics.json()["total_escalated"] == 0

def test_institution_report_geographic_information(
    client,
    db_session,
    referral,
    escalated_report,
    institution_a,
):
    _, headers = institution_a

    escalated_report.incident_location = "Mindelo"
    escalated_report.geo_latitude = 16.886
    escalated_report.geo_longitude = -24.988
    escalated_report.geo_location_text = "Mindelo, São Vicente, Cabo Verde"
    escalated_report.geo_source = "manual"
    escalated_report.geo_verification_status = "verified"

    escalated_report.reporter_location = "Confidential reporter location"

    db_session.commit()

    response = client.get(
        f"/institution/reports/{referral['id']}",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["incident_location"] == "Mindelo"
    assert data["geo_latitude"] == 16.886
    assert data["geo_longitude"] == -24.988

    assert data["geo_location_text"] == (
        "Mindelo, São Vicente, Cabo Verde"
    )

    assert data["geo_source"] == "manual"
    assert data["geo_verification_status"] == "verified"

    assert "reporter_location" not in data
    assert "Confidential reporter location" not in response.text

def test_institution_report_latest_ai_assessment(
    client,
    db_session,
    referral,
    escalated_report,
    institution_a,
):
    _, headers = institution_a

    older_analysis = ReportAIAnalysis(
        report_id=escalated_report.id,
        model="test-model",
        level="medium",
        score=40,
        reasons=json.dumps(["Older assessment"]),
        created_at=datetime(
            2026, 1, 1, tzinfo=timezone.utc
        ),
    )

    latest_analysis = ReportAIAnalysis(
        report_id=escalated_report.id,
        model="test-model",
        level="high",
        score=85,
        reasons=json.dumps(["Latest assessment"]),
        created_at=datetime(
            2026, 1, 2, tzinfo=timezone.utc
        ),
    )

    db_session.add_all([
        older_analysis,
        latest_analysis,
    ])

    db_session.commit()

    response = client.get(
        f"/institution/reports/{referral['id']}",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["ai_assessment"]["level"] == "high"
    assert data["ai_assessment"]["score"] == 85

    assert "Latest assessment" in (
        data["ai_assessment"]["reasons"]
    )

    assert "Older assessment" not in response.text

    assert "relationship" in data["risk_comparison"]
    assert "needs_attention" in data["risk_comparison"]

def test_institution_report_list_remains_minimal(
    client,
    referral,
    institution_a,
):
    _, headers = institution_a

    response = client.get(
        "/institution/reports",
        headers=headers,
    )

    assert response.status_code == 200

    reports = response.json()

    assert len(reports) == 1

    data = reports[0]

    assert data["action_id"] == referral["id"]

    excluded_fields = {
        "description",
        "incident_location",
        "reporter_location",
        "geo_latitude",
        "geo_longitude",
        "geo_location_text",
        "detection_signals",
        "ai_assessment",
        "risk_comparison",
        "created_by_reviewer_id",
    }

    assert excluded_fields.isdisjoint(data)

    assert "Confidential internal notes." not in response.text

# ============================================================
# INSTITUTIONAL PDF EXPORT
# ============================================================


def test_institution_can_export_own_report(
    client,
    db_session,
    referral,
    institution_a,
    escalated_report,
):
    account, headers = institution_a

    response = client.get(
        f"/institution/reports/{referral['id']}/export/pdf",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    assert response.content.startswith(b"%PDF")

    assert (
        f"ChildSafe_CV-{escalated_report.id:06d}_Institution.pdf"
        in response.headers["content-disposition"]
    )

    reader = PdfReader(BytesIO(response.content))

    text = "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )

    assert f"CV-{escalated_report.id:06d}" in text
    assert "institution_a" in text
    assert "INSTITUTION ASSIGNMENT" in text
    assert "Institutional Review History" in text
    assert "CONFIDENCIAL" in text

    export_logs = (
        db_session.query(ReportExportLog)
        .filter(
            ReportExportLog.report_id == escalated_report.id,
            ReportExportLog.reviewer_id == account.id,
            ReportExportLog.export_format == "pdf",
        )
        .all()
    )

    assert len(export_logs) == 1


def test_institution_cannot_export_other_institution_report(
    client,
    db_session,
    referral,
    institution_b,
):
    account, headers = institution_b

    response = client.get(
        f"/institution/reports/{referral['id']}/export/pdf",
        headers=headers,
    )

    assert response.status_code == 404

    assert (
        db_session.query(ReportExportLog)
        .filter(
            ReportExportLog.reviewer_id == account.id,
        )
        .count()
        == 0
    )


def test_institution_cannot_export_cancelled_referral(
    client,
    db_session,
    referral,
    institution_a,
):
    account, headers = institution_a

    action = db_session.get(
        ReportAction,
        referral["id"],
    )

    action.status = "cancelled"
    db_session.commit()

    response = client.get(
        f"/institution/reports/{referral['id']}/export/pdf",
        headers=headers,
    )

    assert response.status_code == 404

    assert (
        db_session.query(ReportExportLog)
        .filter(
            ReportExportLog.reviewer_id == account.id,
        )
        .count()
        == 0
    )


def test_unauthenticated_user_cannot_export_institution_report(
    client,
    referral,
):
    response = client.get(
        f"/institution/reports/{referral['id']}/export/pdf",
    )

    assert response.status_code == 401


def test_institution_cannot_use_internal_pdf_endpoint(
    client,
    institution_a,
    escalated_report,
):
    _, headers = institution_a

    response = client.get(
        f"/reports/{escalated_report.id}/export/pdf",
        headers=headers,
    )

    assert response.status_code == 403


def test_institution_pdf_excludes_confidential_information(
    client,
    db_session,
    referral,
    institution_a,
    institution_b,
    escalated_report,
    create_referral,
):
    _, headers = institution_a
    other_account, _ = institution_b

    escalated_report.reporter_location = (
        "PRIVATE_REPORTER_LOCATION_TEST"
    )

    db_session.commit()

    other_referral = create_referral(
        escalated_report.id,
        other_account.id,
    )

    assert other_referral.status_code == 201

    response = client.get(
        f"/institution/reports/{referral['id']}/export/pdf",
        headers=headers,
    )

    assert response.status_code == 200

    reader = PdfReader(BytesIO(response.content))

    text = "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )

    assert "institution_a" in text
    assert "institution_b" not in text

    assert "PRIVATE_REPORTER_LOCATION_TEST" not in text
    assert "Confidential internal notes." not in text
    assert "Reporter location" not in text
    assert "Assigned reviewer" not in text
    assert "Human Review History" not in text
    assert "Case Action History" not in text
    assert "Evidence Metadata" not in text
    assert "School signals" not in text

def test_institution_pdf_contains_geography_and_latest_ai(
    client,
    db_session,
    referral,
    institution_a,
    escalated_report,
):
    _, headers = institution_a

    escalated_report.geo_location_text = "Mindelo"
    escalated_report.geo_latitude = 16.886
    escalated_report.geo_longitude = -24.988
    escalated_report.geo_source = "publication_text"
    escalated_report.geo_verification_status = "pending"

    older_analysis = ReportAIAnalysis(
        report_id=escalated_report.id,
        model="test-model",
        level="medium",
        score=40,
        reasons=json.dumps(["OLDER_AI_REASON_TEST"]),
        created_at=datetime(
            2026, 1, 1, tzinfo=timezone.utc
        ),
    )

    latest_analysis = ReportAIAnalysis(
        report_id=escalated_report.id,
        model="test-model",
        level="high",
        score=85,
        reasons=json.dumps(["LATEST_AI_REASON_TEST"]),
        created_at=datetime(
            2026, 1, 2, tzinfo=timezone.utc
        ),
    )

    db_session.add_all([
        older_analysis,
        latest_analysis,
    ])

    db_session.commit()

    response = client.get(
        f"/institution/reports/{referral['id']}/export/pdf",
        headers=headers,
    )

    assert response.status_code == 200

    reader = PdfReader(BytesIO(response.content))

    text = "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )

    assert "Mindelo" in text
    assert "16.886" in text
    assert "-24.988" in text
    assert "publication_text" in text
    assert "LATEST_AI_REASON_TEST" in text
    assert "OLDER_AI_REASON_TEST" not in text
    assert "85" in text
    assert "AVISO:" in text