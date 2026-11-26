from __future__ import annotations

import html
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, urlparse
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "SkillioJobAggregator/1.0"
_ALLOWED_HOSTS = {
    "boards-api.greenhouse.io",
    "api.lever.co",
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


@dataclass(frozen=True)
class SourceSelection:
    provider: str
    board: str
    company_name: str


@dataclass(frozen=True)
class NormalizedJob:
    provider: str
    board: str
    external_id: str
    title: str
    company_name: str
    description: str
    location: str
    apply_url: str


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
    parsed = urlparse(url)
    host = parsed.hostname
    if parsed.scheme != "https" or host not in _ALLOWED_HOSTS:
        raise SourceFetchError("Refusing to fetch an unapproved aggregation host")
    return host


def _robots_allowed(client: httpx.Client, url: str) -> bool:
    host = _host(url)
    now = time.monotonic()
    cached = _robots_cache.get(host)
    if cached and cached[0] > now:
        parser = cached[1]
    else:
        response = client.get(f"https://{host}/robots.txt")
        if response.status_code in {401, 403}:
            return False
        if 400 <= response.status_code < 500:
            parser = RobotFileParser()
            parser.set_url(f"https://{host}/robots.txt")
            parser.parse([])
        elif response.status_code >= 500 or response.is_redirect:
            raise SourceFetchError(
                f"Could not verify robots.txt for {host} (HTTP {response.status_code})"
            )
        else:
            if len(response.content) > 256_000:
                raise SourceFetchError(f"robots.txt from {host} is too large")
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

    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = client.get(url, params=params, headers={"User-Agent": USER_AGENT})
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < 2:
                    retry_after = response.headers.get("Retry-After", "")
                    try:
                        delay = min(max(float(retry_after), 0.0), 5.0)
                    except ValueError:
                        delay = 0.25 * (2**attempt)
                    time.sleep(delay)
                    continue
            response.raise_for_status()
            if len(response.content) > _MAX_RESPONSE_BYTES:
                raise SourceFetchError(f"Response from {host} exceeds size limit")
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(0.25 * (2**attempt))

    failures, _ = _circuit_states.get(host, (0, 0.0))
    failures += 1
    _circuit_states[host] = (
        failures,
        time.monotonic() if failures >= _CIRCUIT_FAILURE_LIMIT else 0.0,
    )
    raise SourceFetchError(f"Failed to fetch from {host} after retries") from last_error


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
    ) -> list[NormalizedJob]:
        board = quote(selection.board, safe="")
        url = f"https://{self.host}/v1/boards/{board}/jobs"
        payload = _get_json(client, url, params={"content": "true"})
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError("Greenhouse returned an unexpected job list")
        jobs: list[NormalizedJob] = []
        for item in payload["jobs"][:_MAX_JOBS_PER_SOURCE]:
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
        return jobs


class LeverAdapter:
    provider = "lever"
    host = "api.lever.co"

    def fetch(
        self, client: httpx.Client, selection: SourceSelection
    ) -> list[NormalizedJob]:
        site = quote(selection.board, safe="")
        url = f"https://{self.host}/v0/postings/{site}"
        jobs: list[NormalizedJob] = []
        offset = 0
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
        return jobs


ADAPTERS = {
    "greenhouse": GreenhouseAdapter(),
    "lever": LeverAdapter(),
}


def adapter_for(provider: str) -> GreenhouseAdapter | LeverAdapter:
    try:
        return ADAPTERS[provider]
    except KeyError as exc:
        raise ValueError(f"Unsupported job source: {provider}") from exc
