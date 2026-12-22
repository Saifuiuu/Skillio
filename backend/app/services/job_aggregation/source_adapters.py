from __future__ import annotations

import json
import logging
import re
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from soupsieve import SelectorSyntaxError

from app.services.job_aggregation.adapters import (
    _MAX_JOBS_PER_SOURCE as MAX_JOBS_PER_SOURCE,
)
from app.services.job_aggregation.adapters import (
    NormalizedJob,
    RobotsDisallowed,
    SourceFetchError,
    SourceFetchResult,
    SourceSelection,
    _host,
    _request_with_retry,
    _robots_allowed,
    _validated_public_host,
    adapter_for,
)
from app.services.job_aggregation.paged_json_post import fetch_paged_json_post

logger = logging.getLogger(__name__)

_JOB_ID_KEYS = ("id", "shortcode", "jobId", "externalId", "job_id")
_TITLE_KEYS = ("title", "name", "jobTitle", "position")
_DESCRIPTION_KEYS = ("description", "descriptionHtml", "descriptionPlain", "content")
_LOCATION_KEYS = ("location", "locations", "city", "workplace")
_URL_KEYS = (
    "applyUrl",
    "applicationUrl",
    "application_url",
    "careers_apply_url",
    "careers_url",
    "hostedUrl",
    "absolute_url",
    "jobUrl",
    "url",
)


def _read_path(value: Any, path: str | None) -> Any:
    if not path:
        return value
    current = value
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list) and part.isdigit():
            index = int(part)
            current = current[index] if index < len(current) else None
        else:
            return None
    return current


def _first_value(item: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _find_job_list(payload: Any, path: str = "") -> tuple[list[dict[str, Any]], str] | None:
    if isinstance(payload, list):
        if (
            payload
            and all(isinstance(item, dict) for item in payload)
            and any(_first_value(item, _TITLE_KEYS) for item in payload)
        ):
            return payload, path
        return None
    if isinstance(payload, dict):
        for key, value in payload.items():
            result = _find_job_list(value, f"{path}.{key}" if path else key)
            if result is not None:
                return result
    return None

def _infer_mapping(items: list[dict[str, Any]], items_path: str) -> dict[str, Any]:
    example = next(
        (
            item
            for item in items
            if _first_value(item, _TITLE_KEYS)
            and (_first_value(item, _LOCATION_KEYS) or _first_value(item, _URL_KEYS))
        ),
        None,
    )
    if example is None:
        raise SourceFetchError("JSON response has no job-like records")

    def matching_key(keys: tuple[str, ...]) -> str | None:
        return next((key for key in keys if example.get(key) not in (None, "")), None)

    fields = {
        "id": matching_key(_JOB_ID_KEYS),
        "title": matching_key(_TITLE_KEYS),
        "description": matching_key(_DESCRIPTION_KEYS),
        "location": matching_key(_LOCATION_KEYS),
        "apply_url": matching_key(_URL_KEYS),
    }
    return {
        "items_path": items_path,
        "fields": {key: value for key, value in fields.items() if value is not None},
    }


def _to_text(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("name") or value.get("city") or value.get("value")
    if isinstance(value, list):
        return ", ".join(filter(None, (_to_text(item) for item in value)))
    if value is None:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(str(value), "html.parser").get_text(" ")).strip()


def _normalize_mapped(
    payload: Any,
    mapping: dict[str, Any],
    *,
    adapter_type: str,
    source_key: str,
    company_name: str,
    base_url: str,
) -> list[NormalizedJob]:
    items = _read_path(payload, mapping.get("items_path"))
    if not isinstance(items, list):
        raise SourceFetchError("Configured JSON mapping did not resolve to a list")
    fields = mapping.get("fields")
    if not isinstance(fields, dict):
        raise SourceFetchError("Configured JSON mapping is missing field names")

    jobs: list[NormalizedJob] = []
    for item in items[:MAX_JOBS_PER_SOURCE]:
        if not isinstance(item, dict):
            continue
        raw_url = _read_path(item, fields.get("apply_url"))
        if not raw_url:
            continue
        apply_url = urljoin(base_url, str(raw_url or ""))
        raw_id = _read_path(item, fields.get("id"))
        external_id = str(raw_id or apply_url)
        title = _to_text(_read_path(item, fields.get("title")))
        if not title or not apply_url:
            continue
        try:
            jobs.append(
                NormalizedJob(
                    provider=adapter_type,
                    board=source_key,
                    external_id=external_id,
                    title=title,
                    company_name=company_name,
                    description=_to_text(_read_path(item, fields.get("description"))),
                    location=_to_text(_read_path(item, fields.get("location")))
                    or "Not specified",
                    apply_url=apply_url,
                )
            )
        except ValueError as exc:
            logger.debug("Skipping invalid job record from %s: %s", adapter_type, exc)
    return jobs


def _fetch_response(
    client: httpx.Client, url: str, *, api: bool = False
) -> httpx.Response:
    _validated_public_host(url)
    if api:
        _host(url)
    if not _robots_allowed(client, url):
        raise RobotsDisallowed(f"robots.txt disallows access to {url}")
    return _request_with_retry(client, url)


def _fetch_html(client: httpx.Client, url: str) -> str:
    response = _fetch_response(client, url)
    return response.text


def _walk_jsonld(value: Any) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    if isinstance(value, list):
        for item in value:
            results.extend(_walk_jsonld(item))
    elif isinstance(value, dict):
        item_type = value.get("@type")
        types = item_type if isinstance(item_type, list) else [item_type]
        if "JobPosting" in types:
            results.append(value)
        graph = value.get("@graph")
        if graph is not None:
            results.extend(_walk_jsonld(graph))
    return results


def _jsonld_jobs(
    html: str,
    *,
    base_url: str,
    source_key: str,
    company_name: str,
    adapter_type: str,
) -> list[NormalizedJob]:
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[NormalizedJob] = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            payload = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        for item in _walk_jsonld(payload):
            organization = item.get("hiringOrganization")
            job_company = (
                organization.get("name")
                if isinstance(organization, dict)
                else company_name
            )
            location_data = item.get("jobLocation") or item.get("jobLocationType")
            if isinstance(location_data, list):
                location_data = location_data[0] if location_data else None
            address = (
                location_data.get("address")
                if isinstance(location_data, dict)
                else None
            )
            location = _to_text(address or location_data) or "Not specified"
            identifier = item.get("identifier")
            if isinstance(identifier, dict):
                identifier = identifier.get("value")
            raw_url = item.get("url")
            if not raw_url:
                continue
            apply_url = urljoin(base_url, str(raw_url))
            try:
                jobs.append(
                    NormalizedJob(
                        provider=adapter_type,
                        board=source_key,
                        external_id=str(identifier or apply_url),
                        title=_to_text(item.get("title")),
                        company_name=_to_text(job_company) or company_name,
                        description=_to_text(item.get("description")),
                        location=location,
                        apply_url=apply_url,
                    )
                )
            except ValueError as exc:
                logger.debug("Skipping invalid JSON-LD JobPosting: %s", exc)
            if len(jobs) >= MAX_JOBS_PER_SOURCE:
                return jobs
    return jobs


def _matching_links(
    html: str,
    *,
    base_url: str,
    selector: str | None,
    url_pattern: str | None,
) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    try:
        elements = soup.select(selector) if selector else soup.select("a[href]")
        pattern = re.compile(url_pattern) if url_pattern else None
    except (SelectorSyntaxError, ValueError, re.error) as exc:
        raise SourceFetchError(f"Invalid source selector or URL pattern: {exc}") from exc

    results: list[tuple[str, str]] = []
    seen: set[str] = set()
    for element in elements:
        href = element.get("href")
        if not isinstance(href, str) or not href.strip():
            continue
        absolute_url = urljoin(base_url, href.strip())
        path = urlparse(absolute_url).path
        if pattern and not pattern.search(path):
            continue
        if absolute_url in seen:
            continue
        seen.add(absolute_url)
        results.append((absolute_url, element.get_text(" ", strip=True)))
        if len(results) >= MAX_JOBS_PER_SOURCE:
            break
    return results


def _sitemap_urls(
    client: httpx.Client, sitemap_url: str, url_pattern: str | None
) -> list[tuple[str, str]]:
    xml = _fetch_html(client, sitemap_url)
    try:
        pattern = re.compile(url_pattern) if url_pattern else None
    except re.error as exc:
        raise SourceFetchError(f"Invalid sitemap URL pattern: {exc}") from exc
    soup = BeautifulSoup(xml, "html.parser")
    urls: list[tuple[str, str]] = []
    for location in soup.find_all("loc"):
        url = location.get_text(strip=True)
        if not url:
            continue
        if pattern and not pattern.search(urlparse(url).path):
            continue
        urls.append((url, ""))
        if len(urls) >= MAX_JOBS_PER_SOURCE:
            break
    return urls


def _detail_job(
    client: httpx.Client,
    url: str,
    link_title: str,
    *,
    source_key: str,
    company_name: str,
    adapter_type: str,
    config: dict[str, Any],
) -> NormalizedJob | None:
    html = _fetch_html(client, url)
    jsonld = _jsonld_jobs(
        html,
        base_url=url,
        source_key=source_key,
        company_name=company_name,
        adapter_type=adapter_type,
    )
    if jsonld:
        return jsonld[0]

    soup = BeautifulSoup(html, "html.parser")
    title_element = soup.select_one(config.get("title_selector") or "h1")
    title = title_element.get_text(" ", strip=True) if title_element else link_title
    description_element = soup.select_one(config.get("description_selector") or "main")
    description = (
        description_element.get_text(" ", strip=True) if description_element else ""
    )
    location_selector = config.get("location_selector")
    location_element = (
        soup.select_one(location_selector)
        if isinstance(location_selector, str) and location_selector
        else None
    )
    location = location_element.get_text(" ", strip=True) if location_element else ""
    country = ""
    if config.get("country_from_page"):
        country_element = soup.select_one(
            config.get("country_selector") or 'select[name*="country" i] option[selected]'
        )
        country = country_element.get_text(" ", strip=True) if country_element else ""
    if country and country.casefold() not in location.casefold():
        location = ", ".join(part for part in (location, country) if part)

    try:
        return NormalizedJob(
            provider=adapter_type,
            board=source_key,
            external_id=urlparse(url).path.rstrip("/").rsplit("/", 1)[-1],
            title=title.strip(),
            company_name=company_name,
            description=description,
            location=location or "Not specified",
            apply_url=url,
        )
    except ValueError as exc:
        logger.debug("Skipping invalid detail page %s: %s", url, exc)
        return None


def _fetch_html_list(
    client: httpx.Client,
    source: dict[str, Any],
    source_key: str,
    config: dict[str, Any],
    *,
    jazzhr: bool = False,
) -> SourceFetchResult:
    listing_url = config.get("listing_url")
    if not isinstance(listing_url, str) or not listing_url:
        raise SourceFetchError("Listing URL is not configured")
    listing_html = _fetch_html(client, listing_url)
    if jazzhr:
        links = _matching_links(
            listing_html,
            base_url=listing_url,
            selector="a[href]",
            url_pattern=r"/apply/[^/?#]+/[^/?#]+/?$",
        )
    else:
        links = _matching_links(
            listing_html,
            base_url=listing_url,
            selector=config.get("selector"),
            url_pattern=config.get("url_pattern"),
        )
    if not links and config.get("sitemap_url"):
        links = _sitemap_urls(
            client,
            str(config["sitemap_url"]),
            config.get("sitemap_pattern") or config.get("url_pattern"),
        )

    jobs: list[NormalizedJob] = []
    warnings: list[str] = []
    for detail_url, link_title in links[:MAX_JOBS_PER_SOURCE]:
        try:
            job = _detail_job(
                client,
                detail_url,
                link_title,
                source_key=source_key,
                company_name=str(source["name"]),
                adapter_type="jazzhr" if jazzhr else "html_list",
                config=config,
            )
            if job:
                jobs.append(job)
        except SourceFetchError as exc:
            warnings.append(f"{detail_url}: {exc}")
    if not jobs:
        raise SourceFetchError(
            "Listing page produced no valid job details"
            + (f" ({warnings[0]})" if warnings else "")
        )
    return SourceFetchResult(
        jobs=jobs,
        complete_snapshot=len(links) < MAX_JOBS_PER_SOURCE,
        warnings=warnings,
    )


def _fetch_jsonld(
    client: httpx.Client, source: dict[str, Any], source_key: str, config: dict[str, Any]
) -> SourceFetchResult:
    urls = config.get("listing_urls") or [config.get("listing_url")]
    urls = [url for url in urls if isinstance(url, str) and url]
    if not urls:
        raise SourceFetchError("JSON-LD listing URL is not configured")
    jobs: list[NormalizedJob] = []
    for url in urls:
        page_html = _fetch_html(client, url)
        jobs.extend(
            _jsonld_jobs(
                page_html,
                base_url=url,
                source_key=source_key,
                company_name=str(source["name"]),
                adapter_type="jsonld",
            )
        )
    if not jobs:
        raise SourceFetchError("No JobPosting JSON-LD records were found")
    return SourceFetchResult(jobs=jobs[:MAX_JOBS_PER_SOURCE], complete_snapshot=True)


def _fetch_xhr_json(
    client: httpx.Client, source: dict[str, Any], source_key: str, config: dict[str, Any]
) -> SourceFetchResult:
    endpoint = config.get("endpoint")
    mapping = config.get("mapping")
    if not isinstance(endpoint, str) or not isinstance(mapping, dict):
        raise SourceFetchError("XHR endpoint or field mapping needs configuration")
    response = _fetch_response(client, endpoint)
    payload = response.json()
    jobs = _normalize_mapped(
        payload,
        mapping,
        adapter_type="xhr_json",
        source_key=source_key,
        company_name=str(source["name"]),
        base_url=endpoint,
    )
    if not jobs:
        raise SourceFetchError("Configured JSON endpoint returned zero valid jobs")
    return SourceFetchResult(
        jobs=jobs,
        complete_snapshot=len(_read_path(payload, mapping.get("items_path")))
        < MAX_JOBS_PER_SOURCE,
    )


def _fetch_playwright(
    client: httpx.Client,
    source: dict[str, Any],
    source_key: str,
    config: dict[str, Any],
) -> SourceFetchResult:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SourceFetchError(
            "Playwright is not installed in the backend environment"
        ) from exc

    urls = config.get("listing_urls") or [config.get("listing_url")]
    urls = [url for url in urls if isinstance(url, str) and url]
    if not urls:
        raise SourceFetchError("Playwright listing URL is not configured")
    jobs: list[NormalizedJob] = []
    discovered: dict[str, Any] | None = None
    blocked_requests: list[str] = []
    warnings: list[str] = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()
            context.route(
                "**/*",
                lambda route: _route_playwright_request(
                    route, client, blocked_requests
                ),
            )
            page = context.new_page()
            captured: list[tuple[str, Any, dict[str, Any]]] = []

            def capture_response(response: Any) -> None:
                if "json" not in response.headers.get("content-type", "").casefold():
                    return
                try:
                    payload = response.json()
                    found = _find_job_list(payload)
                    if found:
                        mapping = _infer_mapping(found[0], found[1])
                        captured.append((response.url, payload, mapping))
                except (ValueError, PlaywrightError, SourceFetchError):
                    return

            page.on("response", capture_response)
            selectors = config.get("selectors")
            for url in urls:
                if not _robots_allowed(client, url):
                    raise RobotsDisallowed(f"robots.txt disallows access to {url}")
                page.goto(url, wait_until="networkidle", timeout=30_000)
                if isinstance(selectors, dict) and selectors.get("job"):
                    for card in page.locator(str(selectors["job"])).all()[
                        :MAX_JOBS_PER_SOURCE
                    ]:
                        title = card.locator(str(selectors["title"])).inner_text()
                        href = card.locator(str(selectors["link"])).get_attribute(
                            "href"
                        )
                        if not href:
                            continue
                        location = (
                            card.locator(str(selectors["location"])).inner_text()
                            if selectors.get("location")
                            else "Not specified"
                        )
                        description = (
                            card.locator(str(selectors["description"])).inner_text()
                            if selectors.get("description")
                            else ""
                        )
                        try:
                            jobs.append(
                                NormalizedJob(
                                    provider="playwright",
                                    board=source_key,
                                    external_id=urljoin(url, href),
                                    title=title.strip(),
                                    company_name=str(source["name"]),
                                    description=description,
                                    location=location.strip() or "Not specified",
                                    apply_url=urljoin(url, href),
                                )
                            )
                        except ValueError as exc:
                            logger.debug("Skipping invalid Playwright job: %s", exc)
                if jobs:
                    break

            for endpoint, payload, mapping in captured:
                try:
                    if not _robots_allowed(client, endpoint):
                        warning = (
                            "blocked_by_robots: robots.txt disallows captured JSON "
                            f"endpoint {endpoint}"
                        )
                        warnings.append(warning)
                        blocked_requests.append(endpoint)
                        continue
                    json_jobs = _normalize_mapped(
                        payload,
                        mapping,
                        adapter_type="xhr_json",
                        source_key=source_key,
                        company_name=str(source["name"]),
                        base_url=endpoint,
                    )
                except SourceFetchError as exc:
                    warnings.append(f"{endpoint}: {exc}")
                    continue
                if json_jobs:
                    if not jobs:
                        jobs = json_jobs
                    discovered = {
                        "type": "xhr_json",
                        "endpoint": endpoint,
                        "mapping": mapping,
                        "needs_config": False,
                    }
                    break
            context.close()
            browser.close()
    except RobotsDisallowed:
        raise
    except (PlaywrightError, OSError, RuntimeError) as exc:
        raise SourceFetchError(f"Playwright failed: {exc}") from exc
    for blocked_url in blocked_requests:
        warning = f"blocked_by_robots: robots.txt disallows {blocked_url}"
        if warning not in warnings:
            warnings.append(warning)
    if not jobs and blocked_requests:
        raise RobotsDisallowed(
            f"robots.txt disallows Playwright request {blocked_requests[0]}"
        )
    if not jobs:
        reason = "no jobs matched the configured selectors or captured JSON"
        raise SourceFetchError(reason)
    return SourceFetchResult(
        jobs=jobs[:MAX_JOBS_PER_SOURCE],
        complete_snapshot=len(jobs) < MAX_JOBS_PER_SOURCE,
        warnings=warnings,
        discovered_config=discovered,
    )


def _route_playwright_request(
    route: Any, client: httpx.Client, blocked_requests: list[str]
) -> None:
    url = route.request.url
    if not url.startswith(("http://", "https://")):
        route.continue_()
        return
    try:
        if _robots_allowed(client, url):
            route.continue_()
            return
    except SourceFetchError:
        pass
    blocked_requests.append(url)
    route.abort()


def fetch_configured_adapter(
    client: httpx.Client,
    source: dict[str, Any],
    source_key: str,
    adapter_config: dict[str, Any],
) -> SourceFetchResult:
    adapter_type = str(adapter_config.get("type") or "")
    if adapter_config.get("needs_config") and not (
        adapter_type == "playwright"
        and (adapter_config.get("listing_url") or adapter_config.get("listing_urls"))
    ):
        raise SourceFetchError(f"{adapter_type} adapter needs configuration")

    if adapter_type in {
        "greenhouse",
        "lever",
        "ashby",
        "smartrecruiters",
        "workable",
        "recruitee",
    }:
        board = (
            adapter_config.get("board")
            or adapter_config.get("account")
            or adapter_config.get("company")
        )
        if not isinstance(board, str) or not board:
            raise SourceFetchError(f"{adapter_type} board or account is not configured")
        selection = SourceSelection(
            provider=adapter_type,
            board=board,
            company_name=str(source["name"]),
        )
        fetched = adapter_for(adapter_type).fetch(client, selection)
        jobs = [
            job.model_copy(
                update={
                    "provider": adapter_type,
                    "board": source_key,
                    "external_id": f"{adapter_type}:{job.external_id}",
                }
            )
            for job in fetched.jobs
        ]
        return SourceFetchResult(
            jobs=jobs,
            complete_snapshot=fetched.complete_snapshot,
            warnings=fetched.warnings,
        )
    if adapter_type == "jazzhr":
        subdomain = adapter_config.get("subdomain")
        if not isinstance(subdomain, str) or not subdomain:
            raise SourceFetchError("JazzHR subdomain needs configuration")
        return _fetch_html_list(
            client,
            source,
            source_key,
            {
                **adapter_config,
                "listing_url": adapter_config.get("listing_url")
                or f"https://{subdomain}.applytojob.com/apply",
            },
            jazzhr=True,
        )
    if adapter_type in {
        "jsonld",
        "html_list",
        "xhr_json",
        "paged_json_post",
        "playwright",
    }:
        fetchers = {
            "jsonld": _fetch_jsonld,
            "html_list": lambda http, src, key, cfg: _fetch_html_list(
                http, src, key, cfg
            ),
            "xhr_json": _fetch_xhr_json,
            "paged_json_post": fetch_paged_json_post,
            "playwright": _fetch_playwright,
        }
        return fetchers[adapter_type](client, source, source_key, adapter_config)
    raise SourceFetchError(f"Unsupported adapter type: {adapter_type}")
