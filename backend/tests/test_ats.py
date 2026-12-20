from app.services.ats import score_ats_compatibility


def test_ats_score_reports_skill_keyword_and_structure_components():
    job = {
        "title": "Python Backend Engineer",
        "description": (
            "Develop Python services. Collaborate with engineering teams."
        ),
        "skills": ["Python", "FastAPI"],
    }
    parsed_resume = {
        "skills": ["python"],
        "experience": [{"title": "Developer"}],
        "education": [{"degree": "BS"}],
    }

    result = score_ats_compatibility(
        "Python developer builds backend services",
        parsed_resume,
        job,
    )

    assert result.skill_coverage == 0.5
    assert result.structure_score == 1.0
    assert result.score == 54
    assert "FastAPI" in result.recommendations[0]
    assert "python" in result.matched_keywords


def test_ats_does_not_match_skill_inside_an_unrelated_word():
    result = score_ats_compatibility(
        "Good developer",
        {},
        {"title": "Go developer", "description": "", "skills": ["Go"]},
    )

    assert result.skill_coverage == 0.0
    assert "go" in result.missing_keywords
    assert result.score < 100


def test_ats_does_not_award_full_score_when_resume_and_job_have_no_criteria():
    result = score_ats_compatibility(
        "",
        {},
        {"title": "", "description": "", "skills": []},
    )

    assert result.skill_coverage == 1.0
    assert result.keyword_coverage == 1.0
    assert result.structure_score == 0.0
    assert result.score == 0


def test_ats_recommendation_preserves_original_job_skill_casing():
    result = score_ats_compatibility(
        "",
        {"skills": ["python"]},
        {"title": "", "description": "", "skills": ["Python", "FastAPI", "FastAPI"]},
    )

    assert "FastAPI" in result.recommendations[0]
    assert "fastapi" not in result.recommendations[0]
