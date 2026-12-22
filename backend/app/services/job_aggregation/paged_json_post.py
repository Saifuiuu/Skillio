from __future__ import annotations

import copy
import logging
import random
import re
import time
from typing import Any
from urllib.parse import quote, urlparse

import httpx

from app.services.job_aggregation.adapters import (
    _CIRCUIT_FAILURE_LIMIT,
    _MAX_RESPONSE_BYTES,
    USER_AGENT,
    NormalizedJob,
    RobotsDisallowed,
    SourceFetchError,
    SourceFetchResult,
    _circuit_is_open,
    _circuit_states,
    _describe_http_error,
    _robots_allowed,
    _validated_public_host,
)

logger = logging.getLogger(__name__)

DEFAULT_PAGE_SIZE = 12
HARD_MAX_PAGES = 20
PAGE_DELAY_SECONDS = 0.5
_MAX_PAGE_SIZE = 100
_MAX_RETRIES = 3

_PATH_TOKEN_RE = re.compile(r"([^\.\[\]]+)|\[(\d+)\]")
_PLACEHOLDER_RE = re.compile(r"\{([A-Za-z0-9_.\[\]]+)\}")


def _read_path(value: Any, path: str | None) -> Any:
    if not path:
        return value
    current: Any = value
    for match in _PATH_TOKEN_RE.finditer(path):
        key, index_text = match.groups()
        if key is not None:
            if isinstance(current, dict):
                current = current.get(key)
            else:
                return None
        elif index_text is not None:
            index = int(index_text)
            if isinstance(current, list) and index < len(current):
                current = current[index]
            else:
                return None
    return current


def _render_link(template: str, item: dict[str, Any]) -> str:
    def _replace(match: re.Match[str]) -> str:
        field_path = match.group(1)
        raw_value = _read_path(item, field_path)
        return quote(str(raw_value or "").strip(), safe="")

    return _PLACEHOLDER_RE.sub(_replace, template)


def _allowed_hosts_from_source(source: dict[str, Any]) -> set[str]:
    hosts: set[str] = set()
    career_urls = source.get("career_urls") or []
    if isinstance(career_urls, str):
        career_urls = [career_urls]
    for url in career_urls:
        if isinstance(url, str) and url.strip():
            hostname = urlparse(url.strip()).hostname
            if hostname:
                hosts.add(hostname.lower())
    return hosts


def _validate_configured_host(url: str, allowed_hosts: set[str]) -> str:
    host = _validated_public_host(url)
    if allowed_hosts and host not in allowed_hosts:
        raise SourceFetchError(
            f"Refusing to fetch host {host} outside configured career_urls"
        )
    return host


def _post_json_with_retry(
    client: httpx.Client,
    url: str,
    json_body: dict[str, Any],
    allowed_hosts: set[str],
) -> Any:
    host = _validate_configured_host(url, allowed_hosts)
    if _circuit_is_open(host):
        raise SourceFetchError(f"Circuit breaker is open for {host}")

    last_error: Exception | None = None
    for attempt in range(_MAX_RETRIES):
        try:
            response = client.post(
                url,
                json=json_body,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            if (
                response.status_code == 429 or response.status_code >= 500
            ) and attempt < _MAX_RETRIES - 1:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    base_delay = min(max(float(retry_after), 0.0), 5.0)
                except ValueError:
                    base_delay = 0.25 * (2**attempt)
                time.sleep(min(base_delay * random.uniform(0.75, 1.25), 5.0))
                continue
            if response.status_code >= 400:
                last_error = SourceFetchError(
                    f"Source {host} returned HTTP {response.status_code}"
                )
                break
            if len(response.content) > _MAX_RESPONSE_BYTES:
                last_error = SourceFetchError(
                    f"Response from {host} exceeds size limit"
                )
                break
            payload = response.json()
            _circuit_states.pop(host, None)
            return payload
        except SourceFetchError as exc:
            last_error = exc
            break
        except httpx.HTTPError as exc:
            last_error = SourceFetchError(
                f"Failed to fetch from {host} after retries: {_describe_http_error(exc)}"
            )
            if attempt == _MAX_RETRIES - 1:
                break
            time.sleep(0.25 * (2**attempt) * random.uniform(0.75, 1.25))
        except ValueError as exc:
            last_error = SourceFetchError(
                f"Failed to fetch from {host}: invalid JSON ({type(exc).__name__})"
            )
            break

    failures, _ = _circuit_states.get(host, (0, 0.0))
    failures += 1
    _circuit_states[host] = (
        failures,
        time.monotonic() if failures >= _CIRCUIT_FAILURE_LIMIT else 0.0,
    )
    raise SourceFetchError(
        str(last_error or f"Failed to fetch from {host} after retries")
    ) from last_error


def fetch_paged_json_post(
    client: httpx.Client,
    source: dict[str, Any],
    source_key: str,
    config: dict[str, Any],
) -> SourceFetchResult:
    endpoint = config.get("endpoint")
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise SourceFetchError("paged_json_post endpoint is not configured")
    endpoint = endpoint.strip()

    mapping = config.get("mapping")
    if not isinstance(mapping, dict):
        raise SourceFetchError("paged_json_post mapping is not configured")
    title_path = mapping.get("title")
    id_path = mapping.get("external_id")
    location_path = mapping.get("location")
    link_template = mapping.get("link_template")
    if (
        not isinstance(title_path, str)
        or not isinstance(id_path, str)
        or not isinstance(link_template, str)
        or not link_template.strip()
    ):
        raise SourceFetchError(
            "paged_json_post mapping requires title, external_id, and link_template"
        )

    items_path = str(config.get("items_path") or "jobPostings")
    total_path = str(config.get("total_path") or "total")
    raw_page_size = config.get("page_size", DEFAULT_PAGE_SIZE)
    page_size = (
        max(1, min(int(raw_page_size), _MAX_PAGE_SIZE))
        if isinstance(raw_page_size, int) and not isinstance(raw_page_size, bool)
        else DEFAULT_PAGE_SIZE
    )
    raw_max_pages = config.get("max_pages", HARD_MAX_PAGES)
    max_pages = (
        max(1, min(int(raw_max_pages), HARD_MAX_PAGES))
        if isinstance(raw_max_pages, int) and not isinstance(raw_max_pages, bool)
        else HARD_MAX_PAGES
    )
    body_template = config.get("request_body_template")
    if not isinstance(body_template, dict):
        body_template = {}

    allowed_hosts = _allowed_hosts_from_source(source)
    endpoint_host = _validate_configured_host(endpoint, allowed_hosts)

    sample_link = _PLACEHOLDER_RE.sub("sample", link_template)
    link_host = _validate_configured_host(sample_link, allowed_hosts)

    # Check robots.txt for both the API endpoint and the public link host before any POST.
    if not _robots_allowed(client, endpoint):
        raise RobotsDisallowed(f"robots.txt disallows access to {endpoint_host}")
    if link_host != endpoint_host and not _robots_allowed(client, sample_link):
        raise RobotsDisallowed(f"robots.txt disallows access to {link_host}")

    company_name = str(source.get("name") or source_key)
    jobs: list[NormalizedJob] = []
    seen_ids: set[str] = set()
    duplicate_count = 0
    warnings: list[str] = []
    total: int | None = None
    had_error = False
    reached_end = False

    for page_index in range(max_pages):
        offset = page_index * page_size
        if page_index > 0:
            time.sleep(PAGE_DELAY_SECONDS)

        body = copy.deepcopy(body_template)
        body["limit"] = page_size
        body["offset"] = offset

        try:
            payload = _post_json_with_retry(client, endpoint, body, allowed_hosts)
        except SourceFetchError as exc:
            if page_index == 0:
                raise
            warnings.append(f"Stopped at offset {offset}: {exc}")
            had_error = True
            break

        if not isinstance(payload, dict):
            message = "paged_json_post returned an unexpected JSON object"
            if page_index == 0:
                raise SourceFetchError(message)
            warnings.append(f"Stopped at offset {offset}: {message}")
            had_error = True
            break

        items = _read_path(payload, items_path)
        if not isinstance(items, list):
            message = "paged_json_post items_path did not resolve to a list"
            if page_index == 0:
                raise SourceFetchError(message)
            warnings.append(f"Stopped at offset {offset}: {message}")
            had_error = True
            break

        raw_total = _read_path(payload, total_path)
        if (
            total is None
            and isinstance(raw_total, int)
            and not isinstance(raw_total, bool)
            and raw_total >= 0
        ):
            total = raw_total

        if not items:
            if total is None or offset >= total:
                reached_end = True
            break

        for item in items:
            if not isinstance(item, dict):
                continue
            raw_id = _read_path(item, id_path)
            raw_title = _read_path(item, title_path)
            external_id = str(raw_id).strip() if raw_id is not None else ""
            title = str(raw_title).strip() if raw_title is not None else ""
            if not external_id or not title:
                continue
            if external_id in seen_ids:
                duplicate_count += 1
                continue
            seen_ids.add(external_id)

            raw_location = (
                _read_path(item, location_path)
                if isinstance(location_path, str) and location_path
                else None
            )
            location = str(raw_location).strip() if raw_location is not None else ""
            apply_url = _render_link(link_template, item)
            try:
                jobs.append(
                    NormalizedJob(
                        provider="paged_json_post",
                        board=source_key,
                        external_id=external_id[:200],
                        title=title[:200],
                        company_name=company_name[:200],
                        description="",
                        location=(location or "Not specified")[:200],
                        apply_url=apply_url[:1000],
                    )
                )
            except ValueError as exc:
                logger.debug(
                    "Skipping invalid paged_json_post job %s: %s", external_id, exc
                )

        if total is not None and offset + page_size >= total:
            reached_end = True
            break

    complete_snapshot = (
        not had_error
        and reached_end
        and (
            (total is None and not had_error)
            or (total is not None and len(seen_ids) + duplicate_count >= total)
        )
    )
    return SourceFetchResult(
        jobs=jobs,
        complete_snapshot=complete_snapshot,
        warnings=warnings,
    )
