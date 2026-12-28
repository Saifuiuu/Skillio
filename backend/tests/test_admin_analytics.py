"""Admin analytics endpoint coverage (read-only, aggregate-only, admin-only)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.security import hash_password
from app.models.aggregation import (
    AggregatedJob,
    AggregatedJobSource,
    AggregationRun,
    AggregationSourceRecord,
)
from app.models.application import Application, ApplicationStatus
from app.models.job import (
    Job,
    JobCategory,
    JobSource,
    JobStatus,
    JobType,
    WorkMode,
)
from app.models.resume import ExtractionStatus, ParseStatus, Resume, ResumeStatus
from app.models.user import Role, User, UserStatus
from app.services.skill_extractor import extract_skills_from_text

_ENDPOINTS = (
    "/admin/analytics/overview",
    "/admin/analytics/applications",
    "/admin/analytics/skills",
    "/admin/analytics/scraper-health",
)


def _uid() -> str:
    return uuid.uuid4().hex[:8]


def _make_user(
    db_session,
    *,
    role: Role = Role.candidate,
    status: UserStatus = UserStatus.active,
    password: str = "Password1!",
) -> User:
    user = User(
        email=f"analytics-{role.value}-{_uid()}@example.com",
        full_name=f"Analytics {role.value}",
        password_hash=hash_password(password),
        role=role,
        status=status,
        auth_provider="local",
        email_verified=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _login(client, email: str, password: str = "Password1!") -> None:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 204


def _make_job(
    db_session,
    employer: User,
    *,
    title: str | None = None,
    category: JobCategory = JobCategory.backend,
    status: JobStatus = JobStatus.active,
    skills: list[str] | None = None,
) -> Job:
    job = Job(
        employer_id=employer.id,
        title=title or f"Engineer {_uid()}",
        company_name="Analytics Corp",
        description="Build reliable systems.",
        location="Remote",
        job_type=JobType.full_time,
        work_mode=WorkMode.remote,
        category=category,
        experience_min_years=1,
        experience_max_years=4,
        currency="PKR",
        skills=skills if skills is not None else [],
        source=JobSource.employer_posted,
        status=status,
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    return job


def _make_resume(
    db_session,
    candidate: User,
    *,
    skills: list[str] | None = None,
    status: ResumeStatus = ResumeStatus.active,
    parse_status: ParseStatus = ParseStatus.ok,
) -> Resume:
    resume = Resume(
        candidate_id=candidate.id,
        title=f"CV {_uid()}",
        original_filename="cv.pdf",
        stored_filename=f"{uuid.uuid4().hex}.pdf",
        content_type="application/pdf",
        file_size_bytes=128,
        extraction_status=ExtractionStatus.ok,
        status=status,
        parse_status=parse_status,
        parsed_data={"skills": skills} if skills is not None else None,
    )
    db_session.add(resume)
    db_session.commit()
    db_session.refresh(resume)
    return resume


def _make_application(
    db_session,
    job: Job,
    candidate: User,
    resume: Resume,
    *,
    status: ApplicationStatus = ApplicationStatus.applied,
    created_at: datetime | None = None,
) -> Application:
    app = Application(
        job_id=job.id,
        candidate_id=candidate.id,
        resume_id=resume.id,
        status=status,
    )
    if created_at is not None:
        app.created_at = created_at
    db_session.add(app)
    db_session.commit()
    db_session.refresh(app)
    return app


def _skill_map(payload: dict) -> dict[str, dict]:
    return {item["skill"]: item for item in payload["items"]}


def _category_map(payload: dict) -> dict[str, int]:
    return {item["category"]: item["count"] for item in payload["by_category"]}


# --- authz & PII checks ---


@pytest.mark.parametrize("path", _ENDPOINTS)
def test_analytics_unauthenticated_401(client, path):
    client.cookies.clear()
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("path", _ENDPOINTS)
@pytest.mark.parametrize("role", [Role.candidate, Role.employer, Role.interviewer])
def test_analytics_non_admin_403(client, db_session, path, role):
    user = _make_user(db_session, role=role)
    _login(client, user.email)
    assert client.get(path).status_code == 403


def test_analytics_empty_data_and_no_pii(client, db_session):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    overview = client.get("/admin/analytics/overview")
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["users_by_role"]["admin"] >= 1
    assert ov["users_by_status"]["active"] >= 1
    assert ov["total_users"] == sum(ov["users_by_role"].values())
    assert ov["total_platform_jobs"] == sum(ov["jobs_by_status"].values())
    assert "total_applications" in ov
    assert "active_resumes" in ov
    assert admin.email not in overview.text
    assert str(admin.id) not in overview.text
    assert (admin.full_name or "") not in overview.text

    apps = client.get("/admin/analytics/applications")
    assert apps.status_code == 200
    ab = apps.json()
    assert ab["days"] is None
    assert ab["total_applications"] == sum(ab["by_status"].values())
    assert isinstance(ab["by_category"], list)
    assert admin.email not in apps.text

    skills = client.get("/admin/analytics/skills")
    assert skills.status_code == 200
    sb = skills.json()
    assert sb["source"] == "platform"
    assert sb["limit"] == 15
    assert sb["total_skills"] >= 0
    assert isinstance(sb["items"], list)
    assert admin.email not in skills.text

    scraper = client.get("/admin/analytics/scraper-health")
    assert scraper.status_code == 200
    hb = scraper.json()
    assert isinstance(hb["missing_fields"], list)
    assert hb["total_sources"] == len(hb["sources"])
    assert admin.email not in scraper.text


# --- /overview ---


def test_overview_counts_delta(client, db_session):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    before = client.get("/admin/analytics/overview").json()

    cand_active = _make_user(db_session, role=Role.candidate, status=UserStatus.active)
    emp_pending = _make_user(
        db_session, role=Role.employer, status=UserStatus.pending_verification
    )
    job_open = _make_job(db_session, emp_pending, status=JobStatus.active)
    _make_job(db_session, emp_pending, status=JobStatus.closed_filled)
    _make_job(db_session, emp_pending, status=JobStatus.inactive)
    active_cv = _make_resume(db_session, cand_active, status=ResumeStatus.active)
    _make_resume(db_session, cand_active, status=ResumeStatus.archived)
    _make_application(db_session, job_open, cand_active, active_cv)

    # Aggregated jobs must NOT be counted as platform jobs
    db_session.add(
        AggregatedJob(
            fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
            title="External Role",
            company_name="External Co",
            description="Not a platform job",
            location="Remote",
            apply_url="https://example.com/apply",
            status="active",
        )
    )
    db_session.commit()

    after = client.get("/admin/analytics/overview").json()
    assert after["total_users"] - before["total_users"] == 2
    assert after["users_by_role"]["candidate"] - before["users_by_role"]["candidate"] == 1
    assert after["users_by_role"]["employer"] - before["users_by_role"]["employer"] == 1
    assert after["users_by_status"]["active"] - before["users_by_status"]["active"] == 1
    assert (
        after["users_by_status"]["pending_verification"]
        - before["users_by_status"]["pending_verification"]
        == 1
    )
    assert after["total_platform_jobs"] - before["total_platform_jobs"] == 3
    assert after["jobs_by_status"]["active"] - before["jobs_by_status"]["active"] == 1
    assert (
        after["jobs_by_status"]["closed_filled"]
        - before["jobs_by_status"]["closed_filled"]
        == 1
    )
    assert after["jobs_by_status"]["inactive"] - before["jobs_by_status"]["inactive"] == 1
    assert after["total_applications"] - before["total_applications"] == 1
    assert after["active_resumes"] - before["active_resumes"] == 1


# --- /applications ---


def test_applications_days_filter_status_and_category(client, db_session):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    assert client.get("/admin/analytics/applications?days=14").status_code == 422

    before_all = client.get("/admin/analytics/applications").json()
    before_7 = client.get("/admin/analytics/applications?days=7").json()
    before_30 = client.get("/admin/analytics/applications?days=30").json()
    before_90 = client.get("/admin/analytics/applications?days=90").json()

    emp = _make_user(db_session, role=Role.employer)
    cand = _make_user(db_session, role=Role.candidate)
    cv = _make_resume(db_session, cand)
    be_job = _make_job(db_session, emp, category=JobCategory.backend)
    fe_job = _make_job(db_session, emp, category=JobCategory.frontend)
    ops_job = _make_job(db_session, emp, category=JobCategory.devops)

    now = datetime.now(UTC)
    _make_application(
        db_session,
        be_job,
        cand,
        cv,
        status=ApplicationStatus.applied,
        created_at=now - timedelta(days=2),
    )
    _make_application(
        db_session,
        fe_job,
        cand,
        cv,
        status=ApplicationStatus.shortlisted,
        created_at=now - timedelta(days=20),
    )
    _make_application(
        db_session,
        ops_job,
        cand,
        cv,
        status=ApplicationStatus.rejected,
        created_at=now - timedelta(days=60),
    )

    after_all_res = client.get("/admin/analytics/applications")
    after_7_res = client.get("/admin/analytics/applications?days=7")
    after_30_res = client.get("/admin/analytics/applications?days=30")
    after_90_res = client.get("/admin/analytics/applications?days=90")
    assert after_all_res.status_code == 200
    assert after_7_res.status_code == 200
    assert after_30_res.status_code == 200
    assert after_90_res.status_code == 200
    after_all = after_all_res.json()
    after_7 = after_7_res.json()
    after_30 = after_30_res.json()
    after_90 = after_90_res.json()

    assert after_all["days"] is None
    assert after_7["days"] == 7
    assert after_30["days"] == 30
    assert after_90["days"] == 90

    assert after_all["total_applications"] - before_all["total_applications"] == 3
    assert after_7["total_applications"] - before_7["total_applications"] == 1
    assert after_30["total_applications"] - before_30["total_applications"] == 2
    assert after_90["total_applications"] - before_90["total_applications"] == 3

    assert after_all["by_status"]["applied"] - before_all["by_status"]["applied"] == 1
    assert (
        after_all["by_status"]["shortlisted"] - before_all["by_status"]["shortlisted"]
        == 1
    )
    assert after_all["by_status"]["rejected"] - before_all["by_status"]["rejected"] == 1

    before_cats = _category_map(before_all)
    after_cats = _category_map(after_all)
    assert after_cats.get("backend", 0) - before_cats.get("backend", 0) == 1
    assert after_cats.get("frontend", 0) - before_cats.get("frontend", 0) == 1
    assert after_cats.get("devops", 0) - before_cats.get("devops", 0) == 1


# --- /skills ---


def test_skills_dedup_aliases_exclusions_and_gap(client, db_session):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    tag = f"skilltag-{_uid()}"
    before = _skill_map(client.get("/admin/analytics/skills?limit=50").json())

    emp = _make_user(db_session, role=Role.employer)
    # Candidate with 3 active parsed CVs listing the same skill & aliases
    cand_multi = _make_user(db_session, role=Role.candidate, status=UserStatus.active)
    _make_resume(db_session, cand_multi, skills=["JS", "React.js", tag])
    _make_resume(db_session, cand_multi, skills=["JavaScript", "reactjs", tag])
    _make_resume(db_session, cand_multi, skills=["  javascript  ", "React", tag])

    # Excluded candidates/resumes: archived, unparsed, failed, suspended
    cand_excluded = _make_user(db_session, role=Role.candidate, status=UserStatus.active)
    _make_resume(
        db_session, cand_excluded, skills=[tag, "k8s"], status=ResumeStatus.archived
    )
    _make_resume(
        db_session, cand_excluded, skills=[tag, "k8s"], parse_status=ParseStatus.not_parsed
    )
    _make_resume(
        db_session, cand_excluded, skills=[tag, "k8s"], parse_status=ParseStatus.failed
    )
    cand_suspended = _make_user(
        db_session, role=Role.candidate, status=UserStatus.suspended
    )
    _make_resume(db_session, cand_suspended, skills=[tag, "k8s"])

    # Demand: 2 open jobs listing alias variants (each job counted once per normalized skill)
    _make_job(db_session, emp, status=JobStatus.active, skills=["JS", "JavaScript", tag])
    _make_job(db_session, emp, status=JobStatus.active, skills=["ReactJS", "k8s", tag])
    # Excluded jobs: closed_filled & inactive
    _make_job(db_session, emp, status=JobStatus.closed_filled, skills=[tag, "JS", "k8s"])
    _make_job(db_session, emp, status=JobStatus.inactive, skills=[tag, "JS", "k8s"])

    res = client.get("/admin/analytics/skills?limit=50")
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "platform"
    assert body["limit"] == 50
    after = _skill_map(body)

    def _delta(skill: str, field: str) -> int:
        return after[skill][field] - before.get(skill, {"supply": 0, "demand": 0, "gap": 0})[field]

    # Unique tag: 1 active candidate (3 CVs counted once), 2 open jobs
    assert _delta(tag, "supply") == 1
    assert _delta(tag, "demand") == 2
    assert _delta(tag, "gap") == 1

    # Alias merging: js -> javascript, react.js/reactjs -> react, k8s -> kubernetes
    assert _delta("javascript", "supply") == 1
    assert _delta("javascript", "demand") == 1
    assert _delta("javascript", "gap") == 0

    assert _delta("react", "supply") == 1
    assert _delta("react", "demand") == 1
    assert _delta("react", "gap") == 0

    assert _delta("kubernetes", "supply") == 0
    assert _delta("kubernetes", "demand") == 1
    assert _delta("kubernetes", "gap") == 1

    # Validation bounds
    assert client.get("/admin/analytics/skills?limit=0").status_code == 422
    assert client.get("/admin/analytics/skills?limit=51").status_code == 422

    # Deterministic ordering across repeated calls
    second = client.get("/admin/analytics/skills?limit=50").json()
    assert body["items"] == second["items"]


# --- /scraper-health ---


def test_scraper_health_reports_stored_fields_and_missing_filtered_count(
    client, db_session
):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    key_ok = f"src-ok-{_uid()}"
    key_fail = f"src-fail-{_uid()}"
    db_session.add_all(
        [
            AggregationSourceRecord(
                source_key=key_ok,
                name="Acme Healthy",
                enabled=True,
                adapters=[{"type": "workable", "account": "acme"}],
                config={},
                needs_attention=False,
                consecutive_failures=0,
            ),
            AggregationSourceRecord(
                source_key=key_fail,
                name="Beta Broken",
                enabled=True,
                adapters=[{"type": "html_list", "listing_url": "https://example.com"}],
                config={},
                needs_attention=True,
                attention_reason="Blocked by robots.txt",
                consecutive_failures=2,
            ),
        ]
    )
    job = AggregatedJob(
        fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
        title="Backend Dev",
        company_name="Acme Healthy",
        description="API work",
        location="Remote",
        apply_url="https://example.com/job/1",
        status="active",
    )
    db_session.add(job)
    db_session.flush()
    db_session.add(
        AggregatedJobSource(
            job_id=job.id,
            provider="company_source",
            board=key_ok,
            external_id=f"ext-{_uid()}",
            source_url="https://example.com/job/1",
            is_active=True,
        )
    )

    t1 = datetime.now(UTC) - timedelta(hours=2)
    db_session.add(
        AggregationRun(
            status="completed",
            trigger="manual",
            requested_sources=[{"source_id": key_ok}, {"source_id": key_fail}],
            source_results=[
                {
                    "source_id": key_ok,
                    "status": "succeeded",
                    "adapters_failed": [{"adapter": "greenhouse", "status": "failed"}],
                },
                {
                    "source_id": key_fail,
                    "status": "blocked_by_robots",
                    "adapters_failed": [
                        {"adapter": "html_list", "status": "blocked_by_robots"}
                    ],
                },
            ],
            imported_count=1,
            completed_at=t1,
        )
    )
    db_session.commit()

    res = client.get("/admin/analytics/scraper-health")
    assert res.status_code == 200
    body = res.json()
    assert "filtered_out_count" in body["missing_fields"]
    by_key = {s["source_key"]: s for s in body["sources"]}

    ok_src = by_key[key_ok]
    assert ok_src["status"] == "healthy"
    assert ok_src["job_count"] == 1
    assert ok_src["error_count"] == 1
    assert ok_src["consecutive_failures"] == 0
    assert ok_src["last_successful_run_at"] is not None
    assert ok_src["filtered_out_count"] is None

    fail_src = by_key[key_fail]
    assert fail_src["status"] == "needs_attention"
    assert fail_src["job_count"] == 0
    assert fail_src["error_count"] == 1
    assert fail_src["consecutive_failures"] == 2
    assert fail_src["last_successful_run_at"] is None
    assert fail_src["filtered_out_count"] is None


def test_scraper_health_error_count_latest_run_and_old_last_success(
    client, db_session
):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    key_recovered = f"src-rec-{_uid()}"
    key_still_failing = f"src-old-{_uid()}"
    db_session.add_all(
        [
            AggregationSourceRecord(
                source_key=key_recovered,
                name="Recovered Source",
                enabled=True,
                adapters=[{"type": "workable", "account": "rec"}],
                config={},
                needs_attention=False,
                consecutive_failures=0,
            ),
            AggregationSourceRecord(
                source_key=key_still_failing,
                name="Old Success Source",
                enabled=True,
                adapters=[{"type": "html_list", "listing_url": "https://example.com"}],
                config={},
                needs_attention=True,
                attention_reason="Timeout",
                consecutive_failures=3,
            ),
        ]
    )

    now = datetime.now(UTC)
    old_success_ts = now - timedelta(days=30)

    # Very old run where key_still_failing succeeded (outside latest 50 runs window).
    db_session.add(
        AggregationRun(
            status="completed",
            trigger="scheduled",
            requested_sources=[{"source_id": key_still_failing}],
            source_results=[
                {
                    "source_id": key_still_failing,
                    "status": "succeeded",
                    "adapters_failed": [],
                }
            ],
            imported_count=5,
            completed_at=old_success_ts,
        )
    )

    # Older failed run for key_recovered with 2 errors.
    db_session.add(
        AggregationRun(
            status="failed",
            trigger="scheduled",
            requested_sources=[
                {"source_id": key_recovered},
                {"source_id": key_still_failing},
            ],
            source_results=[
                {
                    "source_id": key_recovered,
                    "status": "needs_attention",
                    "adapters_failed": [
                        {"adapter": "workable", "status": "failed"},
                        {"adapter": "html_list", "status": "failed"},
                    ],
                },
                {
                    "source_id": key_still_failing,
                    "status": "needs_attention",
                    "adapters_failed": [
                        {"adapter": "html_list", "status": "failed"},
                        {"adapter": "playwright", "status": "failed"},
                    ],
                },
            ],
            imported_count=0,
            completed_at=now - timedelta(days=10),
        )
    )

    # Push 51 newer runs so old_success_ts falls strictly outside the 50-run window.
    newer_runs = []
    for i in range(51):
        ts = now - timedelta(minutes=60 - i)
        if i == 49:
            # Most recent run that includes key_recovered: clean success (0 errors).
            source_results = [
                {
                    "source_id": key_recovered,
                    "status": "succeeded",
                    "adapters_failed": [],
                },
                {
                    "source_id": key_still_failing,
                    "status": "needs_attention",
                    "adapters_failed": [
                        {"adapter": "html_list", "status": "failed"},
                    ],
                },
            ]
        else:
            # Latest run omits both sources -> must NOT reset error_count to 0.
            source_results = [
                {
                    "source_id": "unrelated-source",
                    "status": "succeeded",
                    "adapters_failed": [],
                }
            ]
        newer_runs.append(
            AggregationRun(
                status="completed",
                trigger="manual",
                requested_sources=[],
                source_results=source_results,
                imported_count=0,
                completed_at=ts,
            )
        )
    db_session.add_all(newer_runs)
    db_session.commit()

    res = client.get("/admin/analytics/scraper-health")
    assert res.status_code == 200
    by_key = {s["source_key"]: s for s in res.json()["sources"]}

    rec = by_key[key_recovered]
    assert rec["error_count"] == 0
    assert rec["last_successful_run_at"] is not None

    old = by_key[key_still_failing]
    # Only the 1 error from the most recent run including this source, not 2 + 1 = 3.
    assert old["error_count"] == 1
    assert old["last_successful_run_at"] is not None
    returned_ts = datetime.fromisoformat(old["last_successful_run_at"])
    assert abs((returned_ts - old_success_ts).total_seconds()) < 1


def test_skills_ordering_keeps_oversupplied_before_limit(client, db_session):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    emp = _make_user(db_session, role=Role.employer)
    uid = _uid()
    oversupplied = f"oversup-{uid}"
    tied_alpha = f"a-tied-{uid}"
    tied_beta = f"b-tied-{uid}"
    demanded_low = f"demlow-{uid}"

    # 3 active candidates have oversupplied (supply=3, demand=0, max=3)
    for _ in range(3):
        cand = _make_user(db_session, role=Role.candidate, status=UserStatus.active)
        _make_resume(db_session, cand, skills=[oversupplied, tied_alpha, tied_beta])

    # 2 open jobs demand tied_alpha (supply=3, demand=2, max=3) and tied_beta (max=3)
    # 1 open job demands demanded_low (supply=0, demand=1, max=1)
    _make_job(db_session, emp, status=JobStatus.active, skills=[tied_alpha, tied_beta])
    _make_job(db_session, emp, status=JobStatus.active, skills=[tied_alpha, tied_beta])
    _make_job(db_session, emp, status=JobStatus.active, skills=[demanded_low])

    res = client.get("/admin/analytics/skills?limit=3")
    assert res.status_code == 200
    body = res.json()
    assert body["limit"] == 3
    assert body["total_skills"] >= 4
    # Order: max(supply, demand) DESC, demand DESC, skill ASC
    # tied_alpha (max=3, demand=2), tied_beta (max=3, demand=2), oversupplied (max=3, demand=0)
    assert [item["skill"] for item in body["items"]] == [
        tied_alpha,
        tied_beta,
        oversupplied,
    ]
    assert body["items"][2]["supply"] == 3
    assert body["items"][2]["demand"] == 0
    assert body["items"][2]["gap"] == -3


def test_scraper_health_returns_latest_filtered_out_count(client, db_session):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    key_new = f"src-fc-new-{_uid()}"
    key_old = f"src-fc-old-{_uid()}"
    db_session.add_all(
        [
            AggregationSourceRecord(
                source_key=key_new,
                name="Tracked Source",
                enabled=True,
                adapters=[{"type": "html_list", "listing_url": "https://a.test/jobs"}],
                config={},
            ),
            AggregationSourceRecord(
                source_key=key_old,
                name="Legacy Run Source",
                enabled=True,
                adapters=[{"type": "html_list", "listing_url": "https://b.test/jobs"}],
                config={},
            ),
        ]
    )

    now = datetime.now(UTC)
    # Older run has filtered_out_count=9 for key_new, and no key for key_old.
    db_session.add_all(
        [
            AggregationRun(
                status="completed",
                trigger="scheduled",
                requested_sources=[],
                source_results=[
                    {
                        "source_id": key_new,
                        "status": "succeeded",
                        "filtered_out_count": 9,
                    },
                    {
                        "source_id": key_old,
                        "status": "succeeded",
                    },
                ],
                imported_count=1,
                completed_at=now - timedelta(hours=3),
            ),
            # Latest run updates key_new to filtered_out_count=3; omits key_old.
            AggregationRun(
                status="completed",
                trigger="manual",
                requested_sources=[],
                source_results=[
                    {
                        "source_id": key_new,
                        "status": "succeeded",
                        "filtered_out_count": 3,
                    }
                ],
                imported_count=1,
                completed_at=now - timedelta(minutes=10),
            ),
        ]
    )
    db_session.commit()

    res = client.get("/admin/analytics/scraper-health")
    assert res.status_code == 200
    body = res.json()
    by_key = {s["source_key"]: s for s in body["sources"]}
    assert by_key[key_new]["filtered_out_count"] == 3
    assert by_key[key_old]["filtered_out_count"] is None
    assert "filtered_out_count" in body["missing_fields"]


# --- skill extractor unit edge cases ---


def test_skill_extractor_word_boundaries_and_false_positives():
    # Java vs JavaScript
    assert extract_skills_from_text("JavaScript engineer") == {"javascript"}
    assert "java" not in extract_skills_from_text("JavaScript engineer")
    assert "java" not in extract_skills_from_text("Java Script basics")
    assert extract_skills_from_text("Senior Java Developer") == {"java"}
    assert extract_skills_from_text("Java and JavaScript") == {"java", "javascript"}

    # C vs C++ vs C# vs .NET vs CI/CD
    cpp_only = extract_skills_from_text("C++ Systems Engineer")
    assert "c++" in cpp_only and "c" not in cpp_only and "c#" not in cpp_only

    csharp_dotnet = extract_skills_from_text("C# and .NET Core developer (ASP.NET MVC)")
    assert "c#" in csharp_dotnet
    assert ".net" in csharp_dotnet
    assert "asp.net" in csharp_dotnet
    assert "c" not in csharp_dotnet

    assert "c" in extract_skills_from_text("Experience with C/C++ embedded systems")
    assert "c++" in extract_skills_from_text("Experience with C/C++ embedded systems")
    assert "c" in extract_skills_from_text("Strong C programming fundamentals")

    # Node.js must normalize to "node" without falsely emitting "javascript"
    node_skills = extract_skills_from_text("Backend role using Node.js and Postgres")
    assert "node" in node_skills
    assert "postgresql" in node_skills
    assert "javascript" not in node_skills

    # React Native vs plain React
    assert extract_skills_from_text("React Native Engineer") == {"react native"}
    assert extract_skills_from_text("React and TypeScript") == {"react", "typescript"}

    # Ordinary English prose must NOT produce false positives
    prose = (
        "Let's go live next week! Express your ideas to the rest of the team "
        "in the spring. C-level stakeholders need Type C cables and CI/CD status."
    )
    extracted_prose = extract_skills_from_text(prose)
    assert extracted_prose == {"ci/cd"}

    # Explicit technical phrases for ambiguous words DO match
    tech = extract_skills_from_text(
        "Go developer building REST APIs with Express.js, Next.js, and k8s"
    )
    assert {"go", "rest", "express", "next", "kubernetes"}.issubset(tech)


def test_skills_source_platform_scraped_all_and_dedup(client, db_session):
    admin = _make_user(db_session, role=Role.admin)
    _login(client, admin.email)

    assert client.get("/admin/analytics/skills?source=invalid").status_code == 422

    before_platform = _skill_map(
        client.get("/admin/analytics/skills?limit=50&source=platform").json()
    )
    before_scraped = _skill_map(
        client.get("/admin/analytics/skills?limit=50&source=scraped").json()
    )
    before_all = _skill_map(
        client.get("/admin/analytics/skills?limit=50&source=all").json()
    )

    emp = _make_user(db_session, role=Role.employer)
    cand = _make_user(db_session, role=Role.candidate, status=UserStatus.active)
    _make_resume(db_session, cand, skills=["Python", "Golang"])

    # Platform job demanding Python & FastAPI
    _make_job(db_session, emp, status=JobStatus.active, skills=["Python", "FastAPI"])

    # Duplicate copy in `jobs` table with source=scraped matching an active aggregated job URL
    shared_url = f"https://example.com/jobs/shared-{_uid()}"
    dup_job = Job(
        employer_id=emp.id,
        title="Python Backend Duplicate",
        company_name="Dup Co",
        description="Python and Django",
        location="Remote",
        job_type=JobType.full_time,
        work_mode=WorkMode.remote,
        category=JobCategory.backend,
        experience_min_years=1,
        experience_max_years=3,
        currency="PKR",
        skills=["Python", "Django"],
        source=JobSource.scraped,
        status=JobStatus.active,
        apply_url=shared_url,
    )
    db_session.add(dup_job)

    # Active aggregated job with 2 source rows -> MUST count only ONCE per skill
    agg_active = AggregatedJob(
        fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
        title="Senior Python & Golang Engineer",
        company_name="Agg Corp",
        description="Build microservices with Django, Node.js, and Python.",
        location="Remote",
        apply_url=shared_url,
        status="active",
    )
    # Inactive aggregated job -> MUST be excluded from scraped and all
    agg_inactive = AggregatedJob(
        fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
        title="Inactive Rust & Terraform Engineer",
        company_name="Old Corp",
        description="Rust and Terraform required.",
        location="Remote",
        apply_url=f"https://example.com/jobs/old-{_uid()}",
        status="inactive",
    )
    db_session.add_all([agg_active, agg_inactive])
    db_session.flush()
    db_session.add_all(
        [
            AggregatedJobSource(
                job_id=agg_active.id,
                provider="workable",
                board="agg",
                external_id=f"ext-1-{_uid()}",
                source_url=shared_url,
                is_active=True,
            ),
            AggregatedJobSource(
                job_id=agg_active.id,
                provider="company_source",
                board="agg",
                external_id=f"ext-2-{_uid()}",
                source_url=shared_url,
                is_active=True,
            ),
        ]
    )
    db_session.commit()

    def _delta(after_map: dict, before_map: dict, skill: str, field: str) -> int:
        zero = {"supply": 0, "demand": 0, "gap": 0}
        return after_map.get(skill, zero)[field] - before_map.get(skill, zero)[field]

    res_default = client.get("/admin/analytics/skills?limit=50")
    assert res_default.status_code == 200
    assert res_default.json()["source"] == "platform"

    res_platform = client.get("/admin/analytics/skills?limit=50&source=platform")
    res_scraped = client.get("/admin/analytics/skills?limit=50&source=scraped")
    res_all = client.get("/admin/analytics/skills?limit=50&source=all")
    assert res_platform.status_code == 200
    assert res_scraped.status_code == 200
    assert res_all.status_code == 200
    assert res_scraped.json()["source"] == "scraped"
    assert res_all.json()["source"] == "all"

    plat = _skill_map(res_platform.json())
    scr = _skill_map(res_scraped.json())
    allm = _skill_map(res_all.json())

    # Supply is identical across all sources
    for s in ("python", "go"):
        assert _delta(plat, before_platform, s, "supply") == 1
        assert _delta(scr, before_scraped, s, "supply") == 1
        assert _delta(allm, before_all, s, "supply") == 1

    # Scraped counts agg_active once (despite 2 source rows) and excludes agg_inactive
    assert _delta(scr, before_scraped, "python", "demand") == 1
    assert _delta(scr, before_scraped, "go", "demand") == 1
    assert _delta(scr, before_scraped, "django", "demand") == 1
    assert _delta(scr, before_scraped, "node", "demand") == 1
    assert _delta(scr, before_scraped, "rust", "demand") == 0
    assert _delta(scr, before_scraped, "terraform", "demand") == 0

    # `all` combines platform (non-duplicate) + scraped, excluding dup_job matching shared_url
    assert _delta(allm, before_all, "python", "demand") == 2  # 1 open platform + 1 active agg
    assert _delta(allm, before_all, "fastapi", "demand") == 1
    assert _delta(allm, before_all, "django", "demand") == 1  # not 2 (dup_job skipped)
    assert _delta(allm, before_all, "go", "demand") == 1
    assert _delta(allm, before_all, "node", "demand") == 1
    assert _delta(allm, before_all, "rust", "demand") == 0
