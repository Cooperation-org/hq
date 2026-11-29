"""This backend's JSON, under /api/. Every member of an org reads all of its HQ. Admins and
stewards edit the org's statements, principles and goals; a member edits their own goals
(holder `person:<sub>`) and what hangs on them (CONTRACT.md section 5)."""

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Goal, Link, Measure, Membership, Org, Principle, Reading, Statement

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


KINDS = {
    "statements": (Statement, StatementS),
    "principles": (Principle, PrincipleS),
    "goals": (Goal, GoalS),
    "measures": (Measure, MeasureS),
    "readings": (Reading, ReadingS),
    "links": (Link, LinkS),
}


def membership(request, slug):
    org = get_object_or_404(Org, slug=slug)
    m = Membership.objects.filter(org=org, user=request.user).first()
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
    """obj: a saved row, or an unsaved one built from the request."""
    if can_edit_org(request, m):
        return True
    goal = goal_of(obj)
    return goal is not None and goal.holder == person_holder(request.user)


class OrgsView(APIView):
    def get(self, request):
        rows = Membership.objects.filter(user=request.user).select_related("org").order_by("org__name")
        return Response([{"slug": r.org.slug, "name": r.org.name, "role": r.role} for r in rows])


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
        draft = model(**{**ser.validated_data, **extra})
        if goal_of(draft) is not None and goal_of(draft).org_id != org.pk:
            raise ValidationError("that goal is not in this org")
        if not may_write(request, m, draft):
            raise PermissionDenied("not allowed to edit this")
        obj = ser.save(**extra)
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
        return Response(ser_class(ser.save()).data)

    def delete(self, request, slug, kind, pk):
        obj, _ = self._get(request, slug, kind, pk)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def get_object_or_404_kind(kind):
    from django.http import Http404

    if kind not in KINDS:
        raise Http404
    return KINDS[kind]
