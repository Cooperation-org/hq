import pytest

from api.models import Material, Org


@pytest.fixture
def org(db):
    return Org.objects.create(slug="acme", name="Acme")


def test_the_bar_is_the_orgs_apps_in_order_and_open_to_anyone(client, org):
    Material.objects.create(org=org, group="Apps", title="CRM", url="https://crm.example/", position=2)
    Material.objects.create(org=org, group="Apps", title="Tasks", url="https://tasks.example/", position=1)
    Material.objects.create(org=org, group="Decks", title="Private deck", url="https://deck.example/")
    r = client.get("/api/nav/?org=acme", HTTP_ORIGIN="https://anywhere.example")
    assert [t["label"] for t in r.json()["tools"]] == ["Tasks", "CRM"]
    assert r.json()["site"]["name"] == "Acme"
    assert r["Access-Control-Allow-Origin"] == "*"


def test_no_such_org(client, org):
    assert client.get("/api/nav/?org=nope").status_code == 404
