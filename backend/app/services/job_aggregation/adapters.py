from __future__ import annotations

import html
import ipaddress
import logging
import random
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

logger = logging.getLogger(__name__)

USER_AGENT = "SkillioJobAggregator/1.0"
_ALLOWED_HOSTS = {
    "boards-api.greenhouse.io",
    "api.lever.co",
    "api.ashbyhq.com",
    "api.smartrecruiters.com",
    "apply.workable.com",
}
_MAX_RESPONSE_BYTES = 2_000_000
_MAX_JOBS_PER_SOURCE = 250
_ROBOTS_CACHE_SECONDS = 3600
_CIRCUIT_FAILURE_LIMIT = 5
_CIRCUIT_COOLDOWN_SECONDS = 60.0
_robots_cache: dict[str, tuple[float, RobotFileParser]] = {}
_circuit_states: dict[str, tuple[int, float]] = {}


class SourceFetchError(RuntimeError):
    pass


class RobotsDisallowed(SourceFetchError):
    pass


class SourceSelection(BaseModel):
    provider: str
    board: str
    company_name: str


class NormalizedJob(BaseModel):
    provider: str = Field(min_length=1, max_length=40)
    board: str = Field(min_length=1, max_length=100)
    external_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    company_name: str = Field(min_length=1, max_length=200)
    description: str = Field(max_length=100_000)
    location: str = Field(min_length=1, max_length=200)
    apply_url: str = Field(min_length=1, max_length=1000)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("apply_url")
    @classmethod
    def secure_apply_url(cls, value: str) -> str:
        if urlparse(value).scheme != "https":
            raise ValueError("Job application URLs must use HTTPS")
        return value


@dataclass(frozen=True)
class SourceFetchResult:
    jobs: list[NormalizedJob]
    complete_snapshot: bool
    warnings: list[str] = field(default_factory=list)
    discovered_config: dict[str, Any] | None = None


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        value = data.strip()
        if value:
            self.parts.append(value)


def _plain_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    parser = _TextExtractor()
    parser.feed(html.unescape(value))
    return " ".join(" ".join(parser.parts).split())


def _host(url: str) -> str:
    host = _validated_public_host(url)
    if host not in _ALLOWED_HOSTS and not host.endswith(".recruitee.com"):
        raise SourceFetchError("Refusing to fetch an unapproved aggregation host")
    return host


def _validated_public_host(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.hostname.lower() if parsed.hostname else None
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or host == "localhost"
        or "." not in host
    ):
        raise SourceFetchError("Refusing to fetch an unapproved aggregation host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if not address.is_global:
        raise SourceFetchError("Refusing to fetch an unapproved aggregation host")
    return host


def _describe_http_error(exc: httpx.HTTPError) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    return f"network error: {type(exc).__name__}"


def _request_with_retry(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, str] | None = None,
    allow_client_errors: bool = False,
) -> httpx.Response:
    host = _validated_public_host(url)
    for attempt in range(3):
        try:
            response = client.get(
                url, params=params, headers={"User-Agent": USER_AGENT}
            )
            if (response.status_code == 429 or response.status_code >= 500) and attempt < 2:
                    retry_after = response.headers.get("Retry-After", "")
                    try:
                        base_delay = min(max(float(retry_after), 0.0), 5.0)
                    except ValueError:
                        base_delay = 0.25 * (2**attempt)
                    time.sleep(min(base_delay * random.uniform(0.75, 1.25), 5.0))
                    continue
            if response.status_code >= 400 and not allow_client_errors:
                raise SourceFetchError(
                    f"Source {host} returned HTTP {response.status_code}"
                )
            if response.status_code < 400:
                response.raise_for_status()
            if len(response.content) > _MAX_RESPONSE_BYTES:
                raise SourceFetchError(
                    f"Response from {host} exceeds size limit"
                )
            return response
        except SourceFetchError:
            raise
        except httpx.HTTPError as exc:
            if attempt == 2:
                raise SourceFetchError(
                    f"Failed to fetch from {host} after retries: {_describe_http_error(exc)}"
                ) from exc
            time.sleep(0.25 * (2**attempt) * random.uniform(0.75, 1.25))
    raise SourceFetchError(f"Failed to fetch from {host} after retries")


def _cache_disallow_all(host: str, now: float) -> RobotFileParser:
    parser = RobotFileParser()
    parser.set_url(f"https://{host}/robots.txt")
    parser.parse(["User-agent: *", "Disallow: /"])
    _robots_cache[host] = (now + _ROBOTS_CACHE_SECONDS, parser)
    return parser


def _robots_allowed(client: httpx.Client, url: str) -> bool:
    host = _validated_public_host(url)
    now = time.monotonic()
    cached = _robots_cache.get(host)
    if cached and cached[0] > now:
        parser = cached[1]
    else:
        try:
            response = _request_with_retry(
                client, f"https://{host}/robots.txt", allow_client_errors=True
            )
        except SourceFetchError as exc:
            logger.warning(
                "Could not fetch robots.txt for %s (%s); treating host as disallowed for this run",
                host,
                exc,
            )
            _cache_disallow_all(host, now)
            raise RobotsDisallowed(
                f"robots.txt unavailable for {host}; treating as disallowed"
            ) from exc
        if response.status_code == 403:
            _cache_disallow_all(host, now)
            return False
        if response.status_code == 429:
            logger.warning(
                "robots.txt rate-limited access to %s (HTTP 429); treating host as disallowed for this run",
                host,
            )
            _cache_disallow_all(host, now)
            raise RobotsDisallowed(
                f"robots.txt rate-limited access to {host}; treating as disallowed"
            )
        if 400 <= response.status_code < 500:
            parser = RobotFileParser()
            parser.set_url(f"https://{host}/robots.txt")
            parser.parse([])
        elif response.status_code >= 300:
            logger.warning(
                "Could not verify robots.txt for %s (HTTP %s); treating host as disallowed for this run",
                host,
                response.status_code,
            )
            _cache_disallow_all(host, now)
            raise RobotsDisallowed(
                f"Could not verify robots.txt for {host} (HTTP {response.status_code}); treating as disallowed"
            )
        else:
            if len(response.content) > 256_000:
                logger.warning(
                    "robots.txt from %s is too large; treating host as disallowed for this run",
                    host,
                )
                _cache_disallow_all(host, now)
                raise RobotsDisallowed(
                    f"robots.txt from {host} is too large; treating as disallowed"
                )
            parser = RobotFileParser()
            parser.set_url(f"https://{host}/robots.txt")
            parser.parse(response.text.splitlines())
        _robots_cache[host] = (now + _ROBOTS_CACHE_SECONDS, parser)
    return parser.can_fetch(USER_AGENT, url)


def _circuit_is_open(host: str) -> bool:
    failures, opened_at = _circuit_states.get(host, (0, 0.0))
    if failures < _CIRCUIT_FAILURE_LIMIT:
        return False
    if time.monotonic() - opened_at < _CIRCUIT_COOLDOWN_SECONDS:
        return True
    _circuit_states[host] = (_CIRCUIT_FAILURE_LIMIT - 1, opened_at)
    return False


def _get_json(
    client: httpx.Client, url: str, *, params: dict[str, str] | None = None
) -> Any:
    host = _host(url)
    if _circuit_is_open(host):
        raise SourceFetchError(f"Circuit breaker is open for {host}")
    if not _robots_allowed(client, url):
        raise RobotsDisallowed(f"robots.txt disallows access to {url}")

    try:
        payload = _request_with_retry(client, url, params=params).json()
        _circuit_states.pop(host, None)
        return payload
    except SourceFetchError as exc:
        last_error: Exception = exc
    except ValueError as exc:
        last_error = exc

    failures, _ = _circuit_states.get(host, (0, 0.0))
    failures += 1
    _circuit_states[host] = (
        failures,
        time.monotonic() if failures >= _CIRCUIT_FAILURE_LIMIT else 0.0,
    )
    if isinstance(last_error, SourceFetchError):
        raise SourceFetchError(str(last_error)) from last_error
    raise SourceFetchError(
        f"Failed to fetch from {host}: invalid JSON ({type(last_error).__name__})"
    ) from last_error


def _normalize(
    *,
    selection: SourceSelection,
    external_id: Any,
    title: Any,
    description: Any,
    location: Any,
    apply_url: Any,
) -> NormalizedJob | None:
    values = [
        str(value).strip() if value is not None else ""
        for value in (external_id, title, apply_url)
    ]
    job_id, clean_title, clean_url = values
    clean_description = _plain_text(description)
    clean_location = str(location or "").strip() or "Not specified"
    if not job_id or not clean_title or not clean_url:
        return None
    if urlparse(clean_url).scheme != "https":
        return None
    return NormalizedJob(
        provider=selection.provider,
        board=selection.board,
        external_id=job_id[:200],
        title=clean_title[:200],
        company_name=selection.company_name[:200],
        description=clean_description[:100_000],
        location=clean_location[:200],
        apply_url=clean_url[:1000],
    )


class GreenhouseAdapter:
    provider = "greenhouse"
    host = "boards-api.greenhouse.io"

    def fetch(
        self, client: httpx.Client, selection: SourceSelection
    ) -> SourceFetchResult:
        board = quote(selection.board, safe="")
        url = f"https://{self.host}/v1/boards/{board}/jobs"
        payload = _get_json(client, url, params={"content": "true"})
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError("Greenhouse returned an unexpected job list")
        jobs: list[NormalizedJob] = []
        source_jobs = payload["jobs"]
        jobs: list[NormalizedJob] = []
        for item in source_jobs[:_MAX_JOBS_PER_SOURCE]:
            if not isinstance(item, dict):
                continue
            location = item.get("location")
            if isinstance(location, dict):
                location = location.get("name")
            normalized = _normalize(
                selection=selection,
                external_id=item.get("id"),
                title=item.get("title"),
                description=item.get("content"),
                location=location,
                apply_url=item.get("absolute_url"),
            )
            if normalized:
                jobs.append(normalized)
        return SourceFetchResult(
            jobs=jobs, complete_snapshot=len(source_jobs) <= _MAX_JOBS_PER_SOURCE
        )


class LeverAdapter:
    provider = "lever"
    host = "api.lever.co"

    def fetch(
        self, client: httpx.Client, selection: SourceSelection
    ) -> SourceFetchResult:
        site = quote(selection.board, safe="")
        url = f"https://{self.host}/v0/postings/{site}"
        jobs: list[NormalizedJob] = []
        offset = 0
        complete_snapshot = True
        while offset < _MAX_JOBS_PER_SOURCE:
            limit = min(100, _MAX_JOBS_PER_SOURCE - offset)
            payload = _get_json(
                client,
                url,
                params={"mode": "json", "skip": str(offset), "limit": str(limit)},
            )
            if not isinstance(payload, list):
                raise SourceFetchError("Lever returned an unexpected job list")
            for item in payload:
                if not isinstance(item, dict):
                    continue
                categories = item.get("categories")
                location = categories.get("location") if isinstance(categories, dict) else ""
                normalized = _normalize(
                    selection=selection,
                    external_id=item.get("id"),
                    title=item.get("text"),
                    description=item.get("descriptionPlain") or item.get("description"),
                    location=location,
                    apply_url=item.get("hostedUrl"),
                )
                if normalized:
                    jobs.append(normalized)
            offset += len(payload)
            if len(payload) < limit:
                break
            if offset >= _MAX_JOBS_PER_SOURCE:
                complete_snapshot = False
        return SourceFetchResult(jobs=jobs, complete_snapshot=complete_snapshot)


class AshbyAdapter:
    provider = "ashby"
    host = "api.ashbyhq.com"

    def fetch(
        self, client: httpx.Client, selection: SourceSelection
    ) -> SourceFetchResult:
        board = quote(selection.board, safe="")
        payload = _get_json(
            client, f"https://{self.host}/posting-api/job-board/{board}"
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError("Ashby returned an unexpected job list")
        source_jobs = payload["jobs"][:_MAX_JOBS_PER_SOURCE]
        jobs = [
            normalized
            for item in source_jobs
            if isinstance(item, dict)
            if (
                normalized := _normalize(
                    selection=selection,
                    external_id=item.get("id") or item.get("jobUrl"),
                    title=item.get("title"),
                    description=item.get("descriptionHtml")
                    or item.get("description"),
                    location=item.get("location") or item.get("locationName"),
                    apply_url=item.get("applyUrl") or item.get("jobUrl"),
                )
            )
        ]
        return SourceFetchResult(
            jobs=jobs, complete_snapshot=len(payload["jobs"]) <= _MAX_JOBS_PER_SOURCE
        )


class SmartRecruitersAdapter:
    provider = "smartrecruiters"
    host = "api.smartrecruiters.com"

    def fetch(
        self, client: httpx.Client, selection: SourceSelection
    ) -> SourceFetchResult:
        company = quote(selection.board, safe="")
        url = f"https://{self.host}/v1/companies/{company}/postings"
        postings: list[dict[str, Any]] = []
        total_found = 0
        while len(postings) < _MAX_JOBS_PER_SOURCE:
            page_limit = min(100, _MAX_JOBS_PER_SOURCE - len(postings))
            payload = _get_json(
                client,
                url,
                params={"limit": str(page_limit), "offset": str(len(postings))},
            )
            if not isinstance(payload, dict) or not isinstance(
                payload.get("content"), list
            ):
                raise SourceFetchError(
                    "SmartRecruiters returned an unexpected job list"
                )
            page = payload["content"]
            if not all(isinstance(item, dict) for item in page):
                raise SourceFetchError(
                    "SmartRecruiters returned an invalid posting record"
                )
            postings.extend(page)
            total_found = int(payload.get("totalFound", len(postings)))
            if not page or len(postings) >= total_found:
                break
        jobs: list[NormalizedJob] = []
        for item in postings:
            if not isinstance(item, dict):
                continue
            location_data = item.get("location")
            if isinstance(location_data, dict):
                location = ", ".join(
                    str(location_data.get(key)).strip()
                    for key in ("city", "region", "country")
                    if location_data.get(key)
                )
            else:
                location = location_data
            details = item.get("jobAd")
            description = ""
            if isinstance(details, dict):
                sections = details.get("sections")
                if isinstance(sections, list):
                    description = " ".join(
                        str(section.get("text", ""))
                        for section in sections
                        if isinstance(section, dict)
                    )
            normalized = _normalize(
                selection=selection,
                external_id=item.get("id"),
                title=item.get("name"),
                description=description,
                location=location,
                apply_url=item.get("applyUrl")
                or item.get("postingUrl")
                or item.get("url"),
            )
            if normalized:
                jobs.append(normalized)
        return SourceFetchResult(
            jobs=jobs,
            complete_snapshot=len(postings) >= total_found
            and len(postings) < _MAX_JOBS_PER_SOURCE,
        )


class WorkableAdapter:
    provider = "workable"
    host = "apply.workable.com"

    def fetch(
        self, client: httpx.Client, selection: SourceSelection
    ) -> SourceFetchResult:
        account = quote(selection.board, safe="")
        payload = _get_json(
            client,
            f"https://{self.host}/api/v1/widget/accounts/{account}",
        )
        if isinstance(payload, list):
            source_jobs = payload
        elif isinstance(payload, dict):
            source_jobs = payload.get("jobs")
            if not isinstance(source_jobs, list):
                data = payload.get("data")
                source_jobs = data.get("jobs") if isinstance(data, dict) else None
        else:
            source_jobs = None
        if not isinstance(source_jobs, list):
            raise SourceFetchError("Workable returned an unexpected widget response")
        jobs: list[NormalizedJob] = []
        for item in source_jobs[:_MAX_JOBS_PER_SOURCE]:
            if not isinstance(item, dict):
                continue
            location = item.get("location")
            if isinstance(location, dict):
                location = location.get("city") or location.get("name")
            normalized = _normalize(
                selection=selection,
                external_id=item.get("shortcode")
                or item.get("id")
                or item.get("url"),
                title=item.get("title") or item.get("name"),
                description=item.get("description") or item.get("descriptionHtml"),
                location=location,
                apply_url=item.get("url")
                or item.get("application_url")
                or item.get("apply_url"),
            )
            if normalized:
                jobs.append(normalized)
        return SourceFetchResult(
            jobs=jobs, complete_snapshot=len(source_jobs) <= _MAX_JOBS_PER_SOURCE
        )


class RecruiteeAdapter:
    provider = "recruitee"

    def fetch(
        self, client: httpx.Client, selection: SourceSelection
    ) -> SourceFetchResult:
        company = quote(selection.board, safe="")
        payload = _get_json(
            client, f"https://{company}.recruitee.com/api/offers/"
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("offers"), list):
            raise SourceFetchError("Recruitee returned an unexpected job list")
        source_jobs = payload["offers"][:_MAX_JOBS_PER_SOURCE]
        jobs: list[NormalizedJob] = []
        for item in source_jobs:
            if not isinstance(item, dict):
                continue
            location_parts = [
                str(item.get(key)).strip()
                for key in ("city", "country")
                if item.get(key)
            ]
            normalized = _normalize(
                selection=selection,
                external_id=item.get("id"),
                title=item.get("title"),
                description=item.get("description"),
                location=", ".join(location_parts),
                apply_url=item.get("careers_apply_url")
                or item.get("careers_url"),
            )
            if normalized:
                jobs.append(normalized)
        return SourceFetchResult(
            jobs=jobs, complete_snapshot=len(payload["offers"]) <= _MAX_JOBS_PER_SOURCE
        )


ADAPTERS: dict[str, Any] = {
    "greenhouse": GreenhouseAdapter(),
    "lever": LeverAdapter(),
    "ashby": AshbyAdapter(),
    "smartrecruiters": SmartRecruitersAdapter(),
    "workable": WorkableAdapter(),
    "recruitee": RecruiteeAdapter(),
}


def adapter_for(provider: str) -> Any:
    try:
        return ADAPTERS[provider]
    except KeyError as exc:
        raise ValueError(f"Unsupported job source: {provider}") from exc
