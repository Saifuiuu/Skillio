from datetime import date

import httpx
from sqlalchemy import select

from app.Dtos.aggregation import AggregationSourceRequest
from app.models.aggregation import (
    AggregatedJob,
    AggregatedJobSource,
    AggregationRun,
)
from app.services.job_aggregation import adapters, pipeline
from app.services.job_aggregation.adapters import (
    NormalizedJob,
    SourceFetchResult,
    SourceSelection,
)
from app.services.job_aggregation.pipeline import _persist_source_jobs, run_aggregation


def _record(provider: str, board: str, external_id: str) -> NormalizedJob:
    return NormalizedJob(
        provider=provider,
        board=board,
        external_id=external_id,
        title="Backend Engineer",
        company_name="Acme",
        description="Build and maintain APIs",
        location="Remote",
        apply_url=f"https://jobs.example/{provider}/{external_id}",
    )


def test_auto_deactivation_requires_two_complete_missing_snapshots(
    db_session, monkeypatch
):
    current_day = date(2026, 12, 1)
    monkeypatch.setattr(pipeline, "_pakistan_date", lambda: current_day)

    source = SourceSelection(provider="greenhouse", board="acme", company_name="Acme")
    _persist_source_jobs(
        db_session,
        source,
        SourceFetchResult([_record("greenhouse", "acme", "job-1")], True),
    )
    db_session.commit()
    job = db_session.scalar(select(AggregatedJob))
    source_row = db_session.scalar(select(AggregatedJobSource))
    assert job is not None
    assert source_row is not None
    assert job.status == "active"

    # Incomplete snapshot on a later day must never increment missed_runs or deactivate.
    current_day = date(2026, 12, 2)
    _persist_source_jobs(
        db_session,
        source,
        SourceFetchResult([], False),
    )
    db_session.commit()
    db_session.refresh(job)
    db_session.refresh(source_row)
    assert job.status == "active"
    assert source_row.missed_runs == 0

    # Two complete missing snapshots on distinct Pakistan calendar days deactivate the job.
    for snapshot_day, expected_misses, expected_status in (
        (date(2026, 12, 2), 1, "active"),
        (date(2026, 12, 3), 2, "inactive"),
    ):
        current_day = snapshot_day
        _persist_source_jobs(
            db_session,
            source,
            SourceFetchResult([], True),
        )
        db_session.commit()
        db_session.refresh(job)
        db_session.refresh(source_row)
        assert source_row.missed_runs == expected_misses
        assert job.status == expected_status


def test_duplicate_jobs_from_separate_sources_share_one_record(db_session):
    greenhouse = SourceSelection(provider="greenhouse", board="acme", company_name="Acme")
    lever = SourceSelection(provider="lever", board="acme", company_name="Acme")

    _persist_source_jobs(
        db_session,
        greenhouse,
        SourceFetchResult([_record("greenhouse", "acme", "gh-1")], True),
    )
    _persist_source_jobs(
        db_session,
        lever,
        SourceFetchResult([_record("lever", "acme", "lv-1")], True),
    )
    db_session.commit()

    assert len(db_session.scalars(select(AggregatedJob)).all()) == 1
    sources = db_session.scalars(select(AggregatedJobSource)).all()
    assert {(source.provider, source.external_id) for source in sources} == {
        ("greenhouse", "gh-1"),
        ("lever", "lv-1"),
    }

    for _ in range(2):
        _persist_source_jobs(
            db_session,
            greenhouse,
            SourceFetchResult([], True),
        )
        db_session.commit()

    job = db_session.scalar(select(AggregatedJob))
    assert job is not None
    assert job.status == "active"


def test_run_aggregation_isolates_robots_disallowed_source(db_session, monkeypatch):
    adapters._robots_cache.clear()
    adapters._circuit_states.clear()

    greenhouse_api_called = False
    lever_api_called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal greenhouse_api_called, lever_api_called
        if request.url.host == "boards-api.greenhouse.io":
            if request.url.path == "/robots.txt":
                return httpx.Response(
                    200, text="User-agent: *\nDisallow: /v1/boards/\n"
                )
            greenhouse_api_called = True
            return httpx.Response(200, json={"jobs": []})
        if request.url.host == "api.lever.co":
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            lever_api_called = True
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "lv-42",
                        "text": "Backend Engineer",
                        "descriptionPlain": "Build APIs",
                        "categories": {"location": "Remote"},
                        "hostedUrl": "https://jobs.lever.co/acme/lv-42",
                    }
                ],
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(pipeline.httpx, "Client", mock_client)

    sources = [
        AggregationSourceRequest(
            provider="greenhouse", board="acme", company_name="Acme"
        ),
        AggregationSourceRequest(provider="lever", board="acme", company_name="Acme"),
    ]
    run = AggregationRun(
        status="pending",
        trigger="manual",
        requested_sources=[s.model_dump() for s in sources],
        source_results=[],
    )
    db_session.add(run)
    db_session.commit()

    run_aggregation(run.id, sources)

    db_session.expire_all()
    refreshed = db_session.get(AggregationRun, run.id)
    assert refreshed is not None
    assert greenhouse_api_called is False
    assert lever_api_called is True
    assert refreshed.status == "completed"
    assert refreshed.imported_count == 1
    results = {r["provider"]: r for r in refreshed.source_results}
    assert results["greenhouse"]["status"] == "failed"
    assert "robots.txt" in results["greenhouse"]["error"]
    assert results["lever"]["status"] == "succeeded"
    assert results["lever"]["imported"] == 1
