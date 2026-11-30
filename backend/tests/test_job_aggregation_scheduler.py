import json
from datetime import date

import pytest
from sqlalchemy import select

from app.models.aggregation import AggregationRun
from app.services.job_aggregation import pipeline


def test_source_config_accepts_supported_providers_and_caps_at_30():
    sources = [
        {
            "provider": "greenhouse",
            "board": f"company-{index}",
            "company_name": f"Company {index}",
        }
        for index in range(30)
    ]

    parsed = pipeline.parse_configured_sources(json.dumps(sources))

    assert len(parsed) == 30
    with pytest.raises(ValueError, match="at most 30"):
        pipeline.parse_configured_sources(json.dumps(sources + [sources[0]]))


@pytest.mark.parametrize(
    "config",
    [
        "not-json",
        '{"provider":"greenhouse","board":"acme","company_name":"Acme"}',
        '[{"provider":"unknown","board":"acme","company_name":"Acme"}]',
        '[{"provider":"lever","board":"invalid board","company_name":"Acme"}]',
    ],
)
def test_source_config_rejects_malformed_or_unsupported_sources(config):
    with pytest.raises(ValueError):
        pipeline.parse_configured_sources(config)


def test_source_config_rejects_duplicate_boards():
    duplicate_sources = [
        {"provider": "lever", "board": "acme", "company_name": "Acme"},
        {"provider": "lever", "board": "ACME", "company_name": "Acme"},
    ]

    with pytest.raises(ValueError, match="duplicate"):
        pipeline.parse_configured_sources(json.dumps(duplicate_sources))


def test_daily_aggregation_claims_a_date_only_once(db_session, monkeypatch):
    calls = []
    sources = pipeline.parse_configured_sources(
        '[{"provider":"greenhouse","board":"acme","company_name":"Acme"}]'
    )
    monkeypatch.setattr(
        pipeline,
        "run_aggregation",
        lambda run_id, configured: calls.append((run_id, configured)),
    )
    run_date = date(2026, 3, 20)

    first_run_id = pipeline.run_scheduled_aggregation(run_date, sources)
    second_run_id = pipeline.run_scheduled_aggregation(run_date, sources)

    assert first_run_id is not None
    assert second_run_id is None
    assert len(calls) == 1
    db_session.expire_all()
    run = db_session.scalar(
        select(AggregationRun).where(AggregationRun.scheduled_for == run_date)
    )
    assert run is not None
    assert run.id == first_run_id
