import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.services.job_aggregation import adapters, paged_json_post
from app.services.job_aggregation.adapters import NormalizedJob, RobotsDisallowed
from app.services.job_aggregation.catalog import load_source_catalog
from app.services.job_aggregation.engine import _is_it_job
from app.services.job_aggregation.source_adapters import fetch_configured_adapter

SAMPLE_TITLES = [
    "Assistant Manager Finance",
    "Intermediate Software Developer",
    "Senior Staff Accountant",
    "DevOps Engineer",
    "DevSecOps Engineer",
    "DBA & Systems Administrator",
    "Agentic Platform Engineer (AISecOps)",
    "Trainee Software Developer",
    "Senior Business Development Manager",
    "Staff Accountant",
    "Revenue and Pricing Analyst",
]


def _contour_source() -> dict:
    return {
        "name": "Contour Software",
        "career_urls": ["https://contour-software.com/jobs/"],
    }


def _contour_config(**overrides) -> dict:
    config = {
        "type": "paged_json_post",
        "endpoint": "https://contour-software.com/service.php?slug=jobs",
        "page_size": 12,
        "request_body_template": {
            "appliedFacets": {
                "locations": [],
                "timeType": [],
                "jobFamilyGroup": [],
                "workerSubType": [],
            },
            "limit": 12,
            "offset": 0,
            "searchText": "",
        },
        "items_path": "jobPostings",
        "total_path": "total",
        "mapping": {
            "title": "title",
            "external_id": "bulletFields[0]",
            "location": "locationsText",
            "link_template": "https://contour-software.com/job-detail/?jobPath={externalPath}&jobTitle={title}",
        },
        "needs_config": False,
    }
    config.update(overrides)
    return config


def _make_posting(job_id: str, title: str, path: str | None = None) -> dict:
    return {
        "title": title,
        "externalPath": path or f"/job/Karachi/{title.replace(' ', '-')}_{job_id}",
        "timeType": "Full time",
        "locationsText": "Karachi, Pakistan",
        "postedOn": "Posted Today",
        "bulletFields": [job_id],
    }


@pytest.fixture(autouse=True)
def clear_caches(monkeypatch):
    adapters._robots_cache.clear()
    adapters._circuit_states.clear()
    monkeypatch.setattr(paged_json_post.time, "sleep", lambda _: None)


def test_fetches_three_pages_with_expected_offsets():
    offsets_seen: list[int] = []
    all_jobs = [_make_posting(f"R{i:05d}", f"Software Engineer {i}") for i in range(30)]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /wp-admin/\n")
        assert request.method == "POST"
        payload = json.loads(request.content.decode("utf-8"))
        offsets_seen.append(payload["offset"])
        assert payload["limit"] == 12
        start = payload["offset"]
        return httpx.Response(
            200,
            json={"total": 30, "jobPostings": all_jobs[start : start + 12]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_configured_adapter(
            client, _contour_source(), "contour-software", _contour_config()
        )

    assert offsets_seen == [0, 12, 24]
    assert len(result.jobs) == 30
    assert result.complete_snapshot is True
    assert result.jobs[0].external_id == "R00000"
    assert result.jobs[-1].external_id == "R00029"


def test_dedupes_by_external_id_not_title():
    postings = [
        _make_posting("R56045", "Assistant Manager Finance"),
        _make_posting("R56041", "Assistant Manager Finance"),
        _make_posting("R56045", "Assistant Manager Finance (Duplicate ID)"),
        {"title": "Missing ID job", "locationsText": "Lahore", "bulletFields": []},
        _make_posting("", "Empty ID job"),
        _make_posting("R99999", ""),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, json={"total": 3, "jobPostings": postings})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_configured_adapter(
            client, _contour_source(), "contour-software", _contour_config()
        )

    ids = [job.external_id for job in result.jobs]
    assert ids == ["R56045", "R56041"]
    assert result.complete_snapshot is True


def test_link_template_url_encodes_path_and_title():
    posting = _make_posting(
        "R56045",
        "DBA & Systems Engineer",
        path="/job/Karachi/DBA-&-Systems/R56045",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, json={"total": 1, "jobPostings": [posting]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_configured_adapter(
            client, _contour_source(), "contour-software", _contour_config()
        )

    assert len(result.jobs) == 1
    parsed = urlparse(result.jobs[0].apply_url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "contour-software.com"
    assert parsed.path == "/job-detail/"
    qs = parse_qs(parsed.query)
    assert qs["jobPath"] == ["/job/Karachi/DBA-&-Systems/R56045"]
    assert qs["jobTitle"] == ["DBA & Systems Engineer"]
    assert "%26" in result.jobs[0].apply_url


def test_robots_disallow_stops_before_any_post():
    post_called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal post_called
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /service.php\n")
        post_called = True
        return httpx.Response(200, json={"total": 0, "jobPostings": []})

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(RobotsDisallowed),
    ):
        fetch_configured_adapter(
            client, _contour_source(), "contour-software", _contour_config()
        )

    assert post_called is False


def test_page_two_500_returns_partial_incomplete_snapshot():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        payload = json.loads(request.content.decode("utf-8"))
        if payload["offset"] == 0:
            return httpx.Response(
                200,
                json={
                    "total": 24,
                    "jobPostings": [
                        _make_posting(f"R{i:05d}", f"Dev {i}") for i in range(12)
                    ],
                },
            )
        return httpx.Response(500)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_configured_adapter(
            client, _contour_source(), "contour-software", _contour_config()
        )

    assert len(result.jobs) == 12
    assert result.complete_snapshot is False
    assert result.warnings
    assert "HTTP 500" in result.warnings[0]


def test_page_cap_stops_at_twenty_pages():
    pages_fetched = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal pages_fetched
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        pages_fetched += 1
        payload = json.loads(request.content.decode("utf-8"))
        start = payload["offset"]
        return httpx.Response(
            200,
            json={
                "total": 500,
                "jobPostings": [
                    _make_posting(f"R{i:05d}", f"Engineer {i}")
                    for i in range(start, start + 12)
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_configured_adapter(
            client,
            _contour_source(),
            "contour-software",
            _contour_config(max_pages=50),
        )

    assert pages_fetched == 20
    assert len(result.jobs) == 240
    assert result.complete_snapshot is False


def test_it_filter_on_sample_titles_and_catalog_loads():
    kept = []
    dropped = []
    for idx, title in enumerate(SAMPLE_TITLES):
        job = NormalizedJob(
            provider="paged_json_post",
            board="contour-software",
            external_id=f"R{idx:05d}",
            title=title,
            company_name="Contour Software",
            description="",
            location="Karachi",
            apply_url=f"https://contour-software.com/job-detail/?jobPath=%2F{idx}",
        )
        if _is_it_job(job):
            kept.append(title)
        else:
            dropped.append(title)

    assert "Intermediate Software Developer" in kept
    assert "DevOps Engineer" in kept
    assert "DevSecOps Engineer" in kept
    assert "DBA & Systems Administrator" in kept
    assert "Agentic Platform Engineer (AISecOps)" in kept
    assert "Trainee Software Developer" in kept
    assert "Assistant Manager Finance" in dropped
    assert "Senior Staff Accountant" in dropped
    assert "Senior Business Development Manager" in dropped
    assert "Staff Accountant" in dropped

    catalog = load_source_catalog()
    contour = next(s for s in catalog if s.name == "Contour Software")
    assert contour.needs_config is False
    assert contour.adapters[0].type == "paged_json_post"
