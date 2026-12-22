"""HQ: an org's mission, vision, principles, goals and measures (the HQ design in the
projects repo, Internal/11-25-2026-hq-design.md). Who may see what is decided in views.py."""

from django.conf import settings
from django.db import models


class Identity(models.Model):
    """The sign-in provider's stable id for a person (the OIDC `sub`)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="identities")
    issuer = models.URLField()
    sub = models.CharField(max_length=255)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["issuer", "sub"], name="uniq_identity")]


class Sourced(models.Model):
    """Every model inherits this. patterns/source-and-publish.md.
    source_of_truth: where this row's facts are owned, when not here. Empty: this row is the source.
    publish_to: where this row is sent once written. Empty: not sent."""

    source_of_truth = models.TextField(blank=True, default="")
    publish_to = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Org(Sourced):
    """The join key. Same slug as amebo, GovKit and act use for this org."""

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=200)
    context_repo = models.TextField(blank=True, default="")
    # Opens the org's share page (materials marked "link") to anyone who has it. Empty: no share page.
    share_token = models.CharField(max_length=64, blank=True, default="")
    # Everyone who signs in with LinkedTrust gets this role here, with no other step. For now
    # every org is open; later, who gets in may be decided by LinkedClaims carried on the sign-in.
    # Empty: only people given a membership (by hand or from GovKit).
    open_role = models.CharField(max_length=7, blank=True, default="steward", choices=[("member", "member"), ("steward", "steward")])

    def __str__(self):
        return self.name


class Membership(Sourced):
    """A person's place in an org here. With GovKit set (GOVKIT_BASE_URL), rows are copied
    from GovKit at each sign-in and `source_of_truth` names GovKit; without it, an admin
    grants them by hand (source_of_truth empty) and sign-in leaves those alone."""

    class Role(models.TextChoices):
        ADMIN = "admin"
        STEWARD = "steward"
        MEMBER = "member"

    org = models.ForeignKey(Org, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hq_memberships")
    role = models.CharField(max_length=7, choices=Role.choices, default=Role.MEMBER)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["org", "user"], name="uniq_membership")]

    @property
    def edits_org(self):
        return self.role in (self.Role.ADMIN, self.Role.STEWARD)


class Words(Sourced):
    """Fields every record of the org's own words carries. Words are verbatim (`text`), or
    live elsewhere (`pointer`). A proposal (from amebo or anyone) has `accepted_at` empty and
    does not show until a person accepts it."""

    org = models.ForeignKey(Org, on_delete=models.CASCADE)
    holder = models.CharField(max_length=200, default="org")  # org | project:<slug> | person:<sub>
    period = models.CharField(max_length=80, blank=True, default="")  # their words; empty = always
    source = models.TextField(blank=True, default="")  # where it came from, their words
    written_by = models.CharField(max_length=200, blank=True, default="")
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True


class Statement(Words):
    """Mission, vision, values, OKR document, pattern library: `name` is the team's word."""

    name = models.CharField(max_length=120)
    text = models.TextField(blank=True, default="")
    pointer = models.TextField(blank=True, default="")
    informs_priority = models.BooleanField(default=False)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=~(models.Q(text="") & models.Q(pointer="")) & (models.Q(text="") | models.Q(pointer="")),
                name="statement_text_xor_pointer",
            )
        ]


class Principle(Words):
    """One thing the org tries to stick to. One row each, so work is reviewed against it by URL."""

    text = models.TextField()

    class Meta:
        ordering = ["id"]


class Goal(Words):
    """What the org is trying to achieve. A short-term goal may sit under a long-term one."""

    class Horizon(models.TextChoices):
        LONG = "long"
        SHORT = "short"

    class Status(models.TextChoices):
        OPEN = "open"
        MET = "met"
        DROPPED = "dropped"

    title = models.TextField()
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    horizon = models.CharField(max_length=5, choices=Horizon.choices, default=Horizon.SHORT)
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.OPEN)
    due_on = models.DateField(null=True, blank=True)  # only a date a person or a published source set

    class Meta:
        ordering = ["horizon", "id"]


class Measure(Sourced):
    """How close a goal is. The count lives where it is counted (`count_url` answers
    {"count": n}), or people type readings. Not both."""

    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="measures")
    name = models.CharField(max_length=200)
    target = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=60, blank=True, default="")  # their word: cases, hours, people
    count_url = models.TextField(blank=True, default="")
    last_count = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]


class Reading(Sourced):
    """A number a person typed, for a measure no system counts."""

    measure = models.ForeignKey(Measure, on_delete=models.CASCADE, related_name="readings")
    value = models.DecimalField(max_digits=14, decimal_places=2)
    on = models.DateField()
    entered_by = models.CharField(max_length=200, blank=True, default="")
    evidence_url = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-on", "-id"]


class Link(Sourced):
    """A goal's relation to a record another system owns, by that record's URL."""

    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="links")
    rel = models.CharField(max_length=40)  # campaign, epic, story, materials, event, post, doc, claw, principle, pattern
    url = models.TextField()

    class Meta:
        ordering = ["rel", "id"]


class Material(Sourced):
    """A deck, talk, article, demo or any page the org points people to, by URL. `group` is the
    org's own word ("Decks", "Press", "For LPs"). A new version names the one it replaces in
    `supersedes`; the earlier one stays and is listed under it."""

    class Visibility(models.TextChoices):
        MEMBERS = "members"
        LINK = "link"  # also on the org's share page

    org = models.ForeignKey(Org, on_delete=models.CASCADE, related_name="materials")
    group = models.CharField(max_length=120)
    title = models.TextField()
    url = models.TextField()
    on = models.DateField(null=True, blank=True)  # the date the source gives
    via = models.CharField(max_length=200, blank=True, default="")  # publisher, venue, show
    supersedes = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="later")
    visibility = models.CharField(max_length=7, choices=Visibility.choices, default=Visibility.MEMBERS)
    position = models.IntegerField(default=0)
    added_by = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        ordering = ["group", "position", "-on", "id"]


class Block(Sourced):
    """One part of an HQ page, in the order the org set. An org may keep several pages
    (`page`: "Sales", "LinkedClaims", "Partners"); each is its own list of blocks.
    config: for statements {"names": [...]}, for materials {"groups": [...]}; empty = all."""

    class Kind(models.TextChoices):
        STATEMENTS = "statements"
        PRINCIPLES = "principles"
        GOALS = "goals"
        MATERIALS = "materials"

    org = models.ForeignKey(Org, on_delete=models.CASCADE, related_name="blocks")
    page = models.CharField(max_length=80, default="HQ")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    title = models.CharField(max_length=120, blank=True, default="")  # shown above it; empty = none
    config = models.JSONField(default=dict, blank=True)
    position = models.IntegerField(default=0)
    shown = models.BooleanField(default=True)

    class Meta:
        ordering = ["page", "position", "id"]
