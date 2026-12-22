from api.models import Block, Material, Org
from tests.test_access import EMBED, make

import pytest


@pytest.fixture
def org(db):
    return Org.objects.create(slug="linkedtrust", name="LinkedTrust", share_token="t" * 32, open_role="")


def test_every_member_adds_and_edits_materials_a_stranger_cannot(client, org):
    member, stranger = make("m", org, "member"), make("x")
    client.force_login(member)
    r = client.post("/api/orgs/linkedtrust/materials/", {"group": "Decks", "title": "v1", "url": "https://example.com/1"}, **EMBED)
    assert r.status_code == 201 and r.json()["added_by"] == "m@example.com"
    v1 = r.json()["id"]
    r = client.post("/api/orgs/linkedtrust/materials/", {"group": "Decks", "title": "v2", "url": "https://example.com/2", "supersedes": v1}, **EMBED)
    assert r.status_code == 201
    assert client.patch(f"/api/orgs/linkedtrust/materials/{v1}/", {"title": "v1b"}, **EMBED).status_code == 200
    assert client.post("/api/orgs/linkedtrust/materials/", {"group": "Decks", "title": "x", "url": "javascript:alert(1)"}, **EMBED).status_code == 400
    assert len(client.get("/api/orgs/linkedtrust/").json()["materials"]) == 2
    client.force_login(stranger)
    assert client.patch(f"/api/orgs/linkedtrust/materials/{v1}/", {"title": "no"}, **EMBED).status_code == 403


def test_a_new_version_cannot_point_at_another_orgs_material(client, org):
    other = Org.objects.create(slug="o", name="O", open_role="")
    theirs = Material.objects.create(org=other, group="Decks", title="t", url="https://example.com")
    client.force_login(make("m", org, "member"))
    r = client.post("/api/orgs/linkedtrust/materials/", {"group": "Decks", "title": "v", "url": "https://example.com", "supersedes": theirs.pk}, **EMBED)
    assert r.status_code == 400


def test_only_admins_and_stewards_arrange_the_page(client, org):
    steward, member = make("s", org, "steward"), make("m", org, "member")
    client.force_login(member)
    assert client.post("/api/orgs/linkedtrust/blocks/", {"kind": "materials"}, **EMBED).status_code == 403
    client.force_login(steward)
    a = client.post("/api/orgs/linkedtrust/blocks/", {"kind": "statements", "page": "Sales", "config": {"names": ["purpose"]}}, **EMBED).json()["id"]
    b = client.post("/api/orgs/linkedtrust/blocks/", {"kind": "materials", "page": "Sales", "config": {"groups": ["Decks"]}}, **EMBED).json()["id"]
    assert client.post("/api/orgs/linkedtrust/order/", {"kind": "blocks", "ids": [b, a]}, **EMBED).status_code == 200
    assert [x["id"] for x in client.get("/api/orgs/linkedtrust/").json()["blocks"]] == [b, a]
    assert client.post("/api/orgs/linkedtrust/blocks/", {"kind": "materials", "config": {"groups": "Decks"}}, **EMBED).status_code == 400
    client.force_login(member)
    assert client.post("/api/orgs/linkedtrust/order/", {"kind": "blocks", "ids": [a, b]}, **EMBED).status_code == 403
    assert "share_token" not in client.get("/api/orgs/linkedtrust/").json()


def test_share_page_shows_only_shared_latest_versions(client, org):
    old = Material.objects.create(org=org, group="Decks", title="Deck v1", url="https://example.com/1", visibility="link")
    Material.objects.create(org=org, group="Decks", title="Deck v2", url="https://example.com/2", visibility="link", supersedes=old)
    Material.objects.create(org=org, group="Decks", title="Internal notes", url="https://example.com/3")
    r = client.get(f"/s/{'t' * 32}/")
    body = r.content.decode()
    assert r.status_code == 200 and "Deck v2" in body and "Deck v1" not in body and "Internal notes" not in body
    assert client.get("/s/short/").status_code == 404
    org.share_token = ""
    org.save()
    assert client.get(f"/s/{'t' * 32}/").status_code == 404


def test_page_needs_sign_in_and_membership(client, org):
    assert client.get("/o/linkedtrust/").status_code == 302
    client.force_login(make("x"))
    assert client.get("/o/linkedtrust/").status_code == 403
    client.force_login(make("m", org, "member"))
    r = client.get("/o/linkedtrust/")
    assert r.status_code == 200 and b"<hq-page" in r.content


def test_an_open_org_lets_every_sign_in_in_with_no_other_step(client, org):
    org.open_role = "steward"
    org.save()
    newcomer = make("new")
    client.force_login(newcomer)
    assert client.get("/").status_code == 302
    assert client.get("/o/linkedtrust/").status_code == 200
    body = client.get("/api/orgs/linkedtrust/").json()
    assert body["edits_org"] is True
    assert client.get("/api/orgs/").json() == [{"slug": "linkedtrust", "name": "LinkedTrust", "role": "steward"}]
    closed = Org.objects.create(slug="closed", name="Closed", open_role="")
    assert client.get("/api/orgs/closed/").status_code == 403
    assert client.get("/o/closed/").status_code == 403
