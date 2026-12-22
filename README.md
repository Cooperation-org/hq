# HQ

An org's headquarters: mission, vision and values (statements), principles, goals long and
short, and measures that count anything (cases, hours, people), linked by URL to campaigns,
epics and stories where they live. A baobab backend; any dashboard can show its web
components. Design: `Internal/11-25-2026-hq-design.md` in the projects repo.

Access: every member of an org reads all of its HQ. Admins and stewards edit the org's rows; a
member edits their own goals. With `GOVKIT_BASE_URL` set, memberships and roles are copied
from GovKit at each sign-in (`GOVKIT_S2S_TOKEN` too); without it,
grant them by hand at `/admin/`. Made from [Cooperation-org/baobab](https://github.com/Cooperation-org/baobab); its rules are
[CONTRACT.md](https://github.com/Cooperation-org/baobab/blob/main/CONTRACT.md).

## Run it

```
uv venv && uv pip install -r requirements.txt
cp .env.example .env          # DATABASE_URL and the OIDC client
.venv/bin/playwright install chromium-headless-shell   # takes the pictures of materials
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 8001
.venv/bin/pytest
```

Production: `gunicorn config.wsgi:application`, after `manage.py collectstatic`.
Locally without an OIDC client: `manage.py createsuperuser`, sign in at `/admin/`.

## Sign-in (LinkedTrust)

1. Register a client, one per app. The LinkedTrust admin runs, in `trust_claim_backend`:
   ```
   npx ts-node scripts/register-oidc-client.ts --name "HQ" \
     --redirect https://<this app's host>/auth/linkedtrust/callback
   ```
   Add a second `--redirect` for `http://localhost:8001/auth/linkedtrust/callback` to sign in locally.
2. Put the printed `client_id` and `client_secret` (shown once) in `.env` as
   `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET`.

Endpoints, scopes and the flow: `trust_claim_backend/docs/sso-integration.md`.

## What it serves

| Path | What |
|---|---|
| `/auth/login/?next=` | Sign in, then back to `next` (a URL on an origin in `EMBED_ORIGINS`) |
| `/api/me/` | The signed-in person |
| `/api/orgs/` | The orgs the signed-in person is a member of, with their role |
| `/api/orgs/<slug>/` | Everything the org filled in: statements, principles, goals with measures and links |
| `/api/orgs/<slug>/<kind>/` | POST a row (`X-Embed: 1`); kind: statements, principles, goals, measures, readings, links, materials, blocks |
| `/api/orgs/<slug>/order/` | POST `{"kind": "blocks"\|"materials", "ids": [...]}`: positions follow the list |
| `/o/<slug>/` | The org's HQ page: its blocks in order, one tab per page; members add and edit materials, admins and stewards arrange |
| `/s/<share_token>/` | Materials the org marked shared, for anyone with the link (set `share_token` on the org in `/admin/`) |
| `/api/orgs/<slug>/<kind>/<id>/` | PATCH or DELETE one row |
| `/thumbs/<name>.jpg` | A material's picture, for people signed in. Made when a link is added; `manage.py thumbs` makes any missing |
| `/health/` | `{"ok": true}` |
| `/api/nav/?org=<slug>` | The bar's places: the org's materials in the group `Apps` (`NAV_GROUP`), in order. Open to anyone |
| `/static/embed/nav.js` | `<site-nav data-org="<slug>">`: the bar across the org's apps, for any page |
| `/static/embed/hq.js` | `<hq-page>`, `<hq-materials>`, `<hq-statements>`, `<hq-principles>`, `<hq-goals>`, each `data-up="<this backend>" data-org="<slug>"` |

To show them on any dashboard, on the same registrable domain as this backend:

1. Put the dashboard's origin in `EMBED_ORIGINS` here.
2. On a dashboard made from the dashboard template: add this backend under Apps (API = this
   backend's URL, web components file = `<this backend>/static/embed/hq.js`) and a
   card with `"app": "hq", "tag": "hq-goals"`.
3. On any other page (GovKit's dash, a Django template, plain HTML):
   ```html
   <hq-goals data-up="https://<this backend>" data-org="<slug>"></hq-goals>
   <script src="https://<this backend>/static/embed/hq.js" defer></script>
   ```
   If that page sets a `Content-Security-Policy`, its `script-src` must allow this backend.

## Links

`/api/orgs/<slug>/`, `/api/orgs/<slug>/<kind>/<id>/`. Published link shapes never change (CONTRACT.md section 4).
