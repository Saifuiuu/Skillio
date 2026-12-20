import asyncio
import threading

from app import main as app_main


def test_lifespan_skips_scheduler_when_flags_false(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(app_main.settings, "AGGREGATION_SCHEDULER_ENABLED", False)
    monkeypatch.setattr(app_main.settings, "AGGREGATION_RUN_ON_STARTUP", False)
    monkeypatch.setattr(
        app_main, "start_aggregation_scheduler", lambda: calls.append("scheduler")
    )
    monkeypatch.setattr(
        app_main, "stop_aggregation_scheduler", lambda: calls.append("stop")
    )
    monkeypatch.setattr(
        app_main, "run_startup_aggregation", lambda: calls.append("startup")
    )

    async def _run():
        async with app_main.lifespan(app_main.app):
            pass

    asyncio.run(_run())
    assert "scheduler" not in calls
    assert "startup" not in calls


def test_lifespan_starts_scheduler_and_startup_run_when_flags_true(monkeypatch):
    calls: list[str] = []
    startup_done = threading.Event()
    monkeypatch.setattr(app_main.settings, "AGGREGATION_SCHEDULER_ENABLED", True)
    monkeypatch.setattr(app_main.settings, "AGGREGATION_RUN_ON_STARTUP", True)
    monkeypatch.setattr(
        app_main, "start_aggregation_scheduler", lambda: calls.append("scheduler")
    )
    monkeypatch.setattr(
        app_main, "stop_aggregation_scheduler", lambda: calls.append("stop")
    )

    def _fake_startup():
        calls.append("startup")
        startup_done.set()

    monkeypatch.setattr(app_main, "run_startup_aggregation", _fake_startup)

    async def _run():
        async with app_main.lifespan(app_main.app):
            assert await asyncio.to_thread(startup_done.wait, 2.0)

    asyncio.run(_run())
    assert "scheduler" in calls
    assert "startup" in calls
    assert "stop" in calls
