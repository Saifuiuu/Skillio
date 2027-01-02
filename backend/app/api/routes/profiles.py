from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.database import get_db
from app.Dtos.profiles import (
    CandidateProfileOut,
    CandidateProfileUpdate,
    EmployerProfileOut,
    EmployerProfileUpdate,
)
from app.models.job import Job
from app.models.profiles import CandidateProfile, EmployerProfile
from app.models.user import User
from app.utils.name_validator import validate_full_name

require_candidate = require_role("candidate")
require_employer = require_role("employer")
router = APIRouter(prefix="/profiles", tags=["profiles"])


def _candidate_output(user: User, profile: CandidateProfile | None) -> dict:
    return {
        "user_id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "headline": profile.headline if profile else None,
        "phone": profile.phone if profile else None,
        "location": profile.location if profile else None,
        "summary": profile.summary if profile else None,
        "skills": profile.skills if profile else [],
        "linkedin_url": profile.linkedin_url if profile else None,
        "github_url": profile.github_url if profile else None,
        "portfolio_url": profile.portfolio_url if profile else None,
    }


@router.get("/candidate", response_model=CandidateProfileOut)
def get_candidate_profile(
    candidate: User = Depends(require_candidate),
    db: Session = Depends(get_db),
):
    profile = db.get(CandidateProfile, candidate.id)
    return _candidate_output(candidate, profile)


@router.patch("/candidate", response_model=CandidateProfileOut)
def update_candidate_profile(
    data: CandidateProfileUpdate,
    candidate: User = Depends(require_candidate),
    db: Session = Depends(get_db),
):
    changes = data.model_dump(exclude_unset=True)
    new_name = changes.pop("full_name", None)
    if "full_name" in data.model_fields_set and new_name is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "full_name cannot be empty"
        )
    if new_name is not None:
        try:
            candidate.full_name = validate_full_name(new_name)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    profile = db.get(CandidateProfile, candidate.id)
    if profile is None:
        profile = CandidateProfile(user_id=candidate.id)
        db.add(profile)
    for field, value in changes.items():
        setattr(profile, field, value)

    db.commit()
    db.refresh(profile)
    db.refresh(candidate)
    return _candidate_output(candidate, profile)


@router.get("/employer", response_model=EmployerProfileOut)
def get_employer_profile(
    employer: User = Depends(require_employer),
    db: Session = Depends(get_db),
):
    profile = db.get(EmployerProfile, employer.id)
    if profile is not None:
        return profile
    return {"user_id": employer.id}


@router.patch("/employer", response_model=EmployerProfileOut)
def update_employer_profile(
    data: EmployerProfileUpdate,
    employer: User = Depends(require_employer),
    db: Session = Depends(get_db),
):
    profile = db.get(EmployerProfile, employer.id)
    if profile is None:
        profile = EmployerProfile(user_id=employer.id)
        db.add(profile)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)

    if profile.company_name and profile.company_name.strip():
        clean_company = profile.company_name.strip()
        profile.company_name = clean_company
        db.execute(
            update(Job)
            .where(Job.employer_id == employer.id)
            .values(company_name=clean_company)
        )

    db.commit()
    db.refresh(profile)
    return profile
