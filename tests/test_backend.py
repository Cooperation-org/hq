import pytest
from django.contrib.auth import get_user_model

from api.models import Identity, Membership, Org


@pytest.fixture
def person(db):
    return get_user_model().objects.create_user(username="a@example.com", email="a@example.com")


def test_signed_out_is_told_to_sign_in(client, db):
    assert client.get("/api/orgs/").status_code == 401


def test_health(client, db):
    assert client.get("/health/").json() == {"ok": True}


def test_web_components_are_served(client, db):
    from django.contrib.staticfiles import finders

    assert finders.find("embed/kit.js") and finders.find("embed/hq.js")
