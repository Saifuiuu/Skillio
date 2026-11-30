import httpx
import pytest

from app.services.job_aggregation import adapters
from app.services.job_aggregation.adapters import (
    GreenhouseAdapter,
    LeverAdapter,
    RobotsDisallowed,
    SourceSelection,
)


@pytest.fixture(autouse=True)
def clear_adapter_caches():
    adapters._robots_cache.clear()
    adapters._circuit_states.clear()


def test_greenhouse_adapter_checks_robots_and_normalizes_listing():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 42,
                        "title": "Backend Engineer",
                        "content": "<p>Build reliable APIs</p>",
                        "location": {"name": "Remote"},
                        "absolute_url": "https://boards.greenhouse.io/acme/jobs/42",
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        fetched = GreenhouseAdapter().fetch(
            client,
            SourceSelection("greenhouse", "acme", "Acme"),
        )

    assert fetched.complete_snapshot is True
    assert len(fetched.jobs) == 1
    assert fetched.jobs[0].external_id == "42"
    assert fetched.jobs[0].description == "Build reliable APIs"


def test_greenhouse_adapter_refuses_robots_disallowed_path():
    api_called = False

    def handler(request):
        nonlocal api_called
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200,
                text="User-agent: *\nDisallow: /v1/boards/\n",
            )
        api_called = True
        return httpx.Response(200, json={"jobs": []})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RobotsDisallowed):
            GreenhouseAdapter().fetch(
                client,
                SourceSelection("greenhouse", "acme", "Acme"),
            )

    assert api_called is False


def test_lever_adapter_normalizes_public_postings():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(
            200,
            json=[
                {
                    "id": "posting-1",
                    "text": "Data Engineer",
                    "descriptionPlain": "Work with data",
                    "categories": {"location": "London"},
                    "hostedUrl": "https://jobs.lever.co/acme/posting-1",
                }
            ],
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        fetched = LeverAdapter().fetch(
            client,
            SourceSelection("lever", "acme", "Acme"),
        )

    assert fetched.complete_snapshot is True
    assert fetched.jobs[0].title == "Data Engineer"
    assert fetched.jobs[0].location == "London"


def test_greenhouse_adapter_retries_transient_server_errors(monkeypatch):
    api_calls = 0

    def handler(request):
        nonlocal api_calls
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        api_calls += 1
        if api_calls == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"jobs": []})

    monkeypatch.setattr(adapters.time, "sleep", lambda _: None)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        fetched = GreenhouseAdapter().fetch(
            client,
            SourceSelection("greenhouse", "acme", "Acme"),
        )

    assert fetched.jobs == []
    assert api_calls == 2
