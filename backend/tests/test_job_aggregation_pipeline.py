from sqlalchemy import select

from app.models.aggregation import AggregatedJob, AggregatedJobSource
from app.services.job_aggregation.adapters import (
    NormalizedJob,
    SourceFetchResult,
    SourceSelection,
)
from app.services.job_aggregation.pipeline import _persist_source_jobs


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


def test_auto_deactivation_requires_two_complete_missing_snapshots(db_session):
    source = SourceSelection("greenhouse", "acme", "Acme")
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

    for expected_misses, expected_status in ((1, "active"), (2, "inactive")):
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
    greenhouse = SourceSelection("greenhouse", "acme", "Acme")
    lever = SourceSelection("lever", "acme", "Acme")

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
