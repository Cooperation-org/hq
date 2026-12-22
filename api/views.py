"""This backend's JSON, under /api/. Every member of an org reads all of its HQ. Admins and
stewards edit the org's statements, principles and goals; a member edits their own goals
(holder `person:<sub>`) and what hangs on them (CONTRACT.md section 5)."""

import re
from pathlib import Path

from django.conf import settings
from django.db.models import Q as models_Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import thumbs
from .models import Block, Goal, Link, Material, Measure, Membership, Org, Principle, Reading, Statement

SOURCED = ["source_of_truth", "publish_to", "created_at", "updated_at"]
WORDS = ["holder", "period", "source", "written_by", "accepted_at"]


def site(request):
    return {"site_name": settings.SITE_NAME}


def health(request):
    from django.http import JsonResponse

    return JsonResponse({"ok": True})


def person_holder(user):
    ident = user.identities.filter(issuer=settings.OIDC_ISSUER).first()
    return f"person:{ident.sub}" if ident else f"person:{user.pk}"


class MeView(APIView):
    def get(self, request):
        u = request.user
        return Response({"name": u.get_full_name() or u.email, "email": u.email})


class StatementS(serializers.ModelSerializer):
    class Meta:
        model = Statement
        fields = ["id", "name", "text", "pointer", "informs_priority", *WORDS, *SOURCED]
        read_only_fields = ["written_by", "accepted_at", "created_at", "updated_at"]

    def validate(self, data):
        text = data.get("text", getattr(self.instance, "text", ""))
        pointer = data.get("pointer", getattr(self.instance, "pointer", ""))
        if bool(text) == bool(pointer):
            raise ValidationError("words or a pointer, one of them")
        return data


class PrincipleS(serializers.ModelSerializer):
    class Meta:
        model = Principle
        fields = ["id", "text", *WORDS, *SOURCED]
        read_only_fields = ["written_by", "accepted_at", "created_at", "updated_at"]


class ReadingS(serializers.ModelSerializer):
    class Meta:
        model = Reading
        fields = ["id", "measure", "value", "on", "entered_by", "evidence_url", *SOURCED]
        read_only_fields = ["entered_by", "created_at", "updated_at"]


class MeasureS(serializers.ModelSerializer):
    latest = serializers.SerializerMethodField()

    class Meta:
        model = Measure
        fields = ["id", "goal", "name", "target", "unit", "count_url", "last_count", "read_at", "latest", *SOURCED]
        read_only_fields = ["last_count", "read_at", "created_at", "updated_at"]

    def get_latest(self, m):
        r = m.readings.first()
        return ReadingS(r).data if r else None


class LinkS(serializers.ModelSerializer):
    class Meta:
        model = Link
        fields = ["id", "goal", "rel", "url", *SOURCED]
        read_only_fields = ["created_at", "updated_at"]


class GoalS(serializers.ModelSerializer):
    measures = MeasureS(many=True, read_only=True)
    links = LinkS(many=True, read_only=True)

    class Meta:
        model = Goal
        fields = ["id", "title", "parent", "horizon", "status", "due_on", "measures", "links", *WORDS, *SOURCED]
        read_only_fields = ["written_by", "accepted_at", "created_at", "updated_at"]


class MaterialS(serializers.ModelSerializer):
    thumb = serializers.SerializerMethodField()

    def get_thumb(self, m):
        return thumbs.address_of(m.url)

    class Meta:
        model = Material
        fields = ["id", "group", "title", "url", "thumb", "on", "via", "supersedes", "visibility", "position", "added_by", *SOURCED]
        read_only_fields = ["added_by", "created_at", "updated_at"]

    def validate_url(self, v):
        if not v.startswith(("https://", "http://")):
            raise ValidationError("a web address, starting with https://")
        return v


class BlockS(serializers.ModelSerializer):
    class Meta:
        model = Block
        fields = ["id", "page", "kind", "title", "config", "position", "shown", *SOURCED]
        read_only_fields = ["created_at", "updated_at"]

    def validate_config(self, v):
        if not isinstance(v, dict):
            raise ValidationError("an object")
        for key in ("names", "groups"):
            if key in v and not (isinstance(v[key], list) and all(isinstance(x, str) for x in v[key])):
                raise ValidationError(f"{key}: a list of words")
        return v


KINDS = {
    "statements": (Statement, StatementS),
    "principles": (Principle, PrincipleS),
    "goals": (Goal, GoalS),
    "measures": (Measure, MeasureS),
    "readings": (Reading, ReadingS),
    "links": (Link, LinkS),
    "materials": (Material, MaterialS),
    "blocks": (Block, BlockS),
}


OPEN_SOURCE = "open to every LinkedTrust sign-in"


def join_open(org, user):
    """An org open to every sign-in makes the person a member the first time they come."""
    m = Membership.objects.filter(org=org, user=user).first()
    if m is None and org.open_role:
        m, _ = Membership.objects.get_or_create(org=org, user=user, defaults={"role": org.open_role, "source_of_truth": OPEN_SOURCE})
    return m


def orgs_for(user):
    rows = Org.objects.all() if user.is_superuser else Org.objects.filter(models_Q(memberships__user=user) | ~models_Q(open_role=""))
    return rows.distinct().order_by("name")


def membership(request, slug):
    org = get_object_or_404(Org, slug=slug)
    m = join_open(org, request.user)
    if m is None and not request.user.is_superuser:
        raise PermissionDenied("not a member of this org")
    return org, m


def can_edit_org(request, m):
    return request.user.is_superuser or (m is not None and m.edits_org)


def goal_of(obj):
    if isinstance(obj, Goal):
        return obj
    if isinstance(obj, (Measure, Link)):
        return obj.goal
    if isinstance(obj, Reading):
        return obj.measure.goal
    return None


def may_write(request, m, obj):
    """obj: a saved row, or an unsaved one built from the request.
    Materials: every member adds and edits them, so whoever uses a deck can fix its link."""
    if can_edit_org(request, m):
        return True
    if isinstance(obj, Material):
        return m is not None
    goal = goal_of(obj)
    return goal is not None and goal.holder == person_holder(request.user)


class OrgsView(APIView):
    def get(self, request):
        out = []
        for org in orgs_for(request.user):
            m = join_open(org, request.user)
            out.append({"slug": org.slug, "name": org.name, "role": m.role if m else "admin"})
        return Response(out)


class HQView(APIView):
    """Everything an org has filled in, accepted rows only. Empty parts are left out."""

    def get(self, request, slug):
        org, m = membership(request, slug)
        accepted = {"accepted_at__isnull": False}
        goals = Goal.objects.filter(org=org, **accepted).prefetch_related("measures__readings", "links")
        body = {
            "org": {"slug": org.slug, "name": org.name},
            "role": m.role if m else "admin",
            "edits_org": can_edit_org(request, m),
            "me": person_holder(request.user),
            "statements": StatementS(Statement.objects.filter(org=org, **accepted), many=True).data,
            "principles": PrincipleS(Principle.objects.filter(org=org, **accepted), many=True).data,
            "goals": GoalS(goals, many=True).data,
            "materials": MaterialS(Material.objects.filter(org=org), many=True).data,
            "blocks": BlockS(Block.objects.filter(org=org), many=True).data,
            "share_token": org.share_token if can_edit_org(request, m) else None,
        }
        return Response({k: v for k, v in body.items() if v not in ([], None)})


class RowsView(APIView):
    """POST a new row of `kind` in this org. A person's own entry is accepted at once."""

    def post(self, request, slug, kind):
        org, m = membership(request, slug)
        model, ser_class = get_object_or_404_kind(kind)
        ser = ser_class(data=request.data)
        ser.is_valid(raise_exception=True)
        extra = {}
        if model in (Statement, Principle, Goal):
            extra = {"org": org, "written_by": request.user.email, "accepted_at": timezone.now()}
            if model is Goal and not can_edit_org(request, m):
                extra["holder"] = person_holder(request.user)
        if model is Reading:
            extra = {"entered_by": request.user.email}
        if model is Material:
            extra = {"org": org, "added_by": request.user.email}
            sup = ser.validated_data.get("supersedes")
            if sup is not None and sup.org_id != org.pk:
                raise ValidationError("that material is not in this org")
        if model is Block:
            extra = {"org": org}
        draft = model(**{**ser.validated_data, **extra})
        if goal_of(draft) is not None and goal_of(draft).org_id != org.pk:
            raise ValidationError("that goal is not in this org")
        if not may_write(request, m, draft):
            raise PermissionDenied("not allowed to edit this")
        obj = ser.save(**extra)
        if model is Material:
            thumbs.make_soon(obj.url)
        return Response(ser_class(obj).data, status=status.HTTP_201_CREATED)


class RowView(APIView):
    def _get(self, request, slug, kind, pk):
        org, m = membership(request, slug)
        model, ser_class = get_object_or_404_kind(kind)
        obj = get_object_or_404(model, pk=pk)
        owner = obj.org_id if hasattr(obj, "org_id") else goal_of(obj).org_id
        if owner != org.pk:
            raise PermissionDenied("not in this org")
        if not may_write(request, m, obj):
            raise PermissionDenied("not allowed to edit this")
        return obj, ser_class

    def patch(self, request, slug, kind, pk):
        obj, ser_class = self._get(request, slug, kind, pk)
        ser = ser_class(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        sup = ser.validated_data.get("supersedes")
        if sup is not None and (sup.org_id != obj.org_id or sup.pk == obj.pk):
            raise ValidationError("not a material this one can replace")
        obj = ser.save()
        if isinstance(obj, Material):
            thumbs.make_soon(obj.url)
        return Response(ser_class(obj).data)

    def delete(self, request, slug, kind, pk):
        obj, _ = self._get(request, slug, kind, pk)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def get_object_or_404_kind(kind):
    from django.http import Http404

    if kind not in KINDS:
        raise Http404
    return KINDS[kind]


class OrderView(APIView):
    """POST {"kind": "blocks"|"materials", "ids": [...]}: positions follow the list, in one step."""

    def post(self, request, slug):
        from django.db import transaction

        org, m = membership(request, slug)
        kind = request.data.get("kind")
        model = {"blocks": Block, "materials": Material}.get(kind)
        ids = request.data.get("ids")
        if model is None or not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            raise ValidationError("kind blocks or materials, and ids: a list of numbers")
        if model is Block and not can_edit_org(request, m):
            raise PermissionDenied("not allowed to arrange this page")
        rows = {r.pk: r for r in model.objects.filter(org=org, pk__in=ids)}
        if len(rows) != len(set(ids)):
            raise ValidationError("some of those are not in this org")
        with transaction.atomic():
            for n, pk in enumerate(ids):
                model.objects.filter(pk=pk).update(position=n)
        return Response({"ok": True})


def page(request, slug):
    """The org's own HQ page: its blocks, drawn by this backend's web components."""
    from django.shortcuts import redirect, render

    if not request.user.is_authenticated:
        return redirect(f"/auth/login/?next={request.path}")
    org = get_object_or_404(Org, slug=slug)
    if not (request.user.is_superuser or join_open(org, request.user)):
        return render(request, "api/hq.html", {"org": None}, status=403)
    return render(request, "api/hq.html", {"org": org})


def home(request):
    from django.shortcuts import redirect, render

    if not request.user.is_authenticated:
        return redirect("/auth/login/?next=/")
    orgs = list(orgs_for(request.user))
    if len(orgs) == 1:
        return redirect(f"/o/{orgs[0].slug}/")
    return render(request, "api/home.html", {"orgs": orgs})


def thumb(request, name):
    """A material's picture, for people signed in here."""
    from django.http import FileResponse, Http404

    if not request.user.is_authenticated or not re.fullmatch(r"[0-9a-f]{32}\.jpg", name):
        raise Http404
    path = Path(settings.THUMBS_DIR) / name
    if not path.exists():
        raise Http404
    resp = FileResponse(path.open("rb"), content_type="image/jpeg")
    resp["Cache-Control"] = "private, max-age=86400"
    return resp


def share(request, token):
    """Materials an org marked "link", for anyone with the link. No sign-in, nothing else."""
    from django.http import Http404
    from django.shortcuts import render

    if len(token) < 20:
        raise Http404
    org = Org.objects.filter(share_token=token).first()
    if org is None:
        raise Http404
    rows = Material.objects.filter(org=org, visibility=Material.Visibility.LINK)
    replaced = set(rows.exclude(supersedes=None).values_list("supersedes_id", flat=True))
    groups = {}
    for r in rows:
        if r.pk not in replaced:
            groups.setdefault(r.group, []).append(r)
    resp = render(request, "api/share.html", {"org": org, "groups": groups})
    resp["X-Robots-Tag"] = "noindex"
    resp["Referrer-Policy"] = "no-referrer"
    return resp
