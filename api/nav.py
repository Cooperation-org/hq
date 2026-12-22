"""The bar across the org's apps (baobab CONTRACT.md section 6), served to `embed/nav.js`.

Places are the org's own rows: its materials in the group settings.NAV_GROUP, in their
order. Names and addresses of apps only, so the bar is there before a person has signed in
to HQ; each app still checks who they are."""

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .models import Material, Org


def places(org):
    rows = list(Material.objects.filter(org=org, group=settings.NAV_GROUP).order_by("position", "id"))
    replaced = {r.supersedes_id for r in rows if r.supersedes_id}
    return [{"label": r.title, "url": r.url} for r in rows if r.pk not in replaced]


@require_GET
def nav(request):
    slug = request.GET.get("org")
    org = Org.objects.filter(slug=slug).first() if slug else Org.objects.order_by("id").first()
    if org is None:
        return JsonResponse({"error": "no such org"}, status=404)
    answer = JsonResponse({"site": {"name": org.name, "url": request.build_absolute_uri("/")},
                           "tools": places(org)})
    # Open to anyone and read without credentials, so any app's page may ask.
    answer["Access-Control-Allow-Origin"] = "*"
    return answer
