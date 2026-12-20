import sys
import types
from typing import ClassVar

import httpx
import pytest

from app.services.job_aggregation import adapters, source_adapters
from app.services.job_aggregation.adapters import (
    AshbyAdapter,
    GreenhouseAdapter,
    LeverAdapter,
    RobotsDisallowed,
    SourceFetchError,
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
            SourceSelection(provider="greenhouse", board="acme", company_name="Acme"),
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

    with (
    httpx.Client(transport=httpx.MockTransport(handler)) as client,
    pytest.raises(RobotsDisallowed),
    ):
     GreenhouseAdapter().fetch(
        client,
                SourceSelection(provider="greenhouse", board="acme", company_name="Acme"),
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
            SourceSelection(provider="lever", board="acme", company_name="Acme"),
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
            SourceSelection(provider="greenhouse", board="acme", company_name="Acme"),
        )

    assert fetched.jobs == []
    assert api_calls == 2


def test_lever_adapter_refuses_robots_disallowed_path():
    api_called = False

    def handler(request):
        nonlocal api_called
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200,
                text="User-agent: *\nDisallow: /v0/postings/\n",
            )
        api_called = True
        return httpx.Response(200, json=[])

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(RobotsDisallowed),
    ):
        LeverAdapter().fetch(
            client,
            SourceSelection(provider="lever", board="acme", company_name="Acme"),
        )

    assert api_called is False


def test_greenhouse_adapter_allows_when_robots_returns_404():
    api_called = False

    def handler(request):
        nonlocal api_called
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        api_called = True
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 99,
                        "title": "Platform Engineer",
                        "content": "<p>Run infrastructure</p>",
                        "location": {"name": "Remote"},
                        "absolute_url": "https://boards.greenhouse.io/acme/jobs/99",
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        fetched = GreenhouseAdapter().fetch(
            client,
            SourceSelection(provider="greenhouse", board="acme", company_name="Acme"),
        )

    assert api_called is True
    assert len(fetched.jobs) == 1
    assert fetched.jobs[0].external_id == "99"


def test_greenhouse_adapter_refuses_when_robots_returns_500(monkeypatch):
    api_called = False

    def handler(request):
        nonlocal api_called
        if request.url.path == "/robots.txt":
            return httpx.Response(500)
        api_called = True
        return httpx.Response(200, json={"jobs": []})

    monkeypatch.setattr(adapters.time, "sleep", lambda _: None)
    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(RobotsDisallowed),
    ):
        GreenhouseAdapter().fetch(
            client,
            SourceSelection(provider="greenhouse", board="acme", company_name="Acme"),
        )

    assert api_called is False


def test_ashby_adapter_allows_when_robots_returns_401():
    api_called = False

    def handler(request):
        nonlocal api_called
        if request.url.path == "/robots.txt":
            return httpx.Response(401)
        api_called = True
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": "ashby-1",
                        "title": "Security Engineer",
                        "description": "Protect services",
                        "location": "Remote",
                        "applyUrl": "https://jobs.ashbyhq.com/acme/ashby-1/application",
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        fetched = AshbyAdapter().fetch(
            client,
            SourceSelection(provider="ashby", board="acme", company_name="Acme"),
        )

    assert api_called is True
    assert len(fetched.jobs) == 1
    assert fetched.jobs[0].external_id == "ashby-1"


def test_greenhouse_adapter_refuses_when_robots_returns_403():
    api_called = False

    def handler(request):
        nonlocal api_called
        if request.url.path == "/robots.txt":
            return httpx.Response(403)
        api_called = True
        return httpx.Response(200, json={"jobs": []})

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(RobotsDisallowed),
    ):
        GreenhouseAdapter().fetch(
            client,
            SourceSelection(provider="greenhouse", board="acme", company_name="Acme"),
        )

    assert api_called is False


def test_playwright_persists_captured_json_when_dom_jobs_are_available(
    monkeypatch,
):
    class FakePlaywrightError(Exception):
        pass

    class FakeResponse:
        url = "https://careers.example.test/api/jobs"
        headers: ClassVar[dict[str, str]] = {"content-type": "application/json"}

        @staticmethod
        def json():
            return [
                {
                    "id": "api-job-1",
                    "title": "API Backend Engineer",
                    "location": "Remote",
                    "url": "/apply/api-job-1",
                }
            ]

    class FakeField:
        def __init__(self, value):
            self.value = value

        def inner_text(self):
            return self.value

        def get_attribute(self, name):
            return self.value if name == "href" else None

    class FakeCard:
        def locator(self, selector):
            values = {
                "h2": "DOM Backend Engineer",
                "a": "/apply/dom-job-1",
                "p": "Karachi",
            }
            return FakeField(values[selector])

    class FakePage:
        def on(self, event, callback):
            self.response_callback = callback

        def goto(self, url, *, wait_until, timeout):
            self.response_callback(FakeResponse())

        @staticmethod
        def locator(selector):
            assert selector == "article"
            return types.SimpleNamespace(all=lambda: [FakeCard()])

    class FakeContext:
        @staticmethod
        def route(pattern, handler):
            pass

        @staticmethod
        def new_page():
            return FakePage()

        @staticmethod
        def close():
            pass

    class FakeBrowser:
        @staticmethod
        def new_context():
            return FakeContext()

        @staticmethod
        def close():
            pass

    class FakePlaywrightManager:
        def __enter__(self):
            return types.SimpleNamespace(
                chromium=types.SimpleNamespace(
                    launch=lambda headless: FakeBrowser()
                )
            )

        def __exit__(self, exc_type, exc_value, traceback):
            return False

    playwright = types.ModuleType("playwright")
    playwright.__path__ = []
    sync_api = types.ModuleType("playwright.sync_api")
    sync_api.Error = FakePlaywrightError
    sync_api.sync_playwright = FakePlaywrightManager
    monkeypatch.setitem(sys.modules, "playwright", playwright)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", sync_api)
    monkeypatch.setattr(source_adapters, "_robots_allowed", lambda client, url: True)

    with httpx.Client() as client:
        fetched = source_adapters._fetch_playwright(
            client=client,
            source={"name": "Example"},
            source_key="example",
            config={
                "listing_url": "https://careers.example.test/jobs",
                "selectors": {
                    "job": "article",
                    "title": "h2",
                    "link": "a",
                    "location": "p",
                },
            },
        )

    assert fetched.jobs[0].title == "DOM Backend Engineer"
    assert fetched.discovered_config == {
        "type": "xhr_json",
        "endpoint": "https://careers.example.test/api/jobs",
        "mapping": {
            "items_path": "",
            "fields": {
                "id": "id",
                "title": "title",
                "location": "location",
                "apply_url": "url",
            },
        },
        "needs_config": False,
    }


def test_greenhouse_adapter_reports_http_404_error():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(404)

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(SourceFetchError) as exc_info,
    ):
        GreenhouseAdapter().fetch(
            client,
            SourceSelection(provider="greenhouse", board="missing", company_name="Missing"),
        )

    msg = str(exc_info.value)
    assert "HTTP 404" in msg
    assert "boards-api.greenhouse.io" in msg
    assert "content=true" not in msg


def test_greenhouse_adapter_reports_http_500_error(monkeypatch):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(500)

    monkeypatch.setattr(adapters.time, "sleep", lambda _: None)
    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(SourceFetchError) as exc_info,
    ):
        GreenhouseAdapter().fetch(
            client,
            SourceSelection(provider="greenhouse", board="acme", company_name="Acme"),
        )

    msg = str(exc_info.value)
    assert "HTTP 500" in msg
    assert "boards-api.greenhouse.io" in msg


def test_greenhouse_adapter_reports_timeout_error(monkeypatch):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        raise httpx.ReadTimeout("timed out at https://secret.example/?token=xyz")

    monkeypatch.setattr(adapters.time, "sleep", lambda _: None)
    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(SourceFetchError) as exc_info,
    ):
        GreenhouseAdapter().fetch(
            client,
            SourceSelection(provider="greenhouse", board="acme", company_name="Acme"),
        )

    msg = str(exc_info.value)
    assert "timeout" in msg
    assert "boards-api.greenhouse.io" in msg
    assert "token=xyz" not in msg
