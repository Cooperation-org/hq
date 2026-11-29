// HQ web components. Vanilla custom elements: no framework, no build step, no shadow DOM.
// Styled by the host page (classes hq-*, and --theme-* custom properties).
//
//   <hq-statements data-up="<HQ URL>" data-org="<slug>">  mission, vision, values... by name
//   <hq-principles data-up="<HQ URL>" data-org="<slug>">  one row per principle
//   <hq-goals      data-up="<HQ URL>" data-org="<slug>">  long-term goals, short-term under them,
//                                                         each measure as count / target unit
//
// Every member reads all of it. Whoever may edit a row edits it in place; it saves when the
// field loses focus. A card with nothing in it hides, unless the viewer can add to it.

(function () {
  'use strict';

  var SLUG = 'hq';
  var KIT = new URL('kit.js', document.currentScript.src).href;
  var cache = {};

  function loadKit() {
    return new Promise(function (resolve, reject) {
      var script = document.createElement('script');
      script.src = KIT;
      script.onload = function () { resolve(window.embedKits[KIT](SLUG)); };
      script.onerror = reject;
      document.head.appendChild(script);
    });
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  // One request per org per page, shared by the three cards.
  function hq(kit, host, fresh) {
    var key = host.dataset.up + '|' + host.dataset.org;
    if (fresh || !cache[key]) cache[key] = kit.getJSON(host, '/api/orgs/' + encodeURIComponent(host.dataset.org) + '/');
    return cache[key];
  }

  function base(host) { return '/api/orgs/' + encodeURIComponent(host.dataset.org) + '/'; }

  // A field that is the control: text for readers, an input for editors, saved on blur.
  function field(kit, host, kind, row, name, editable, multiline) {
    if (!editable) return el(multiline ? 'p' : 'span', 'hq-' + name, row[name]);
    var input = el(multiline ? 'textarea' : 'input', 'hq-' + name);
    input.value = row[name] || '';
    input.setAttribute('aria-label', name);
    var saved = input.value;
    input.addEventListener('blur', function () {
      if (input.value === saved) return;
      var body = {};
      body[name] = input.value;
      kit.send(host, 'PATCH', base(host) + kind + '/' + row.id + '/', body).then(function () {
        saved = input.value;
        input.classList.remove('hq-unsaved');
      }, function () { input.classList.add('hq-unsaved'); });
    });
    return input;
  }

  function adder(kit, host, kind, label, make) {
    var form = el('form', 'hq-add');
    var input = el('input');
    input.placeholder = label;
    input.setAttribute('aria-label', label);
    form.appendChild(input);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!input.value.trim()) return;
      kit.post(host, base(host) + kind + '/', make(input.value.trim())).then(function () {
        kit.changed(kind);
      });
    });
    return form;
  }

  function show(host, parts) {
    if (!parts.length) { host.replaceChildren(); host.hidden = true; return; }
    host.replaceChildren.apply(host, parts);
    host.hidden = false;
  }

  function renderStatements(kit, host, data) {
    var rows = data.statements || [];
    var parts = rows.map(function (s) {
      var item = el('section', 'hq-statement');
      item.appendChild(el('h3', 'hq-name', s.name));
      if (s.pointer) {
        var a = el('a', 'hq-pointer', s.pointer);
        if (/^https?:/.test(s.pointer)) a.href = s.pointer;
        item.appendChild(a);
      } else {
        item.appendChild(field(kit, host, 'statements', s, 'text', data.edits_org, true));
      }
      if (s.period) item.appendChild(el('span', 'hq-period', s.period));
      return item;
    });
    if (data.edits_org) {
      parts.push(adder(kit, host, 'statements', 'name, then the words: "mission: …"', function (v) {
        var at = v.indexOf(':');
        return at > 0 ? { name: v.slice(0, at).trim(), text: v.slice(at + 1).trim() } : { name: v, text: v };
      }));
    }
    show(host, parts);
  }

  function renderPrinciples(kit, host, data) {
    var list = el('ol', 'hq-principles');
    (data.principles || []).forEach(function (p) {
      var li = el('li');
      li.id = 'principle-' + p.id;
      li.appendChild(field(kit, host, 'principles', p, 'text', data.edits_org, false));
      if (p.period) li.appendChild(el('span', 'hq-period', p.period));
      list.appendChild(li);
    });
    var parts = list.children.length ? [list] : [];
    if (data.edits_org) parts.push(adder(kit, host, 'principles', 'a principle', function (v) { return { text: v }; }));
    show(host, parts);
  }

  function measureLine(m) {
    var count = m.latest ? m.latest.value : m.last_count;
    if (count == null) return m.name + (m.target != null ? ': target ' + Number(m.target) + ' ' + m.unit : '');
    return m.name + ': ' + Number(count) + (m.target != null ? ' / ' + Number(m.target) : '') + ' ' + m.unit;
  }

  function renderGoals(kit, host, data) {
    var goals = data.goals || [];
    var byParent = {};
    goals.forEach(function (g) { (byParent[g.parent || 'top'] = byParent[g.parent || 'top'] || []).push(g); });
    function editable(g) { return data.edits_org || g.holder === data.me; }
    function tree(parentKey) {
      var list = el('ul', 'hq-goals');
      (byParent[parentKey] || []).forEach(function (g) {
        var li = el('li', 'hq-goal hq-' + g.horizon + ' hq-' + g.status);
        li.id = 'goal-' + g.id;
        li.appendChild(field(kit, host, 'goals', g, 'title', editable(g), false));
        if (g.period) li.appendChild(el('span', 'hq-period', g.period));
        if (g.status !== 'open') li.appendChild(el('span', 'hq-status', g.status));
        g.measures.forEach(function (m) { li.appendChild(el('div', 'hq-measure', measureLine(m))); });
        g.links.forEach(function (l) {
          var a = el('a', 'hq-link', l.rel);
          if (/^https?:/.test(l.url)) a.href = l.url;
          a.title = l.url;
          li.appendChild(a);
        });
        var kids = tree(g.id);
        if (kids.children.length) li.appendChild(kids);
        list.appendChild(li);
      });
      return list;
    }
    var top = tree('top');
    var parts = top.children.length ? [top] : [];
    parts.push(adder(kit, host, 'goals', data.edits_org ? 'a goal for the org' : 'a goal of your own', function (v) {
      return { title: v, horizon: 'short' };
    }));
    show(host, parts);
  }

  function define(kit, tag, render) {
    if (customElements.get(tag)) return;
    customElements.define(tag, class extends HTMLElement {
      connectedCallback() {
        var host = this;
        host.load = function (fresh) {
          hq(kit, host, fresh).then(function (data) { render(kit, host, data); }, function () { kit.hide(host); });
        };
        host.load(false);
        document.addEventListener(SLUG + ':changed', function () { host.load(true); });
      }
    });
  }

  loadKit().then(function (kit) {
    define(kit, 'hq-statements', renderStatements);
    define(kit, 'hq-principles', renderPrinciples);
    define(kit, 'hq-goals', renderGoals);
  }, function () {
    document.querySelectorAll('hq-statements, hq-principles, hq-goals').forEach(function (card) { card.hidden = true; });
  });
})();
