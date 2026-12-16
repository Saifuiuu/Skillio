from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.services.job_aggregation.adapters import (
    RobotsDisallowed,
    _request_with_retry,
    _robots_allowed,
)

_ATS_HOSTS = {
    "greenhouse": ("boards.greenhouse.io", "job-boards.greenhouse.io"),
    "lever": ("jobs.lever.co", "jobs.eu.lever.co"),
    "ashby": ("jobs.ashbyhq.com",),
    "smartrecruiters": ("jobs.smartrecruiters.com",),
    "workable": ("apply.workable.com",),
}


def detect_ats_from_html(html: str, base_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    candidates: list[str] = []
    for element in soup.select("a[href], iframe[src], script[src]"):
        attribute = "href" if element.name == "a" else "src"
        value = element.get(attribute)
        if isinstance(value, str) and value:
            candidates.append(urljoin(base_url, value))
    candidates.extend(script.get_text(" ", strip=True) for script in soup.select("script"))
    candidates.append(html)

    detections: dict[tuple[str, str], dict[str, Any]] = {}
    for candidate in candidates:
        for raw_url in re.findall(r"https?://[^\s\"'<>`]+", candidate):
            clean_url = raw_url.rstrip("),;]")
            parsed = urlparse(clean_url)
            host = (parsed.hostname or "").casefold()
            path_parts = [part for part in parsed.path.split("/") if part]
            detection: dict[str, Any] | None = None

            for provider, hosts in _ATS_HOSTS.items():
                if host in hosts and path_parts:
                    id_part = path_parts[0]
                    if provider == "greenhouse" and path_parts[0] == "embed":
                        id_part = parse_qs(parsed.query).get("for", [""])[0]
                    if not id_part:
                        continue
                    if (
                         provider == "workable"
                        and len(path_parts) >= 5
                        and path_parts[:4] == ["api", "v1", "widget", "accounts"]
                    ):
                        id_part = path_parts[4]
                        detection = {"type": provider, "board": id_part}
                    if provider == "workable":
                        detection = {"type": provider, "account": id_part}
                    break

            if detection is None and host.endswith(".recruitee.com"):
                detection = {
                    "type": "recruitee",
                    "company": host.removesuffix(".recruitee.com"),
                }
            if detection is None and host.endswith(".applytojob.com"):
                detection = {
                    "type": "jazzhr",
                    "subdomain": host.removesuffix(".applytojob.com"),
                    "listing_url": f"https://{host}/apply",
                }
            if detection:
                identity = (
                    str(detection["type"]),
                    str(
                        detection.get("board")
                        or detection.get("account")
                        or detection.get("company")
                        or detection.get("subdomain")
                    ),
                )
                detections[identity] = detection

    return list(detections.values())


def detect_ats_at_url(client: httpx.Client, careers_url: str) -> list[dict[str, Any]]:
    if not _robots_allowed(client, careers_url):
        raise RobotsDisallowed(f"robots.txt disallows access to {careers_url}")
    response = _request_with_retry(client, careers_url)
    return detect_ats_from_html(response.text, careers_url)
