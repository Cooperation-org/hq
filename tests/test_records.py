import pytest
from django.db import IntegrityError, transaction

from api.models import Goal, Link, Measure, Org, Principle, Statement


@pytest.fixture
def org(db):
    return Org.objects.create(slug="raise-the-voices", name="Raise the Voices")


def test_a_statement_is_words_or_a_pointer_not_both_not_neither(org):
    Statement.objects.create(org=org, name="mission", text="words")
    Statement.objects.create(org=org, name="vision", pointer="repo:docs/vision.md")
    for kw in ({"text": "a", "pointer": "b"}, {}):
        with pytest.raises(IntegrityError), transaction.atomic():
            Statement.objects.create(org=org, name="values", **kw)


def test_goals_nest_and_link_by_url(org):
    long = Goal.objects.create(org=org, title="t", horizon="long")
    short = Goal.objects.create(org=org, title="s", parent=long, period="Q1 2027")
    p = Principle.objects.create(org=org, text="p", period="next 4 months")
    Link.objects.create(goal=short, rel="principle", url=f"https://hq.example/principles/{p.pk}")
    Measure.objects.create(goal=short, name="cases", unit="cases", target=100)
    assert list(long.children.all()) == [short]
    assert short.links.get().rel == "principle"
    assert short.source_of_truth == "" and short.publish_to == ""
