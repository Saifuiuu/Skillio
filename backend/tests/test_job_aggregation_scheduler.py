import asyncio
import json
import sys
import types
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from app import main
from app.core.config import settings
from app.models.aggregation import AggregationLock, AggregationRun
from app.services.job_aggregation import catalog, engine, scheduler


def _write_catalog(tmp_path, sources):
    path = tmp_path / "job_sources.json"
    path.write_text(json.dumps({"sources": sources}), encoding="utf-8")
    return path


def test_source_catalog_accepts_30_unique_sources_and_caps_at_30(tmp_path):
    sources = [
        {
            "name": f"Company {index}",
            "enabled": True,
            "adapters": [{"type": "greenhouse", "board": f"company-{index}"}],
        }
        for index in range(30)
    ]

    assert len(catalog.load_source_catalog(_write_catalog(tmp_path, sources))) == 30
    with pytest.raises(ValueError, match="invalid source configuration"):
        catalog.load_source_catalog(_write_catalog(tmp_path, sources + [sources[0]]))


def test_source_catalog_rejects_unknown_adapter(tmp_path):
    source = {
        "name": "Example",
        "enabled": True,
        "adapters": [{"type": "unknown"}],
    }

    with pytest.raises(ValueError, match="invalid source configuration"):
        catalog.load_source_catalog(_write_catalog(tmp_path, [source]))


def test_source_catalog_rejects_duplicate_source_keys(tmp_path):
    source = {
        "name": "Example",
        "enabled": True,
        "adapters": [{"type": "greenhouse", "board": "example"}],
    }

    with pytest.raises(ValueError, match="unique"):
        catalog.load_source_catalog(_write_catalog(tmp_path, [source, source]))


def test_startup_creates_one_background_aggregation_task(monkeypatch):
    class FinishedTask:
        @staticmethod
        def done():
            return True

    scheduled_coroutines = []
    threaded_calls = []

    def capture_task(coroutine):
        scheduled_coroutines.append(coroutine)
        coroutine.close()
        return FinishedTask()

    async def deferred_thread_call():
        return None

    def capture_thread_call(function, *args):
        threaded_calls.append((function, args))
        return deferred_thread_call()

    monkeypatch.setattr(settings, "TEST_DATABASE_URL", "")
    monkeypatch.setattr(settings, "AGGREGATION_RUN_ON_STARTUP", True)
    monkeypatch.setattr(settings, "AGGREGATION_SCHEDULER_ENABLED", False)
    monkeypatch.setattr(main.asyncio, "to_thread", capture_thread_call)
    monkeypatch.setattr(main.asyncio, "create_task", capture_task)
    monkeypatch.setattr(main, "stop_aggregation_scheduler", lambda: None)

    async def start_and_stop():
        async with main.lifespan(main.app):
            assert len(scheduled_coroutines) == 1

    asyncio.run(start_and_stop())

    assert len(scheduled_coroutines) == 1
    assert threaded_calls == [(scheduler.run_startup_aggregation, ())]


def test_database_claim_rejects_overlapping_runs(db_session):
    first = engine._claim_run(
        db_session, trigger="startup", requested_sources=[]
    )
    second = engine._claim_run(
        db_session, trigger="scheduled", requested_sources=[]
    )

    assert first is not None
    assert second is None


def test_startup_cooldown_rejects_a_second_startup_claim(db_session):
    first = engine._claim_run(
        db_session, trigger="startup", requested_sources=[]
    )
    assert first is not None

    first.status = "completed"
    lock = db_session.get(AggregationLock, "job-aggregation")
    assert lock is not None
    lock.locked_until = None
    db_session.commit()

    second = engine._claim_run(
        db_session, trigger="startup", requested_sources=[]
    )

    assert second is None


def test_scheduled_claim_is_unique_per_slot_not_per_day(db_session):
    first_slot = datetime(2026, 12, 10, 1, tzinfo=ZoneInfo("Asia/Karachi"))
    first = engine._claim_run(
        db_session,
        trigger="scheduled",
        requested_sources=[],
        scheduled_for=first_slot,
    )
    assert first is not None

    first.status = "completed"
    lock = db_session.get(AggregationLock, "job-aggregation")
    assert lock is not None
    lock.locked_until = None
    db_session.commit()

    duplicate = engine._claim_run(
        db_session,
        trigger="scheduled",
        requested_sources=[],
        scheduled_for=first_slot,
    )
    assert duplicate is None

    next_slot = engine._claim_run(
        db_session,
        trigger="scheduled",
        requested_sources=[],
        scheduled_for=datetime(2026, 12, 10, 7, tzinfo=ZoneInfo("Asia/Karachi")),
    )
    assert next_slot is not None


def test_adapter_fallback_chain_keeps_required_order():
    adapters = [
        {"type": "playwright"},
        {"type": "html_list"},
        {"type": "greenhouse"},
        {"type": "xhr_json"},
        {"type": "jsonld"},
        {"type": "jazzhr"},
    ]

    ordered = engine._ordered_adapter_chain(adapters)

    assert [adapter["type"] for adapter in ordered] == [
        "greenhouse",
        "jazzhr",
        "jsonld",
        "html_list",
        "xhr_json",
        "playwright",
    ]


def test_scheduler_registers_all_daily_slots(monkeypatch):
    class FakeCronTrigger:
        def __init__(self, *, hour, minute, timezone):
            self.hour = hour
            self.minute = minute
            self.timezone = timezone

    class FakeScheduler:
        def __init__(self, *, timezone):
            self.timezone = timezone
            self.jobs = []
            self.running = False

        def add_job(self, function, trigger, **kwargs):
            self.jobs.append((function, trigger, kwargs))

        def start(self):
            self.running = True

    apscheduler = types.ModuleType("apscheduler")
    apscheduler.__path__ = []
    schedulers = types.ModuleType("apscheduler.schedulers")
    schedulers.__path__ = []
    asyncio_scheduler = types.ModuleType("apscheduler.schedulers.asyncio")
    triggers = types.ModuleType("apscheduler.triggers")
    triggers.__path__ = []
    cron = types.ModuleType("apscheduler.triggers.cron")
    asyncio_scheduler.AsyncIOScheduler = FakeScheduler
    cron.CronTrigger = FakeCronTrigger
    monkeypatch.setitem(sys.modules, "apscheduler", apscheduler)
    monkeypatch.setitem(sys.modules, "apscheduler.schedulers", schedulers)
    monkeypatch.setitem(
        sys.modules, "apscheduler.schedulers.asyncio", asyncio_scheduler
    )
    monkeypatch.setitem(sys.modules, "apscheduler.triggers", triggers)
    monkeypatch.setitem(sys.modules, "apscheduler.triggers.cron", cron)
    monkeypatch.setattr(scheduler, "_scheduler", None)

    assert scheduler.start_aggregation_scheduler() is True
    assert [job[1].hour for job in scheduler._scheduler.jobs] == [1, 7, 13, 21]
    assert all(
        job[2]["max_instances"] == 1
        and job[2]["coalesce"] is True
        and job[2]["misfire_grace_time"] > 0
        for job in scheduler._scheduler.jobs
    )


def test_scheduled_trigger_uses_karachi_slot(monkeypatch):
    calls = []
    monkeypatch.setattr(
        scheduler,
        "run_configured_aggregation",
        lambda trigger, scheduled_for: calls.append((trigger, scheduled_for)),
    )

    scheduler.run_scheduled_aggregation(13)

    assert calls[0][0] == "scheduled"
    assert calls[0][1].hour == 13
    assert calls[0][1].minute == 0
    assert str(calls[0][1].tzinfo) == "Asia/Karachi"


def test_auto_detection_persists_resolved_ats_identifier(db_session, monkeypatch):
    from app.models.aggregation import AggregationSourceRecord

    source = AggregationSourceRecord(
        source_key="example",
        name="Example",
        enabled=False,
        needs_config=True,
        auto_enable_on_resolve=True,
        adapters=[
            {"type": "greenhouse", "board": None, "needs_config": True},
            {"type": "playwright", "listing_url": "https://example.test/jobs/"},
        ],
        config={"career_urls": ["https://example.test/jobs/"]},
    )
    db_session.add(source)
    db_session.commit()
    source_id = source.id
    monkeypatch.setattr(
        engine,
        "detect_ats_at_url",
        lambda client, url: [{"type": "greenhouse", "board": "example-board"}],
    )

    with httpx.Client() as client:
        discoveries, diagnostics = engine._try_auto_resolve(
            db_session, client, source
        )

    db_session.expire_all()
    persisted = db_session.get(AggregationSourceRecord, source_id)
    assert discoveries == [{"type": "greenhouse", "board": "example-board"}]
    assert diagnostics == []
    assert persisted is not None
    assert persisted.adapters[0]["board"] == "example-board"
    assert persisted.enabled is False
    assert persisted.needs_config is False


def test_blocked_source_does_not_prevent_later_source_from_running(
    db_session, monkeypatch
):
    from app.models.aggregation import AggregationSourceRecord
    from app.services.job_aggregation.adapters import (
        NormalizedJob,
        RobotsDisallowed,
        SourceFetchResult,
    )

    blocked = AggregationSourceRecord(
        source_key="blocked",
        name="Blocked",
        enabled=True,
        adapters=[{"type": "html_list", "listing_url": "https://blocked.test/jobs/"}],
        config={},
    )
    available = AggregationSourceRecord(
        source_key="available",
        name="Available",
        enabled=True,
        adapters=[{"type": "html_list", "listing_url": "https://available.test/jobs/"}],
        config={},
    )
    run = AggregationRun(
        status="pending",
        trigger="startup",
        requested_sources=[],
        source_results=[],
    )
    db_session.add_all([blocked, available, run])
    db_session.commit()

    def fetch(client, source, source_key, adapter):
        if source_key == "blocked":
            raise RobotsDisallowed("robots.txt disallows this path")
        return SourceFetchResult(
            jobs=[
                NormalizedJob(
                    provider="html_list",
                    board=source_key,
                    external_id="job-1",
                    title="Software Engineer",
                    company_name=source["name"],
                    description="Build software",
                    location="Remote",
                    apply_url="https://available.test/jobs/job-1",
                )
            ],
            complete_snapshot=True,
        )

    monkeypatch.setattr(engine, "fetch_configured_adapter", fetch)
    monkeypatch.setattr(engine, "release_aggregation_lock", lambda: None)

    engine.execute_configured_run(run.id, ["blocked", "available"])

    db_session.refresh(run)
    results = {result["source_id"]: result for result in run.source_results}
    assert results["blocked"]["status"] == "blocked_by_robots"
    assert results["blocked"]["blocked_by_robots"] is True
    assert results["available"]["status"] == "succeeded"
    assert results["available"]["jobs_found"] == 1


def test_paged_json_post_is_resolved_and_skips_auto_resolve(db_session, monkeypatch):
    from app.models.aggregation import AggregationSourceRecord
    from app.services.job_aggregation.adapters import NormalizedJob, SourceFetchResult

    source = AggregationSourceRecord(
        source_key="contour-test",
        name="Contour Test",
        enabled=True,
        needs_config=False,
        auto_enable_on_resolve=True,
        adapters=[
            {
                "type": "paged_json_post",
                "endpoint": "https://contour.test/service.php?slug=jobs",
                "mapping": {"title": "title", "external_id": "id"},
                "needs_config": False,
            }
        ],
        config={"career_urls": ["https://contour.test/jobs/"]},
    )
    db_session.add(source)
    db_session.commit()

    detect_calls = []
    monkeypatch.setattr(
        engine,
        "detect_ats_at_url",
        lambda client, url: detect_calls.append(url) or [],
    )
    monkeypatch.setattr(
        engine,
        "fetch_configured_adapter",
        lambda client, src, key, adapter: SourceFetchResult(
            jobs=[
                NormalizedJob(
                    provider="paged_json_post",
                    board=key,
                    external_id="R100",
                    title="Software Engineer",
                    company_name=src["name"],
                    description="Backend engineering",
                    location="Karachi",
                    apply_url="https://contour.test/job/R100",
                )
            ],
            complete_snapshot=True,
        ),
    )

    with httpx.Client() as client:
        result = engine._run_source(db_session, client, source)

    db_session.refresh(source)
    assert detect_calls == []
    assert result["status"] == "succeeded"
    assert result["needs_attention"] is False
    assert source.needs_attention is False
    assert source.attention_reason is None
    assert source.needs_config is False
    assert source.consecutive_failures == 0


def test_zero_result_run_keeps_source_flagged_needs_attention(db_session, monkeypatch):
    from app.models.aggregation import AggregationSourceRecord
    from app.services.job_aggregation.adapters import SourceFetchResult

    source = AggregationSourceRecord(
        source_key="empty-src",
        name="Empty Source",
        enabled=True,
        needs_config=False,
        adapters=[
            {
                "type": "html_list",
                "listing_url": "https://empty.test/jobs/",
            }
        ],
        config={},
    )
    db_session.add(source)
    db_session.commit()

    monkeypatch.setattr(
        engine,
        "fetch_configured_adapter",
        lambda client, src, key, adapter: SourceFetchResult(
            jobs=[], complete_snapshot=True
        ),
    )

    with httpx.Client() as client:
        result = engine._run_source(db_session, client, source)

    db_session.refresh(source)
    assert result["status"] == "needs_attention"
    assert result["needs_attention"] is True
    assert source.needs_attention is True
    assert source.consecutive_failures == 1
    assert source.attention_reason


def test_later_successful_run_clears_stale_needs_attention_flag(
    db_session, monkeypatch
):
    from app.models.aggregation import AggregationSourceRecord
    from app.services.job_aggregation.adapters import NormalizedJob, SourceFetchResult

    source = AggregationSourceRecord(
        source_key="recover-src",
        name="Recover Source",
        enabled=True,
        needs_config=False,
        needs_attention=True,
        attention_reason="Could not automatically detect a supported ATS on the careers page.",
        consecutive_failures=2,
        adapters=[
            {
                "type": "paged_json_post",
                "endpoint": "https://recover.test/service.php?slug=jobs",
                "mapping": {"title": "title", "external_id": "id"},
                "needs_config": False,
            }
        ],
        config={"career_urls": ["https://recover.test/jobs/"]},
    )
    db_session.add(source)
    db_session.commit()

    monkeypatch.setattr(
        engine,
        "fetch_configured_adapter",
        lambda client, src, key, adapter: SourceFetchResult(
            jobs=[
                NormalizedJob(
                    provider="paged_json_post",
                    board=key,
                    external_id="R200",
                    title="DevOps Engineer",
                    company_name=src["name"],
                    description="Cloud infrastructure",
                    location="Remote",
                    apply_url="https://recover.test/job/R200",
                )
            ],
            complete_snapshot=True,
        ),
    )

    with httpx.Client() as client:
        result = engine._run_source(db_session, client, source)

    db_session.refresh(source)
    assert result["status"] == "succeeded"
    assert result["needs_attention"] is False
    assert result["error"] is None
    assert source.needs_attention is False
    assert source.attention_reason is None
    assert source.consecutive_failures == 0
    assert source.needs_config is False


def test_disabled_source_never_runs_even_with_needs_config(db_session, monkeypatch):
    from app.Dtos.aggregation import CompanySourceConfig
    from app.models.aggregation import AggregationSourceRecord

    disabled_cfg = CompanySourceConfig(
        name="Disabled Co",
        enabled=False,
        needs_config=True,
        auto_enable_on_resolve=True,
        career_urls=["https://disabled.test/jobs/"],
        adapters=[
            {
                "type": "xhr_json",
                "endpoint": None,
                "mapping": None,
                "needs_config": True,
            },
            {
                "type": "playwright",
                "listing_url": "https://disabled.test/jobs/",
                "selectors": None,
                "needs_config": True,
            },
        ],
    )
    executed = []
    monkeypatch.setattr(engine, "load_source_catalog", lambda: [disabled_cfg])
    monkeypatch.setattr(
        engine,
        "execute_configured_run",
        lambda run_id, source_keys: executed.append((run_id, source_keys)),
    )

    run_id = engine.run_configured_aggregation("manual")
    assert run_id is None
    assert executed == []

    # Direct _run_source call must also refuse a disabled source with needs_config=True.
    record = db_session.query(AggregationSourceRecord).filter_by(
        source_key="disabled-co"
    ).first()
    if record is None:
        record = AggregationSourceRecord(
            source_key="disabled-co",
            name="Disabled Co",
            enabled=False,
            needs_config=True,
            auto_enable_on_resolve=True,
            adapters=[
                {
                    "type": "playwright",
                    "listing_url": "https://disabled.test/jobs/",
                    "selectors": None,
                    "needs_config": True,
                }
            ],
            config={"career_urls": ["https://disabled.test/jobs/"]},
        )
        db_session.add(record)
        db_session.commit()

    detect_calls = []
    monkeypatch.setattr(
        engine,
        "detect_ats_at_url",
        lambda client, url: detect_calls.append(url) or [],
    )
    with httpx.Client() as client:
        result = engine._run_source(db_session, client, record)

    assert result["status"] == "disabled"
    assert detect_calls == []


def test_catalog_sync_does_not_reenable_disabled_source(db_session):
    from app.Dtos.aggregation import CompanySourceConfig
    from app.models.aggregation import AggregationSourceRecord

    # Simulate an existing DB row that had been auto-enabled earlier.
    existing = AggregationSourceRecord(
        source_key="arbisoft",
        name="Arbisoft",
        enabled=True,
        needs_config=True,
        auto_enable_on_resolve=True,
        adapters=[
            {
                "type": "xhr_json",
                "endpoint": "https://arbisoft.test/api/jobs/",
                "mapping": {"items_path": "results", "fields": {"id": "id", "title": "title"}},
                "needs_config": False,
                "auto_discovered": True,
            },
            {
                "type": "playwright",
                "listing_url": "https://arbisoft.test/careers/jobs/",
                "selectors": None,
                "needs_config": True,
            },
        ],
        config={"career_urls": ["https://arbisoft.test/careers/jobs/"]},
    )
    db_session.add(existing)
    db_session.commit()

    catalog_entry = CompanySourceConfig(
        name="Arbisoft",
        enabled=False,
        needs_config=True,
        auto_enable_on_resolve=False,
        career_urls=["https://arbisoft.test/careers/jobs/"],
        adapters=[
            {"type": "xhr_json", "endpoint": None, "mapping": None, "needs_config": True},
            {
                "type": "playwright",
                "listing_url": "https://arbisoft.test/careers/jobs/",
                "selectors": None,
                "needs_config": True,
            },
        ],
    )
    synced = catalog.sync_source_catalog(db_session, [catalog_entry])
    db_session.commit()

    assert len(synced) == 1
    assert synced[0].enabled is False
    assert synced[0].auto_enable_on_resolve is False


def test_tenpearls_enabled_with_needs_config_still_runs_and_resolves(
    db_session, monkeypatch
):
    from app.models.aggregation import AggregationSourceRecord
    from app.services.job_aggregation.adapters import NormalizedJob, SourceFetchResult

    sources = catalog.load_source_catalog()
    by_name = {s.name: s for s in sources}
    assert by_name["Arbisoft"].enabled is False
    assert by_name["Arbisoft"].auto_enable_on_resolve is False
    assert by_name["10Pearls"].enabled is True
    assert by_name["10Pearls"].auto_enable_on_resolve is False
    assert by_name["Contour Software"].enabled is True
    assert by_name["Contour Software"].auto_enable_on_resolve is False

    executed_keys: list[str] = []
    monkeypatch.setattr(engine, "load_source_catalog", lambda: [by_name["10Pearls"]])

    def fake_execute(run_id, source_keys):
        executed_keys.extend(source_keys)
        engine.release_aggregation_lock()

    monkeypatch.setattr(engine, "execute_configured_run", fake_execute)
    run_id = engine.run_configured_aggregation("manual")
    assert run_id is not None
    assert executed_keys == ["10pearls"]

    record = db_session.query(AggregationSourceRecord).filter_by(
        source_key="10pearls"
    ).one()
    assert record.enabled is True
    assert record.needs_config is True

    monkeypatch.setattr(
        engine,
        "detect_ats_at_url",
        lambda client, url: [{"type": "greenhouse", "board": "10pearls"}],
    )
    monkeypatch.setattr(
        engine,
        "fetch_configured_adapter",
        lambda client, src, key, adapter: SourceFetchResult(
            jobs=[
                NormalizedJob(
                    provider="greenhouse",
                    board=key,
                    external_id="gh-1",
                    title="Software Engineer",
                    company_name=src["name"],
                    description="Build APIs",
                    location="Karachi",
                    apply_url="https://boards.greenhouse.io/10pearls/jobs/gh-1",
                )
            ],
            complete_snapshot=True,
        ),
    )

    with httpx.Client() as client:
        result = engine._run_source(db_session, client, record)

    db_session.refresh(record)
    assert result["status"] == "succeeded"
    assert record.enabled is True
    assert record.adapters[0]["type"] == "greenhouse"
    assert record.adapters[0]["board"] == "10pearls"


def test_it_filter_false_positives_negatives_overrides_and_short_terms():
    from app.services.job_aggregation.adapters import NormalizedJob

    def check(title: str) -> bool:
        return engine._is_it_job(
            NormalizedJob(
                provider="test",
                board="test",
                external_id="1",
                title=title,
                company_name="Test",
                description="",
                location="Lahore",
                apply_url="https://example.com/1",
            )
        )

    # Previously wrongly dropped IT roles -> now KEPT
    for title in (
        "Technical Recruiter (IT)",
        "HR Tech Product Manager",
        "Marketing Automation Engineer",
        "Management Trainee - Software Engineering",
        "Management Trainee Officer - IT",
        "Electrical & Embedded Firmware Engineer",
        "Device Driver Engineer",
        "Linux Driver Developer",
        "Accountant - ERP Systems",
        "Sales Engineer (SaaS)",
        "Technical Account Manager",
        "Senior Financial Systems Analyst – NetSuite",
    ):
        assert check(title) is True, f"Expected IT role to be kept: {title}"

    # Required borderline roles -> KEPT
    for title in (
        "Business Analyst",
        "Product Manager",
        "Delivery Manager",
        "Delivery Director",
        "Implementation Specialist",
        "Customer Implementation Specialist",
    ):
        assert check(title) is True, f"Expected borderline role to be kept: {title}"

    # Previously wrongly kept non-IT roles & overrides -> now DROPPED
    for title in (
        "Client Partner",
        "Senior Client Partner - AI Solutions",
        "Video Editor & Videographer",
        "Video Editor - AI Tools",
        "Data Entry Operator",
        "Data Entry - IT Support",
        "Childcare Assistant",
        "Front Desk Officer",
        "AR/AP Analyst",
        "Billing & AR Associate",
        "FP&A Analyst",
        "Financial Analyst",
        "Revenue and Pricing Analyst",
        "Payroll Adminsitrator (US & Canada)",
        "PPC Specialist",
        "Digital Advertising Analyst",
        "Senior Content Writer",
        "Brand Partnerships & Growth Executive",
        "Talent Development Manager - Morning Shift",
        "Devsinc Future Sync - 3rd Cohort",
        "Office Boy",
        "Driver",
        "Company Driver",
        "Electrical Engineer",
        "Senior Electrical Engineer",
        "HR Generalist",
        "Digital Marketing Executive",
    ):
        assert check(title) is False, f"Expected non-IT role to be dropped: {title}"

    # Short terms (it, ai, bi, hr) must not falsely rescue/drop via lowercase words
    assert check("Make it happen - Office Coordinator") is False
    assert check("Sales Lead - build relationships with clients") is False
    assert check("Operations Manager (hr team)") is False


def test_run_source_records_filtered_out_count(db_session, monkeypatch):
    from app.models.aggregation import AggregationSourceRecord
    from app.services.job_aggregation.adapters import NormalizedJob, SourceFetchResult

    source = AggregationSourceRecord(
        source_key="filter-count-src",
        name="Filter Count Source",
        enabled=True,
        needs_config=False,
        adapters=[{"type": "html_list", "listing_url": "https://fc.test/jobs/"}],
        config={},
    )
    db_session.add(source)
    db_session.commit()

    def _job(ext_id: str, title: str) -> NormalizedJob:
        return NormalizedJob(
            provider="html_list",
            board="filter-count-src",
            external_id=ext_id,
            title=title,
            company_name="Filter Count Source",
            description="desc",
            location="Remote",
            apply_url=f"https://fc.test/jobs/{ext_id}",
        )

    # 2 IT jobs kept, 2 confidently non-IT dropped -> filtered_out_count == 2
    monkeypatch.setattr(
        engine,
        "fetch_configured_adapter",
        lambda client, src, key, adapter: SourceFetchResult(
            jobs=[
                _job("1", "Software Engineer"),
                _job("2", "DevOps Engineer"),
                _job("3", "Front Desk Officer"),
                _job("4", "Video Editor & Videographer"),
            ],
            complete_snapshot=True,
        ),
    )
    with httpx.Client() as client:
        res_ok = engine._run_source(db_session, client, source)
    assert res_ok["status"] == "succeeded"
    assert res_ok["jobs_found"] == 2
    assert res_ok["filtered_out_count"] == 2

    # All 2 jobs filtered out -> failure with filtered_out_count == 2
    monkeypatch.setattr(
        engine,
        "fetch_configured_adapter",
        lambda client, src, key, adapter: SourceFetchResult(
            jobs=[
                _job("5", "Childcare Assistant"),
                _job("6", "Client Partner"),
            ],
            complete_snapshot=True,
        ),
    )
    with httpx.Client() as client:
        res_all_dropped = engine._run_source(db_session, client, source)
    assert res_all_dropped["status"] == "needs_attention"
    assert res_all_dropped["filtered_out_count"] == 2
