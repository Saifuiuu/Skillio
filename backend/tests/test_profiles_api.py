from app.core.security import hash_password
from app.models.user import Role, User, UserStatus


def _create_user(db_session, email: str, role: Role) -> User:
    user = User(
        email=email,
        full_name="Profile Tester",
        password_hash=hash_password("password1"),
        role=role,
        status=UserStatus.active,
        auth_provider="local",
        email_verified=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _login(client, email: str):
    return client.post("/auth/login", json={"email": email, "password": "password1"})


def test_candidate_profile_is_saved_and_role_restricted(client, db_session):
    candidate = _create_user(db_session, "profile-candidate@test.com", Role.candidate)
    employer = _create_user(db_session, "profile-employer@test.com", Role.employer)

    _login(client, candidate.email)
    response = client.patch(
        "/profiles/candidate",
        json={
            "headline": "Backend engineer",
            "skills": ["Python", "Python", "FastAPI"],
            "location": "Karachi",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["skills"] == ["Python", "FastAPI"]
    assert response.json()["user_id"] == str(candidate.id)

    response = client.get("/profiles/candidate")
    assert response.status_code == 200
    assert response.json()["headline"] == "Backend engineer"

    client.cookies.clear()
    _login(client, employer.email)
    response = client.get("/profiles/candidate")
    assert response.status_code == 403


def test_employer_company_profile_is_persisted(client, db_session):
    employer = _create_user(db_session, "company-profile@test.com", Role.employer)

    _login(client, employer.email)
    response = client.patch(
        "/profiles/employer",
        json={
            "company_name": "Acme",
            "industry": "Software",
            "website": "https://acme.example",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["company_name"] == "Acme"
    assert response.json()["website"] == "https://acme.example"

    response = client.get("/profiles/employer")
    assert response.status_code == 200
    assert response.json()["industry"] == "Software"
