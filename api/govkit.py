"""Copy this person's org memberships from GovKit at sign-in (baobab
patterns/source-and-publish.md). GovKit holds an org's members and access levels; HQ keeps
a copy so it works on its own. Off when GOVKIT_BASE_URL or GOVKIT_S2S_TOKEN is unset: then
memberships are granted by hand in HQ."""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.db import transaction

from .models import Membership, Org

log = logging.getLogger(__name__)
TIMEOUT_SECONDS = 5
ROLES = {r.value for r in Membership.Role}


def identity_url(sub):
    base = settings.GOVKIT_BASE_URL.rstrip("/")
    return f"{base}/api/v1/accounts/s2s/identity/linkedtrust/{urllib.parse.quote(sub, safe='')}/"


def fetch(sub):
    """GovKit's answer for this LinkedTrust subject: a dict, {} when GovKit does not know
    them (404), or None when GovKit could not be asked."""
    req = urllib.request.Request(identity_url(sub), headers={"Authorization": f"Bearer {settings.GOVKIT_S2S_TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        log.warning("govkit identity: HTTP %s", e.code)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        log.warning("govkit identity: %s", e)
    return None


@transaction.atomic
def apply(user, answer):
    """Make this person's GovKit-sourced memberships match GovKit's answer. Hand-granted
    memberships are not touched."""
    source = f"{settings.GOVKIT_BASE_URL.rstrip('/')}/o/"
    seen = set()
    for m in answer.get("memberships") or []:
        slug, role = m.get("org_slug"), m.get("role")
        if not slug or role not in ROLES:
            continue
        org, _ = Org.objects.get_or_create(slug=slug, defaults={"name": m.get("org_name") or slug, "source_of_truth": f"{source}{slug}/"})
        row, _ = Membership.objects.get_or_create(org=org, user=user, defaults={"role": role, "source_of_truth": f"{source}{slug}/members/"})
        if row.source_of_truth and row.role != role:
            row.role = role
            row.save(update_fields=["role", "updated_at"])
        seen.add(org.pk)
    Membership.objects.filter(user=user).exclude(source_of_truth="").exclude(org_id__in=seen).delete()


def sync(user, sub):
    if not (settings.GOVKIT_BASE_URL and settings.GOVKIT_S2S_TOKEN):
        return
    answer = fetch(sub)
    if answer is not None:  # GovKit unreachable: keep the last copy
        apply(user, answer)
