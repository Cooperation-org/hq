"""Pictures for materials: one small JPEG per web address, made once and kept in
settings.THUMBS_DIR. The file name comes from the address, so no row stores it.

In order: the video's own still (YouTube), the first slide or page (Google), the picture the
page names for link previews (unless its whole site shares that one), the page's own large
picture, else the page itself as a browser shows it. The browser may only reach public addresses: anyone who
signs in can add a link, and this server sits next to private ones."""

import hashlib
import ipaddress
import re
import socket
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from django.conf import settings

WIDTH, HEIGHT = 1280, 720
YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
GOOGLE_FILE = re.compile(r"^/(?:presentation|document|spreadsheets|file)/d/([\w-]{20,})")


def name_for(url):
    return hashlib.sha256(url.encode()).hexdigest()[:32] + ".jpg"


def path_for(url):
    return Path(settings.THUMBS_DIR) / name_for(url)


def address_of(url):
    """Where the page finds the picture, or "" when there is none yet."""
    return f"/thumbs/{name_for(url)}" if path_for(url).exists() else ""


def is_public(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        found = {i[4][0] for i in socket.getaddrinfo(parts.hostname, None)}
    except (OSError, UnicodeError):
        return False
    return bool(found) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found)


def still(url):
    """A ready-made picture of what the address holds, or None."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host in YOUTUBE:
        bits = [b for b in parts.path.split("/") if b]
        vid = parse_qs(parts.query).get("v", [""])[0] or (bits[-1] if bits else "")
        return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if re.fullmatch(r"[\w-]{11}", vid) else None
    if host in ("docs.google.com", "drive.google.com"):
        found = GOOGLE_FILE.match(parts.path)
        return f"https://drive.google.com/thumbnail?id={found[1]}&sz=w1280" if found else None
    return None


PREVIEW = """() => { const m = document.querySelector('meta[property="og:image"],meta[name="og:image"]');
  return m && m.content ? new URL(m.content, location.href).href : ''; }"""
LARGE = """() => { const fits = [...document.images].filter(i => { const w = i.naturalWidth, r = w / i.naturalHeight,
    shown = i.getBoundingClientRect().width; return w >= 600 && shown >= 500 && r > 1.2 && r < 2.6; });
  fits.sort((a, b) => b.naturalWidth * b.naturalHeight - a.naturalWidth * a.naturalHeight);
  return fits.length ? fits[0].currentSrc : ''; }"""
# What a site shows a browser it does not trust, in place of the page.
CHALLENGE = """() => /just a moment|client challenge|attention required|are you a robot/i.test(document.title)
  || (document.body.innerText.length < 600 && !!document.querySelector('input[name*="captcha" i], iframe[src*="captcha" i], img[src*="captcha" i]'))"""


def _own_picture(context, page, url, site_wide):
    """The picture that stands for this page, or "" when only a site-wide one is named."""
    named = page.evaluate(PREVIEW)
    root = "{0.scheme}://{0.netloc}/".format(urlsplit(url))
    if named and url.rstrip("/") != root.rstrip("/"):
        if root not in site_wide:
            front = context.new_page()
            try:
                front.goto(root, wait_until="domcontentloaded", timeout=15000)
                site_wide[root] = front.evaluate(PREVIEW)
            finally:
                front.close()
        if named == site_wide[root]:
            named = ""
    return named or page.evaluate(LARGE)


def _guard(route):
    if route.request.url.startswith(("data:", "blob:")) or is_public(route.request.url):
        route.continue_()
    else:
        route.abort()


def _picture(page, src):
    """Show one picture, filling the frame. False when it is not one."""
    page.set_content(f'<body style="margin:0"><img style="width:{WIDTH}px;height:{HEIGHT}px;object-fit:cover"></body>')
    return page.evaluate(
        "src => new Promise(ok => { const i = document.images[0]; i.onload = () => ok(i.naturalWidth > 120);"
        " i.onerror = () => ok(false); setTimeout(() => ok(false), 12000); i.src = src; })", src)


def make(urls):
    """Make the missing pictures, saving each as it comes. Yields (url, what happened)."""
    from playwright.sync_api import Error, sync_playwright

    Path(settings.THUMBS_DIR).mkdir(parents=True, exist_ok=True)
    site_wide = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for url in urls:
            out = path_for(url)
            if out.exists():
                continue
            if not is_public(url):
                yield url, "not a public address"
                continue
            context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=0.5, service_workers="block")
            context.route("**/*", _guard)
            page = context.new_page()
            try:
                src = still(url)
                if src:
                    if not _picture(page, src):
                        yield url, "no public picture"
                        continue
                else:
                    answer = page.goto(url, wait_until="load", timeout=20000)
                    if answer is None or not answer.ok:
                        yield url, f"answered {answer.status if answer else 'nothing'}"
                        continue
                    page.wait_for_timeout(1500)
                    if page.evaluate(CHALLENGE):
                        yield url, "asked for a captcha"
                        continue
                    own = _own_picture(context, page, url, site_wide)
                    if own:
                        shown = context.new_page()
                        if _picture(shown, own):
                            page = shown
                part = out.with_suffix(".part")
                part.write_bytes(page.screenshot(type="jpeg", quality=80))
                part.rename(out)
                yield url, "made"
            except Error as e:
                yield url, e.message.splitlines()[0][:120]
            finally:
                context.close()
        browser.close()


def make_soon(url):
    """After someone adds or changes a link: make its picture without holding up the page."""
    if settings.THUMBS_ON_ADD and not path_for(url).exists():
        subprocess.Popen([sys.executable, str(settings.BASE_DIR / "manage.py"), "thumbs", url],
                         stdin=subprocess.DEVNULL, start_new_session=True)
