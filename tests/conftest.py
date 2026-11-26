import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db as _db
from app.models import User


@pytest.fixture(scope="function")
def app():
    app = create_app()
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        WTF_CSRF_ENABLED=False,
        SECRET_KEY="test-secret",
        MQTT_HOST="",
        DISEASE_MODEL_PATH="/nonexistent",
    )
    with app.app_context():
        _db.drop_all()
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def farmer(app):
    u = User(username="farmer1", full_name="Test Farmer", role="farmer", language="st")
    u.set_password("password123")
    _db.session.add(u)
    _db.session.commit()
    return u


@pytest.fixture
def expert(app):
    u = User(username="expert1", full_name="Test Expert",
             role="expert", is_verified=True)
    u.set_password("password123")
    _db.session.add(u)
    _db.session.commit()
    return u


@pytest.fixture
def logged_in_client(client, farmer):
    client.post("/auth/login", data={
        "username": "farmer1",
        "password": "password123",
    })
    return client