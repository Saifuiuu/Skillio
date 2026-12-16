from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.services.embeddings import semantic_similarity_scores
from app.services.matching import MatchResult, compute_match
from app.services.matching_model import build_features, load_model

logger = logging.getLogger(__name__)
_backend_root = Path(__file__).resolve().parents[2]
_model_path = Path(settings.MATCH_CLASSIFIER_MODEL_PATH)
if not _model_path.is_absolute():
    _model_path = _backend_root / _model_path
_classifier_model = load_model(_model_path)
_classifier_notice_logged = False


def _job_text(job: Any) -> str:
    if isinstance(job, dict):
        title = job.get("title", "")
        description = job.get("description", "")
        skills = job.get("skills", [])
    else:
        title = getattr(job, "title", "")
        description = getattr(job, "description", "")
        skills = getattr(job, "skills", [])
    skills_text = (
        " ".join(skill for skill in skills if isinstance(skill, str))
        if isinstance(skills, list)
        else ""
    )
    return f"{title}\n{description}\nRequired skills: {skills_text}"


def score_matches(
    parsed_data: dict | None, resume_text: str | None, jobs: list[Any]
) -> list[MatchResult]:
    global _classifier_notice_logged

    if not jobs:
        return []
    semantic_scores = semantic_similarity_scores(
        resume_text or "", [_job_text(job) for job in jobs]
    )
    results: list[MatchResult] = []
    for job, semantic_score in zip(jobs, semantic_scores, strict=True):
        preliminary = compute_match(
            parsed_data,
            job,
            semantic_similarity=semantic_score,
        )
        probability = None
        if _classifier_model is not None:
            features = build_features(
                preliminary.skill_overlap,
                preliminary.experience_fit,
                semantic_score,
            )
            probability = _classifier_model.probability(features)
        elif not _classifier_notice_logged:
            logger.info(
                "No trained match classifier loaded; using skill, experience, "
                "and available semantic scores until a labeled model is trained."
            )
            _classifier_notice_logged = True
        results.append(
            compute_match(
                parsed_data,
                job,
                semantic_similarity=semantic_score,
                classifier_probability=probability,
            )
        )
    return results
