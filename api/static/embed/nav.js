// <site-nav>: the bar across an org's apps, mounted on HQ and on any app that loads this
// file (baobab CONTRACT.md section 6).
//
//   <script src="https://<hq>/static/embed/nav.js" defer></script>
//   <site-nav data-org="<slug>"></site-nav>
//
// Reads GET <hq>/api/nav/. The org's name, then its apps, the current one marked. Anything
// the host page puts inside the tag (a Sign out button) stays, at the right.
// If HQ does not answer, nothing shows. Vanilla JS, no shadow DOM, textContent only.
(function () {
  'use strict';
  if (window.customElements && customElements.get('site-nav')) return;
  var ORIGIN = document.currentScript ? new URL(document.currentScript.src).origin : '';
  var CSS = [
    'site-nav{display:block;background:#fff;border-bottom:1px solid #e3e6ea;font:600 14px/1.2 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}',
    'site-nav .sn-bar{display:flex;align-items:center;gap:4px;min-height:44px;padding:0 20px}',
    'site-nav .sn-places{display:flex;gap:4px;flex:0 1 auto;min-width:0;overflow-x:auto;scrollbar-width:none}',
    'site-nav .sn-places::-webkit-scrollbar{display:none}',
    'site-nav a{flex:none;padding:7px 11px;border-radius:6px;color:#4a5462;text-decoration:none;white-space:nowrap}',
    'site-nav a:hover{background:#eef1f5;color:#1d232b}',
    'site-nav a:focus-visible{outline:2px solid #2f6fdf;outline-offset:-2px}',
    'site-nav a.sn-site{margin-right:12px;padding-left:0;font-weight:700;font-size:16px;color:#1d232b}',
    'site-nav a.sn-site:hover{background:none}',
    'site-nav a[aria-current]{background:#e7effc;color:#1a4fb4}',
    'site-nav .sn-own{margin-left:auto;flex:none}',
    'site-nav .sn-own:empty{display:none}'
  ].join('\n');

  function link(place, cls) {
    var a = document.createElement('a');
    a.href = place.url;
    a.textContent = place.label;
    if (cls) a.className = cls;
    return a;
  }

  // The place this page is in: same origin, longest path that contains this page's.
  function current(tools) {
    var best = null, len = -1;
    tools.forEach(function (t) {
      try {
        var u = new URL(t.url), p = u.pathname.replace(/\/+$/, '');
        if (u.origin === location.origin && (location.pathname === p || location.pathname.indexOf(p + '/') === 0) && p.length > len) { best = t; len = p.length; }
      } catch (e) { /* a place whose address is not a URL is never current */ }
    });
    return best;
  }

  customElements.define('site-nav', class extends HTMLElement {
    connectedCallback() {
      if (this._started) return;
      this._started = true;
      if (!document.getElementById('site-nav-styles')) {
        var s = document.createElement('style');
        s.id = 'site-nav-styles';
        s.textContent = CSS;
        document.head.appendChild(s);
      }
      var self = this, up = (this.dataset.up || ORIGIN).replace(/\/$/, '');
      var org = this.dataset.org ? '?org=' + encodeURIComponent(this.dataset.org) : '';
      fetch(up + '/api/nav/' + org)
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (nav) { self.draw(nav); })
        .catch(function (e) { console.warn('site-nav: ' + e.message); });
    }

    draw(nav) {
      var bar = document.createElement('nav'), own = document.createElement('div'), here = current(nav.tools);
      bar.className = 'sn-bar';
      bar.setAttribute('aria-label', nav.site.name);
      own.className = 'sn-own';
      while (this.firstChild) own.appendChild(this.firstChild);
      bar.appendChild(link({ label: nav.site.name, url: nav.site.url }, 'sn-site'));
      var places = document.createElement('div');
      places.className = 'sn-places';
      bar.appendChild(places);
      nav.tools.forEach(function (t) {
        var a = link(t);
        if (t === here) a.setAttribute('aria-current', 'page');
        places.appendChild(a);
      });
      bar.appendChild(own);
      this.appendChild(bar);
    }
  });
})();
