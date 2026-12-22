import pytest
from django.contrib.auth import get_user_model

from api import thumbs
from api.models import Material, Org


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://10.0.0.100:5432/", "http://localhost/", "http://169.254.169.254/latest/", "file:///etc/passwd", "ftp://93.184.216.34/"])
def test_private_addresses_are_refused(url):
    assert not thumbs.is_public(url)


def test_public_address_is_allowed():
    assert thumbs.is_public("https://1.1.1.1/")


def test_ready_made_stills():
    assert thumbs.still("https://www.youtube.com/watch?v=L5uARHb0-mA&t=3").endswith("/L5uARHb0-mA/hqdefault.jpg")
    assert thumbs.still("https://youtu.be/L5uARHb0-mA").endswith("/L5uARHb0-mA/hqdefault.jpg")
    assert "id=1tEDL4_QTAjMtxn9Bk1BCabcdefgh&" in thumbs.still("https://docs.google.com/presentation/d/1tEDL4_QTAjMtxn9Bk1BCabcdefgh/edit#slide=1")
    assert thumbs.still("https://linkedtrust.us/work/") is None


@pytest.mark.django_db
def test_a_picture_is_listed_once_made_and_only_for_people_signed_in(client, settings, tmp_path):
    settings.THUMBS_DIR = str(tmp_path)
    org = Org.objects.create(slug="acme", name="Acme")
    m = Material.objects.create(org=org, group="Decks", title="D", url="https://deck.example/")
    user = get_user_model().objects.create_user(username="u")
    client.force_login(user)
    assert client.get("/api/orgs/acme/").json()["materials"][0]["thumb"] == ""
    thumbs.path_for(m.url).write_bytes(b"jpeg")
    where = client.get("/api/orgs/acme/").json()["materials"][0]["thumb"]
    assert client.get(where).status_code == 200
    assert client.get("/thumbs/..%2f.env").status_code == 404
    client.logout()
    assert client.get(where).status_code == 404
