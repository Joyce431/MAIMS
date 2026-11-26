from app.models import User


def test_register_creates_user(client, app):
    r = client.post("/auth/register", data={
        "username": "newfarmer",
        "full_name": "New Farmer",
        "password": "strongpass123",
        "language": "st",
    }, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        u = User.query.filter_by(username="newfarmer").first()
        assert u is not None
        assert u.check_password("strongpass123")


def test_register_rejects_short_password(client):
    r = client.post("/auth/register", data={
        "username": "shorty",
        "full_name": "Short",
        "password": "abc",
    }, follow_redirects=True)
    assert b"at least 8" in r.data or b"Password" in r.data


def test_register_rejects_duplicate(client, farmer):
    r = client.post("/auth/register", data={
        "username": "farmer1",
        "full_name": "Impostor",
        "password": "password123",
    }, follow_redirects=True)
    assert b"already" in r.data.lower()


def test_login_success(client, farmer):
    r = client.post("/auth/login", data={
        "username": "farmer1",
        "password": "password123",
    }, follow_redirects=True)
    assert r.status_code == 200
    assert b"Dashboard" in r.data or b"dashboard" in r.data.lower()


def test_login_wrong_password(client, farmer):
    r = client.post("/auth/login", data={
        "username": "farmer1",
        "password": "wrong",
    }, follow_redirects=True)
    assert b"Invalid" in r.data or b"invalid" in r.data


def test_logout(logged_in_client):
    r = logged_in_client.get("/auth/logout", follow_redirects=True)
    assert r.status_code == 200


def test_dashboard_requires_login(client):
    r = client.get("/dashboard", follow_redirects=False)
    assert r.status_code == 302
    assert "/auth/login" in r.headers["Location"]