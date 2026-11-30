from pydantic import BaseModel, ConfigDict


class ATSCompatibilityOut(BaseModel):
    score: int
    skill_coverage: float
    keyword_coverage: float
    structure_score: float
    matched_keywords: list[str]
    missing_keywords: list[str]
    recommendations: list[str]
    is_heuristic_estimate: bool = True

    model_config = ConfigDict(from_attributes=True)
