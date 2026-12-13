from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.core.database import Base
from app.api.reports import get_db as reports_get_db
from app.api.auth import get_db as auth_get_db
from app.main import app

from app.models.report import Report
from app.models.report_review import ReportReview
from app.models.reviewer import Reviewer
from app.services.auth import hash_password


@pytest.mark.parametrize(
    "first_action",
    ["automatic", "manual"],
)
def test_concurrent_report_assignment(
    tmp_path,
    monkeypatch,
    first_action,
):
    database_path = tmp_path / "concurrency.db"

    engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={
            "check_same_thread": False,
            "timeout": 30,
        },
        poolclass=NullPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(
        dbapi_connection,
        connection_record,
    ):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    SessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    def override_get_db():
        db = SessionLocal()

        try:
            yield db
        finally:
            db.close()

    monkeypatch.setitem(
        app.dependency_overrides,
        reports_get_db,
        override_get_db,
    )

    monkeypatch.setitem(
        app.dependency_overrides,
        auth_get_db,
        override_get_db,
    )

    Base.metadata.create_all(bind=engine)

    barrier = Barrier(2, timeout=20)

    @event.listens_for(engine, "before_cursor_execute")
    def synchronize_assignments(
        conn,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        normalized = " ".join(
            statement.lower().split()
        )

        if normalized.startswith(
            "update reports set assigned_reviewer_id"
        ):
            barrier.wait()

    try:
        with SessionLocal() as db:
            reviewer_a = Reviewer(
                username="concurrent_a",
                password_hash=hash_password(
                    "ConcurrentA123!"
                ),
                role="reviewer",
                is_active=True,
            )

            reviewer_b = Reviewer(
                username="concurrent_b",
                password_hash=hash_password(
                    "ConcurrentB123!"
                ),
                role="reviewer",
                is_active=True,
            )

            db.add_all([reviewer_a, reviewer_b])
            db.commit()

            reviewer_a_id = reviewer_a.id
            reviewer_b_id = reviewer_b.id

        with TestClient(app) as client:

            def login(username, password):
                response = client.post(
                    "/auth/login",
                    data={
                        "username": username,
                        "password": password,
                    },
                )

                assert response.status_code == 200

                return {
                    "Authorization": (
                        "Bearer "
                        + response.json()["access_token"]
                    ),
                }

            headers_a = login(
                "concurrent_a",
                "ConcurrentA123!",
            )

            headers_b = login(
                "concurrent_b",
                "ConcurrentB123!",
            )

            created = client.post(
                "/reports/",
                json={
                    "platform": "Instagram",
                    "url": (
                        "https://example.com/"
                        "concurrent-assignment"
                    ),
                    "reason": (
                        "potential_child_exposure"
                    ),
                    "description": (
                        "Concurrent assignment test."
                    ),
                },
            )

            assert created.status_code == 200

            report_id = int(
                created.json()["report_id"]
                .replace("CV-", "")
            )

            def automatic_assignment(headers):
                return client.patch(
                    f"/reports/{report_id}/review",
                    headers=headers,
                    json={
                        "new_status": "under_review",
                        "decision": "review_started",
                        "notes": "Concurrent review.",
                    },
                )

            def first_request():
                if first_action == "manual":
                    return client.patch(
                        f"/reports/{report_id}/assign",
                        headers=headers_a,
                        json={
                            "reviewer_id": reviewer_a_id,
                        },
                    )

                return automatic_assignment(
                    headers_a
                )

            with ThreadPoolExecutor(
                max_workers=2
            ) as executor:

                future_a = executor.submit(
                    first_request
                )

                future_b = executor.submit(
                    automatic_assignment,
                    headers_b,
                )

                response_a = future_a.result(
                    timeout=60
                )

                response_b = future_b.result(
                    timeout=60
                )

            responses = [
                response_a,
                response_b,
            ]

            assert sorted(
                response.status_code
                for response in responses
            ) == [200, 409], [
                response.text
                for response in responses
            ]

            winner_id = (
                reviewer_a_id
                if response_a.status_code == 200
                else reviewer_b_id
            )

            with SessionLocal() as db:
                report = db.get(
                    Report,
                    report_id,
                )

                assert (
                    report.assigned_reviewer_id
                    == winner_id
                )

                reviews = (
                    db.query(ReportReview)
                    .filter(
                        ReportReview.report_id
                        == report_id
                    )
                    .all()
                )

                if (
                    first_action == "manual"
                    and winner_id == reviewer_a_id
                ):
                    assert len(reviews) == 0
                    assert report.review_status == "pending"

                else:
                    assert len(reviews) == 1
                    assert report.review_status == "under_review"

                    expected_username = (
                        "concurrent_a"
                        if winner_id == reviewer_a_id
                        else "concurrent_b"
                    )

                    assert (
                        reviews[0].reviewer
                        == expected_username
                    )

    finally:
        engine.dispose()