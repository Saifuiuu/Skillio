from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.services.matching import normalize_skill

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#]*(?:\.[a-z0-9+#]+)*", re.IGNORECASE)
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "in", "is", "it", "of", "on", "or", "our", "the", "their", "to",
    "we", "with", "you", "your",
}


@dataclass(frozen=True)
class ATSResult:
    score: int
    skill_coverage: float
    keyword_coverage: float
    structure_score: float
    matched_keywords: list[str]
    missing_keywords: list[str]
    recommendations: list[str]


def _value(source: Any, key: str, default: Any = None) -> Any:
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


def _normalized_text(value: str) -> str:
    return " ".join(_TOKEN_RE.findall(value.casefold()))


def _contains_term(text: str, term: str) -> bool:
    return re.search(
        rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])",
        text,
    ) is not None


def _job_keywords(job: Any, limit: int = 20) -> list[str]:
    title = str(_value(job, "title", "") or "")
    description = str(_value(job, "description", "") or "")
    tokens = [
        token
        for token in _TOKEN_RE.findall(f"{title} {description}".casefold())
        if token not in _STOP_WORDS and len(token) > 1
    ]
    ordered: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        normalized = normalize_skill(token)
        if normalized and normalized not in seen:
            ordered.append(normalized)
            seen.add(normalized)
        if len(ordered) == limit:
            break
    return ordered


def score_ats_compatibility(
    extracted_text: str | None,
    parsed_data: dict | None,
    job: Any,
) -> ATSResult:
    resume_text = _normalized_text(extracted_text or "")
    parsed = parsed_data if isinstance(parsed_data, dict) else {}
    raw_skills = parsed.get("skills")
    candidate_skills = {
        normalize_skill(skill)
        for skill in raw_skills
        if isinstance(skill, str) and normalize_skill(skill)
    } if isinstance(raw_skills, list) else set()
    job_skills = _value(job, "skills", []) or []
    required_skills = list(
        dict.fromkeys(
            normalize_skill(skill)
            for skill in job_skills
            if isinstance(skill, str) and normalize_skill(skill)
        )
    )
    skill_display_names: dict[str, str] = {}
    for skill in job_skills:
        if isinstance(skill, str):
            normalized = normalize_skill(skill)
            if normalized and normalized not in skill_display_names:
                skill_display_names[normalized] = skill.strip()
    matched_skills = [
        skill
        for skill in required_skills
        if skill in candidate_skills or _contains_term(resume_text, skill)
    ]
    missing_skills = [skill for skill in required_skills if skill not in matched_skills]
    skill_coverage = (
        len(matched_skills) / len(required_skills) if required_skills else 1.0
    )

    keywords = _job_keywords(job)
    matched_keywords = [
        keyword for keyword in keywords if _contains_term(resume_text, keyword)
    ]
    missing_keywords = [keyword for keyword in keywords if keyword not in matched_keywords]
    keyword_coverage = len(matched_keywords) / len(keywords) if keywords else 1.0

    experience = parsed.get("experience")
    education = parsed.get("education")
    structure_score = sum(
        (
            bool(candidate_skills),
            isinstance(experience, list) and bool(experience),
            isinstance(education, list) and bool(education),
        )
    ) / 3.0

    score_components = [(structure_score, 0.15)]
    if required_skills:
        score_components.append((skill_coverage, 0.60))
    if keywords:
        score_components.append((keyword_coverage, 0.25))
    component_weight = sum(weight for _, weight in score_components)
    score = round(
        100
        * sum(value * weight for value, weight in score_components)
        / component_weight
    )
    recommendations: list[str] = []
    if missing_skills:
        recommendations.append(
            "Consider clearly describing relevant experience with: "
            + ", ".join(
                skill_display_names.get(skill, skill) for skill in missing_skills[:8]
            )
        )
    if not isinstance(experience, list) or not experience:
        recommendations.append("Add a clearly labeled work experience section.")
    if not isinstance(education, list) or not education:
        recommendations.append("Add an education section if relevant to this role.")
    if not candidate_skills:
        recommendations.append("Add a dedicated skills section to your resume.")

    return ATSResult(
        score=max(0, min(100, score)),
        skill_coverage=round(skill_coverage, 4),
        keyword_coverage=round(keyword_coverage, 4),
        structure_score=round(structure_score, 4),
        matched_keywords=matched_keywords,
        missing_keywords=missing_keywords,
        recommendations=recommendations,
    )
