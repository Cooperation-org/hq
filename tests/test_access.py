import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from api import govkit
from api.models import Goal, Identity, Membership, Org, Statement

EMBED = {"HTTP_X_EMBED": "1", "HTTP_ORIGIN": "https://cards.example", "content_type": "application/json"}


def make(name, org=None, role=None):
    u = get_user_model().objects.create_user(username=name, email=f"{name}@example.com")
    Identity.objects.create(user=u, issuer="https://live.linkedtrust.us", sub=f"sub-{name}")
    if org:
        Membership.objects.create(org=org, user=u, role=role)
    return u


@pytest.fixture
def org(db):
    return Org.objects.create(slug="rtv", name="Raise the Voices", open_role="")


def test_every_member_reads_everything_a_stranger_reads_nothing(client, org):
    steward, member, stranger = make("s", org, "steward"), make("m", org, "member"), make("x")
    client.force_login(steward)
    assert client.post("/api/orgs/rtv/statements/", {"name": "mission", "text": "w"}, **EMBED).status_code == 201
    assert client.post("/api/orgs/rtv/principles/", {"text": "p", "period": "Q1 2027"}, **EMBED).status_code == 201
    client.force_login(member)
    body = client.get("/api/orgs/rtv/").json()
    assert body["statements"][0]["name"] == "mission" and body["principles"][0]["period"] == "Q1 2027"
    assert body["edits_org"] is False
    client.force_login(stranger)
    assert client.get("/api/orgs/rtv/").status_code == 403


def test_a_member_edits_only_their_own_goals(client, org):
    steward, member = make("s", org, "steward"), make("m", org, "member")
    client.force_login(member)
    assert client.post("/api/orgs/rtv/statements/", {"name": "vision", "text": "w"}, **EMBED).status_code == 403
    r = client.post("/api/orgs/rtv/goals/", {"title": "mine", "holder": "org"}, **EMBED)
    assert r.status_code == 201 and r.json()["holder"] == "person:sub-m"
    mine = r.json()["id"]
    m = client.post("/api/orgs/rtv/measures/", {"goal": mine, "name": "hours", "unit": "hours"}, **EMBED)
    assert m.status_code == 201
    assert client.post("/api/orgs/rtv/readings/", {"measure": m.json()["id"], "value": 3, "on": "2026-11-29"}, **EMBED).status_code == 201
    theirs = Goal.objects.create(org=org, title="org goal", accepted_at="2026-11-29T00:00Z")
    assert client.patch(f"/api/orgs/rtv/goals/{theirs.pk}/", {"title": "x"}, **EMBED).status_code == 403
    client.force_login(steward)
    assert client.patch(f"/api/orgs/rtv/goals/{theirs.pk}/", {"status": "met"}, **EMBED).status_code == 200


def test_a_statement_needs_words_or_a_pointer(client, org):
    client.force_login(make("s", org, "admin"))
    assert client.post("/api/orgs/rtv/statements/", {"name": "values"}, **EMBED).status_code == 400


def test_proposals_do_not_show_until_accepted(client, org):
    Statement.objects.create(org=org, name="mission", text="proposed")
    client.force_login(make("m", org, "member"))
    assert "statements" not in client.get("/api/orgs/rtv/").json()


@override_settings(GOVKIT_BASE_URL="https://dash.example", GOVKIT_S2S_TOKEN="t")
def test_govkit_memberships_are_copied_and_hand_grants_kept(db):
    u = make("m")
    hand = Org.objects.create(slug="own", name="Own")
    Membership.objects.create(org=hand, user=u, role="admin")
    govkit.apply(u, {"memberships": [{"org_slug": "rtv", "org_name": "RTV", "role": "steward"}]})
    rows = {m.org.slug: m for m in Membership.objects.filter(user=u)}
    assert rows["rtv"].role == "steward" and rows["rtv"].source_of_truth == "https://dash.example/o/rtv/members/"
    assert rows["own"].source_of_truth == ""
    govkit.apply(u, {"memberships": []})
    assert set(Membership.objects.filter(user=u).values_list("org__slug", flat=True)) == {"own"}


def test_govkit_unset_does_nothing(db):
    u = make("m")
    govkit.sync(u, "sub-m")
    assert not Membership.objects.filter(user=u).exists()


def test_the_page_links_to_govkit_only_when_there_is_one(client, org):
    client.force_login(make("g", org, "member"))
    with override_settings(GOVKIT_BASE_URL=""):
        assert "GovKit" not in client.get("/o/rtv/").content.decode()
    with override_settings(GOVKIT_BASE_URL="https://govkit.example"):
        assert 'href="https://govkit.example/o/rtv/"' in client.get("/o/rtv/").content.decode()
