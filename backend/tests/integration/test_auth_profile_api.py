from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.session import session_scope
from app.models import BodyMeasurement, OccasionPreference, User
from tests.conftest import register

API = "/api/v1"


def test_register_login_me_logout(client: TestClient) -> None:
    r = client.post(f"{API}/auth/register", json={"email": "Asha@Example.com", "password": "Kurta2024",
                                                   "display_name": "Asha"})
    assert r.status_code == 201
    assert "styleiq_session" in r.cookies and r.json()["user"]["email"] == "asha@example.com"
    with session_scope() as db:
        user = db.scalar(select(User).where(User.email == "asha@example.com"))
        assert user is not None and user.password_hash and user.password_hash.startswith("$argon2id$")
        assert "Kurta2024" not in user.password_hash
    assert client.post(f"{API}/auth/register", json={"email": "asha@example.com", "password": "Kurta2024",
                                                      "display_name": "A"}).status_code == 409
    assert client.post(f"{API}/auth/login", json={"email": "asha@example.com", "password": "wrong-pass1"}
                       ).status_code == 401
    login = client.post(f"{API}/auth/login", json={"email": "ASHA@example.com", "password": "Kurta2024"})
    assert login.status_code == 200
    assert client.get(f"{API}/auth/me").json()["display_name"] == "Asha"  # cookie session
    assert client.post(f"{API}/auth/logout", headers={"X-StyleIQ-Client": "web"}).status_code == 204
    client.cookies.clear()
    assert client.get(f"{API}/auth/me").status_code == 401


def test_password_policy_and_validation_errors(client: TestClient) -> None:
    r = client.post(f"{API}/auth/register", json={"email": "x@example.com", "password": "short", "display_name": "x"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    r = client.post(f"{API}/auth/register", json={"email": "x@example.com", "password": "allletters",
                                                   "display_name": "x"})
    assert r.status_code == 422
    r = client.post(f"{API}/auth/register", json={"email": "not-an-email", "password": "Abcdefg123",
                                                   "display_name": "x"})
    assert r.status_code == 422


def test_cookie_sessions_require_csrf_header_for_writes(client: TestClient) -> None:
    register(client)  # sets the session cookie on the client
    assert client.patch(f"{API}/profile", json={"comfort_priority": 3}).status_code == 403
    assert client.patch(f"{API}/profile", json={"comfort_priority": 3},
                        headers={"X-StyleIQ-Client": "web"}).status_code == 200


def test_invalid_and_tampered_tokens_rejected(client: TestClient) -> None:
    assert client.get(f"{API}/profile", headers={"Authorization": "Bearer garbage"}).status_code == 401
    auth = register(client)
    token = auth["Authorization"][7:]
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    client.cookies.clear()
    assert client.get(f"{API}/profile", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401


def test_profile_progressive_onboarding(client: TestClient, auth: dict[str, str]) -> None:
    profile = client.get(f"{API}/profile", headers=auth).json()
    assert profile["onboarding_completed"] is False and profile["currency"] == "INR"
    r = client.patch(f"{API}/profile", headers=auth, json={"lifestyle": "college_student", "onboarding_step": 1})
    assert r.status_code == 200
    freqs = r.json()["occasion_frequencies"]
    assert freqs["college"] == "most_days"  # lifestyle preset seeds occasion frequencies
    r = client.patch(f"{API}/profile", headers=auth, json={
        "styles": ["minimalist", "smart_casual"], "favorite_colors": ["navy", "olive"], "avoided_colors": ["hot pink"],
        "preferred_fits": {"top": "relaxed"}, "sizes": {"top": "M", "shoe": "UK 9"}, "comfort_priority": 3,
        "monthly_budget": 3000, "wardrobe_preference": "menswear", "occasion_frequencies": {"office": "weekly",
                                                                                            "college": "most_days"},
        "onboarding_completed": True})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["styles"] == ["minimalist", "smart_casual"] and data["sizes"]["shoe"] == "UK 9"
    assert data["occasion_frequencies"] == {"office": "weekly", "college": "most_days"}
    assert client.get(f"{API}/auth/me", headers=auth).json()["onboarding_completed"] is True


def test_profile_validation(client: TestClient, auth: dict[str, str]) -> None:
    for bad in ({"favorite_colors": ["not-a-colour"]}, {"styles": ["goth"]}, {"comfort_priority": 7},
                {"occasion_frequencies": {"moon_landing": "weekly"}}, {"preferred_fits": {"top": "baggy"}},
                {"favorite_colors": ["navy"], "avoided_colors": ["navy"]}):
        assert client.patch(f"{API}/profile", headers=auth, json=bad).status_code == 422, bad


def test_body_measurements_require_consent_and_are_encrypted(client: TestClient, auth: dict[str, str]) -> None:
    assert client.put(f"{API}/profile/body-measurements", headers=auth,
                      json={"height_cm": 172, "consent": False}).status_code == 422
    assert client.put(f"{API}/profile/body-measurements", headers=auth,
                      json={"height_cm": 172.5, "waist_cm": 81, "consent": True}).status_code == 204
    with session_scope() as db:
        row = db.scalars(select(BodyMeasurement)).one()
        assert b"172" not in row.ciphertext and b"waist" not in row.ciphertext  # encrypted at rest
    got = client.get(f"{API}/profile/body-measurements", headers=auth).json()["measurements"]
    assert got == {"height_cm": 172.5, "waist_cm": 81.0}
    assert client.delete(f"{API}/profile/body-measurements", headers=auth).status_code == 204
    assert client.get(f"{API}/profile/body-measurements", headers=auth).json()["measurements"] is None


def test_change_password_and_delete_account(client: TestClient) -> None:
    auth = register(client, email="del@example.com", password="Original123")
    assert client.post(f"{API}/auth/change-password", headers=auth,
                       json={"current_password": "nope", "new_password": "Newpass123"}).status_code == 401
    assert client.post(f"{API}/auth/change-password", headers=auth,
                       json={"current_password": "Original123", "new_password": "Newpass123"}).status_code == 204
    assert client.post(f"{API}/auth/login", json={"email": "del@example.com", "password": "Newpass123"}
                       ).status_code == 200
    client.patch(f"{API}/profile", headers=auth, json={"lifestyle": "hybrid"})
    assert client.request("DELETE", f"{API}/auth/account", headers=auth, json={"confirm": "nope"}).status_code == 422
    assert client.request("DELETE", f"{API}/auth/account", headers=auth, json={"confirm": "DELETE"}).status_code == 204
    with session_scope() as db:
        assert db.scalar(select(User).where(User.email == "del@example.com")) is None
        assert db.scalars(select(OccasionPreference)).all() == []  # cascaded
    client.cookies.clear()
    assert client.get(f"{API}/auth/me", headers=auth).status_code == 401


def test_taxonomy_and_health(client: TestClient) -> None:
    tax = client.get(f"{API}/taxonomy").json()
    codes = {s["code"] for s in tax["subcategories"]}
    assert {"kurta", "saree", "sherwani", "juttis", "jeans", "blazer"} <= codes
    assert any(o["code"] == "wedding" for o in tax["occasions"])
    health = client.get(f"{API}/health").json()
    assert health["database"] is True and health["status"] == "ok"


def test_writes_are_committed_before_the_response_is_sent(client: TestClient) -> None:
    """Regression: the session used to commit after the response, so an immediate follow-up request could 401."""
    from sqlalchemy import func

    for _ in range(5):
        auth = register(client)
        with session_scope() as db:  # a separate connection must already see the committed user
            assert db.scalar(select(func.count()).select_from(User)) is not None
        assert client.get(f"{API}/profile", headers=auth).status_code == 200
    email = "commit-check@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "Wardrobe123", "display_name": "C"})
    assert r.status_code == 201
    with session_scope() as db:
        assert db.scalar(select(User).where(User.email == email)) is not None
