from app.services import match_pipeline
from app.services.matching_model import LogisticModel


def test_match_pipeline_returns_baseline_when_semantics_and_model_are_unavailable(
    monkeypatch,
):
    monkeypatch.setattr(match_pipeline, "semantic_similarity_scores", lambda *_: [None])
    monkeypatch.setattr(match_pipeline, "_classifier_model", None)
    monkeypatch.setattr(match_pipeline, "_classifier_notice_logged", True)

    result = match_pipeline.score_matches(
        {"skills": [], "total_experience_years": 0},
        "resume text",
        [
            {
                "title": "Engineer",
                "skills": ["Python"],
                "experience_min_years": 3,
                "experience_max_years": 5,
            }
        ],
    )[0]

    assert result.semantic_similarity is None
    assert result.classifier_probability is None
    assert result.score == 0


def test_match_pipeline_uses_loaded_classifier_probability(monkeypatch):
    monkeypatch.setattr(match_pipeline, "semantic_similarity_scores", lambda *_: [None])
    monkeypatch.setattr(
        match_pipeline,
        "_classifier_model",
        LogisticModel((0.0, 0.0, 0.0, 0.0), 2.0),
    )

    result = match_pipeline.score_matches(
        {"skills": [], "total_experience_years": 0},
        "resume text",
        [
            {
                "title": "Engineer",
                "skills": ["Python"],
                "experience_min_years": 3,
                "experience_max_years": 5,
            }
        ],
    )[0]

    assert result.classifier_probability is not None
    assert result.score > 0
