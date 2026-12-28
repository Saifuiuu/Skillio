from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.Dtos.aggregation import CompanySourceConfig, SourceCatalog
from app.models.aggregation import AggregationSourceRecord

_CATALOG_PATH = Path(__file__).resolve().parents[3] / "config" / "job_sources.json"


def source_key_for(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = "".join(char for char in normalized if char.isascii())
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.casefold()).strip("-")[:100]


def load_source_catalog(path: Path | None = None) -> list[CompanySourceConfig]:
    catalog_path = path or _CATALOG_PATH
    try:
        payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not load job source catalog at {catalog_path}") from exc
    try:
        catalog = TypeAdapter(SourceCatalog).validate_python(payload)
    except ValidationError as exc:
        raise ValueError("job_sources.json contains invalid source configuration") from exc

    keys = [source_key_for(source.name) for source in catalog.sources]
    if any(not key for key in keys) or len(keys) != len(set(keys)):
        raise ValueError("Source names must produce unique non-empty source keys")
    return catalog.sources


def _merge_adapter_config(
    configured: list[dict[str, Any]], persisted: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    used_persisted: set[int] = set()
    for adapter in configured:
        match_index = next(
            (
                index
                for index, old in enumerate(persisted)
                if index not in used_persisted
                and old.get("type") == adapter.get("type")
            ),
            None,
        )
        merged = dict(adapter)
        if match_index is not None:
            used_persisted.add(match_index)
            old = persisted[match_index]
            for key, value in old.items():
                if merged.get(key) is None and value is not None:
                    merged[key] = value
            if old.get("needs_config") is False:
                merged["needs_config"] = False
        result.append(merged)

    for index, adapter in enumerate(persisted):
        if index not in used_persisted and adapter.get("auto_discovered"):
            result.insert(0, dict(adapter))
    return result


def _adapter_is_resolved(adapter: dict[str, Any]) -> bool:
    adapter_type = adapter.get("type")
    if adapter_type in {"greenhouse", "lever", "ashby"}:
        return bool(adapter.get("board"))
    if adapter_type in {"workable", "smartrecruiters", "recruitee"}:
        return bool(
            adapter.get("account")
            or adapter.get("company")
            or adapter.get("board")
        )
    if adapter_type == "jazzhr":
        return bool(adapter.get("subdomain"))
    if adapter_type == "xhr_json":
        return bool(adapter.get("endpoint") and adapter.get("mapping"))
    if adapter_type == "paged_json_post":
        return bool(adapter.get("endpoint") and adapter.get("mapping"))
    if adapter_type == "html_list":
        return bool(adapter.get("listing_url"))
    if adapter_type == "jsonld":
        return bool(adapter.get("listing_url") or adapter.get("listing_urls"))
    if adapter_type == "playwright":
        return bool(adapter.get("listing_url") or adapter.get("listing_urls"))
    return False


def sync_source_catalog(
    db: Session, configured_sources: list[CompanySourceConfig]
) -> list[AggregationSourceRecord]:
    records: list[AggregationSourceRecord] = []
    for source in configured_sources:
        source_key = source_key_for(source.name)
        configured_adapters = [
            adapter.model_dump(mode="json") for adapter in source.adapters
        ]
        record = db.scalar(
            select(AggregationSourceRecord).where(
                AggregationSourceRecord.source_key == source_key
            )
        )
        config = source.model_dump(mode="json", exclude={"adapters"})
        if record is None:
            record = AggregationSourceRecord(
                source_key=source_key,
                name=source.name,
                enabled=source.enabled,
                needs_config=source.needs_config,
                auto_enable_on_resolve=source.auto_enable_on_resolve,
                adapters=configured_adapters,
                config=config,
            )
            db.add(record)
            db.flush()
        else:
            record.name = source.name
            record.adapters = _merge_adapter_config(
                configured_adapters, record.adapters
            )
            record.config = config
            resolved = any(_adapter_is_resolved(adapter) for adapter in record.adapters)
            record.needs_config = source.needs_config and not resolved
            record.auto_enable_on_resolve = source.auto_enable_on_resolve
            record.enabled = source.enabled or (
                source.auto_enable_on_resolve and resolved
            )
            if resolved:
                record.needs_attention = False
                record.attention_reason = None
        records.append(record)
    db.flush()
    return records
