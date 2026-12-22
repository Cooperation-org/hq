// HQ web components. Vanilla custom elements: no framework, no build step, no shadow DOM.
// Styled by the host page (classes hq-*, and --theme-* custom properties).
//
//   <hq-statements data-up="<HQ URL>" data-org="<slug>">  mission, vision, values... by name
//   <hq-principles data-up="<HQ URL>" data-org="<slug>">  one row per principle
//   <hq-goals      data-up="<HQ URL>" data-org="<slug>">  long-term goals, short-term under them,
//                                                         each measure as count / target unit
//   <hq-materials  data-up data-org [data-groups="Decks,Press"]>  decks, talks, articles by URL,
//                                                         in the org's groups; members add and edit
//   <hq-page       data-up data-org>                     the org's blocks in order, its pages as
//                                                         tabs; admins and stewards arrange them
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

  function wanted(host, attr) {
    var raw = (host.dataset[attr] || '').trim();
    return raw ? raw.split(',').map(function (x) { return x.trim(); }).filter(Boolean) : null;
  }

  function renderStatements(kit, host, data) {
    var names = wanted(host, 'names');
    var rows = (data.statements || []).filter(function (s) { return !names || names.indexOf(s.name) >= 0; });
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

  // ---- Materials: decks, talks, articles, demos, by URL, in the org's own groups ----

  function option(value, text, selected) {
    var o = el('option', null, text);
    o.value = value;
    if (selected) o.selected = true;
    return o;
  }

  // Each material whose later version is also listed is shown under that later one.
  function currentAndEarlier(rows) {
    var byId = {};
    rows.forEach(function (r) { byId[r.id] = r; });
    var replaced = {};
    rows.forEach(function (r) { if (r.supersedes && byId[r.supersedes]) replaced[r.supersedes] = true; });
    return rows.filter(function (r) { return !replaced[r.id]; }).map(function (r) {
      var earlier = [];
      var seen = {};
      var at = r.supersedes && byId[r.supersedes];
      while (at && !seen[at.id]) { seen[at.id] = true; earlier.push(at); at = at.supersedes && byId[at.supersedes]; }
      return { row: r, earlier: earlier };
    });
  }

  function materialForm(kit, host, data, group, row) {
    var form = el('form', 'hq-material-form');
    var groups = [];
    data.materials.forEach(function (m) { if (groups.indexOf(m.group) < 0) groups.push(m.group); });
    var listId = 'hq-groups-' + Math.random().toString(36).slice(2);
    var dl = el('datalist');
    dl.id = listId;
    groups.forEach(function (g) { dl.appendChild(option(g, g)); });
    form.appendChild(dl);

    function line(label, input) {
      var wrap = el('label', 'hq-field');
      wrap.appendChild(el('span', null, label));
      wrap.appendChild(input);
      form.appendChild(wrap);
      return input;
    }
    function text(name, label, type) {
      var i = el('input');
      i.name = name;
      i.type = type || 'text';
      i.value = row ? (row[name] || '') : '';
      return line(label, i);
    }
    var url = text('url', 'Link', 'url');
    url.required = true;
    url.placeholder = 'https://';
    var title = text('title', 'Title');
    title.required = true;
    text('on', 'Date', 'date');
    text('via', 'Where (publisher, show, venue)');
    var g = text('group', 'Group');
    g.required = true;
    g.setAttribute('list', listId);
    if (!row && group) g.value = group;

    var sup = el('select');
    sup.name = 'supersedes';
    sup.appendChild(option('', 'none'));
    data.materials.forEach(function (m) {
      if (row && m.id === row.id) return;
      var label = m.title + (m.on ? ', ' + m.on : '');
      sup.appendChild(option(String(m.id), label, !!row && row.supersedes === m.id));
    });
    line('New version of', sup);

    var vis = el('select');
    vis.name = 'visibility';
    vis.appendChild(option('members', 'Members', !row || row.visibility === 'members'));
    vis.appendChild(option('link', 'Members, and anyone with the share link', row && row.visibility === 'link'));
    line('Who can see', vis);

    var note = el('p', 'hq-form-note');
    form.appendChild(note);

    function body() {
      var b = {};
      Array.prototype.forEach.call(form.elements, function (i) {
        if (!i.name) return;
        b[i.name] = i.value.trim();
      });
      b.on = b.on || null;
      b.supersedes = b.supersedes ? Number(b.supersedes) : null;
      return b;
    }

    if (row) {
      // Editing: every field saves when it changes.
      Array.prototype.forEach.call(form.elements, function (i) {
        if (!i.name) return;
        i.addEventListener('change', function () {
          if (i.required && !i.value.trim()) return;
          var b = {};
          b[i.name] = body()[i.name];
          kit.send(host, 'PATCH', base(host) + 'materials/' + row.id + '/', b).then(function () {
            // The form stays open while editing; the list redraws on Done.
            note.textContent = 'Saved';
            i.classList.remove('hq-unsaved');
          }, function () { i.classList.add('hq-unsaved'); note.textContent = 'Not saved: check the link starts with https://'; });
        });
      });
      var actions = el('div', 'hq-actions');
      var del = el('button', 'hq-quiet', 'Remove');
      del.type = 'button';
      del.addEventListener('click', function () {
        if (!confirm('Remove "' + row.title + '" from this page? The file it links to is not touched.')) return;
        kit.send(host, 'DELETE', base(host) + 'materials/' + row.id + '/', null).then(function () { kit.changed('materials', row.id); });
      });
      var done = el('button', null, 'Done');
      done.type = 'button';
      done.addEventListener('click', function () { kit.changed('materials', row.id); });
      actions.appendChild(del);
      actions.appendChild(done);
      form.appendChild(actions);
    } else {
      var add = el('div', 'hq-actions');
      var cancel = el('button', 'hq-quiet', 'Cancel');
      cancel.type = 'button';
      cancel.addEventListener('click', function () { form.remove(); });
      var go = el('button', null, 'Add');
      go.type = 'submit';
      add.appendChild(cancel);
      add.appendChild(go);
      form.appendChild(add);
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        kit.post(host, base(host) + 'materials/', body()).then(function () { kit.changed('materials'); },
          function () { note.textContent = 'Not added: check the link starts with https://'; });
      });
    }
    return form;
  }

  function renderMaterials(kit, host, data) {
    var only = wanted(host, 'groups');
    var rows = (data.materials || []).filter(function (m) { return !only || only.indexOf(m.group) >= 0; });
    var order = only ? only.slice() : [];
    rows.forEach(function (m) { if (order.indexOf(m.group) < 0) order.push(m.group); });
    var member = !!data.role;
    var parts = [];
    order.forEach(function (group) {
      var inGroup = rows.filter(function (m) { return m.group === group; });
      if (!inGroup.length && !member) return;
      var sec = el('section', 'hq-group');
      sec.dataset.group = group;
      var head = el('h3', 'hq-group-name', group);
      sec.appendChild(head);
      var list = el('ul', 'hq-materials');
      currentAndEarlier(inGroup).forEach(function (c) {
        var m = c.row;
        var li = el('li', 'hq-material');
        li.id = 'material-' + m.id;
        if (m.thumb) {
          var pic = el('a', 'hq-thumb');
          pic.href = m.url;
          pic.target = '_blank';
          pic.rel = 'noopener';
          pic.tabIndex = -1;
          pic.setAttribute('aria-hidden', 'true');
          var img = el('img');
          img.src = (host.dataset.up || '').replace(/\/$/, '') + m.thumb;
          img.alt = '';
          img.loading = 'lazy';
          img.addEventListener('error', function () { pic.remove(); });
          pic.appendChild(img);
          li.appendChild(pic);
        }
        var main = el('div', 'hq-material-main');
        var a = el('a', 'hq-title', m.title);
        a.href = m.url;
        a.target = '_blank';
        a.rel = 'noopener';
        main.appendChild(a);
        if (m.via) main.appendChild(el('span', 'hq-via', m.via));
        li.appendChild(main);
        if (m.on) li.appendChild(el('span', 'hq-date', m.on));
        if (m.visibility === 'link') li.appendChild(el('span', 'hq-shared', 'shared'));
        if (member) {
          var edit = el('button', 'hq-quiet hq-edit', 'Edit');
          edit.type = 'button';
          edit.setAttribute('aria-label', 'Edit ' + m.title);
          edit.addEventListener('click', function () { li.classList.add('hq-editing'); li.replaceChildren(materialForm(kit, host, data, group, m)); });
          li.appendChild(edit);
        }
        if (c.earlier.length) {
          var older = el('div', 'hq-earlier');
          older.appendChild(el('span', null, 'Earlier: '));
          c.earlier.forEach(function (e, n) {
            if (n) older.appendChild(document.createTextNode(' · '));
            var ea = el('a', null, e.title + (e.on ? ' ' + e.on : ''));
            ea.href = e.url;
            ea.target = '_blank';
            ea.rel = 'noopener';
            older.appendChild(ea);
          });
          li.appendChild(older);
        }
        list.appendChild(li);
      });
      sec.appendChild(list);
      if (member) {
        var plus = el('button', 'hq-add-btn', '+ Add');
        plus.type = 'button';
        plus.setAttribute('aria-label', 'Add to ' + group);
        plus.addEventListener('click', function () { sec.appendChild(materialForm(kit, host, data, group, null)); });
        head.appendChild(plus);
      }
      parts.push(sec);
    });
    if (member && !only) {
      var newGroup = el('button', 'hq-add-btn hq-new-group', '+ Add material in a new group');
      newGroup.type = 'button';
      newGroup.addEventListener('click', function () { host.appendChild(materialForm(kit, host, data, '', null)); });
      parts.push(newGroup);
    }
    show(host, parts);
  }

  // ---- The page: the org's blocks in order, and arranging them ----

  var KIND_LABEL = { statements: 'Statements', principles: 'Principles', goals: 'Goals', materials: 'Materials' };
  var KIND_TAG = { statements: 'hq-statements', principles: 'hq-principles', goals: 'hq-goals', materials: 'hq-materials' };
  var DEFAULT_BLOCKS = ['statements', 'principles', 'goals', 'materials'];

  // Pages in the order they were made: by each page's first block.
  function pagesOf(blocks) {
    var first = {};
    blocks.forEach(function (b, n) {
      var key = b.id == null ? n : b.id;
      if (!(b.page in first) || key < first[b.page]) first[b.page] = key;
    });
    return Object.keys(first).sort(function (a, b) { return first[a] - first[b]; });
  }

  // The sections a page shows, to jump between: the groups of its materials blocks.
  function sectionsOf(data, onPage) {
    var names = [];
    onPage.forEach(function (b) {
      if (!b.shown || b.kind !== 'materials') return;
      var only = (b.config || {}).groups;
      var here = only && only.length ? only : (data.materials || []).map(function (m) { return m.group; });
      here.forEach(function (g) { if (names.indexOf(g) < 0) names.push(g); });
    });
    return names;
  }

  // Two sliders: the usual sign for "arrange this view".
  function slidersIcon() {
    var NS = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 20 20');
    svg.setAttribute('width', '18');
    svg.setAttribute('height', '18');
    svg.setAttribute('aria-hidden', 'true');
    var p = document.createElementNS(NS, 'path');
    p.setAttribute('d', 'M2 6h7M15 6h3M2 14h3M11 14h7M12 3.5a2.5 2.5 0 1 1 0 5a2.5 2.5 0 1 1 0-5M8 11.5a2.5 2.5 0 1 1 0 5a2.5 2.5 0 1 1 0-5');
    p.setAttribute('fill', 'none');
    p.setAttribute('stroke', 'currentColor');
    p.setAttribute('stroke-width', '1.6');
    p.setAttribute('stroke-linecap', 'round');
    svg.appendChild(p);
    return svg;
  }

  function blockConfigText(b) {
    var c = b.config || {};
    return (c.groups || c.names || []).join(', ');
  }

  function renderPage(kit, host, data) {
    var blocks = data.blocks || [];
    var saved = blocks.length > 0;
    if (!saved) blocks = DEFAULT_BLOCKS.map(function (k, n) { return { id: null, page: 'HQ', kind: k, title: '', config: {}, position: n, shown: true }; });
    var pages = pagesOf(blocks);
    var current = decodeURIComponent(location.hash.slice(1)) || pages[0];
    if (pages.indexOf(current) < 0) current = pages[0];
    var arranging = host.dataset.arranging === '1' && data.edits_org;

    var bar = el('nav', 'hq-pages');
    if (pages.length > 1) pages.forEach(function (p) {
      var a = el('a', p === current ? 'hq-page-tab hq-current' : 'hq-page-tab', p);
      a.href = '#' + encodeURIComponent(p);
      if (p === current) a.setAttribute('aria-current', 'page');
      bar.appendChild(a);
    });
    var onPage = blocks.filter(function (b) { return b.page === current; });
    var sections = sectionsOf(data, onPage);
    if (sections.length > 1) sections.forEach(function (g) {
      var jump = el('button', 'hq-jump', g);
      jump.type = 'button';
      jump.addEventListener('click', function () {
        var sec = Array.prototype.find.call(host.querySelectorAll('.hq-group'), function (s) { return s.dataset.group === g; });
        if (sec) sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
      bar.appendChild(jump);
    });
    // Nothing to put on the line: it takes no line, and the icon sits in the corner.
    if (!bar.children.length) bar.classList.add('hq-bare');
    if (data.edits_org) {
      var toggle = el('button', arranging ? 'hq-arrange hq-on' : 'hq-arrange', arranging ? 'Done' : null);
      toggle.type = 'button';
      if (!arranging) {
        toggle.title = 'Arrange';
        toggle.setAttribute('aria-label', 'Arrange');
        toggle.appendChild(slidersIcon());
      }
      toggle.addEventListener('click', function () {
        host.dataset.arranging = arranging ? '0' : '1';
        renderPage(kit, host, data);
      });
      bar.appendChild(toggle);
    }

    var view = el('div', 'hq-blocks');
    onPage.forEach(function (b) {
      if (!b.shown) return;
      var card = el('section', 'hq-block hq-block-' + b.kind);
      if (b.title) card.appendChild(el('h2', 'hq-block-title', b.title));
      var inner = document.createElement(KIND_TAG[b.kind]);
      inner.dataset.up = host.dataset.up;
      inner.dataset.org = host.dataset.org;
      var c = b.config || {};
      if (c.groups && c.groups.length) inner.dataset.groups = c.groups.join(',');
      if (c.names && c.names.length) inner.dataset.names = c.names.join(',');
      card.appendChild(inner);
      // A block whose component has nothing to show hides with it.
      new MutationObserver(function () { card.hidden = inner.hidden; }).observe(inner, { attributes: true, attributeFilter: ['hidden'] });
      view.appendChild(card);
    });

    var parts = bar.children.length ? [bar] : [];
    if (arranging) {
      var wrap = el('div', 'hq-arranging');
      wrap.appendChild(arranger(kit, host, data, blocks, saved, current));
      wrap.appendChild(view);
      parts.push(wrap);
    } else {
      parts.push(view);
    }
    host.replaceChildren.apply(host, parts);
    host.hidden = false;
  }

  // Saving defaults first: an org that never arranged sees the default blocks, which become
  // its own rows the first time someone arranges.
  function ensureSaved(kit, host, blocks, saved) {
    if (saved) return Promise.resolve(blocks);
    return blocks.reduce(function (p, b) {
      return p.then(function (out) {
        return kit.post(host, base(host) + 'blocks/', { page: b.page, kind: b.kind, title: b.title, config: b.config, position: b.position, shown: b.shown })
          .then(function (row) { out.push(row); return out; });
      });
    }, Promise.resolve([]));
  }

  function arranger(kit, host, data, blocks, saved, current) {
    var box = el('aside', 'hq-arranger');
    box.appendChild(el('h2', null, 'Blocks on ' + current));
    var list = el('ol', 'hq-block-list');
    var onPage = blocks.filter(function (b) { return b.page === current; });

    function refresh() { kit.changed('blocks'); }
    function withSaved(fn) {
      return function () {
        var args = arguments;
        ensureSaved(kit, host, blocks, saved).then(function (rows) {
          var map = {};
          // Same order as the unsaved defaults, so index n maps to row n.
          if (!saved) blocks.forEach(function (b, n) { map[n] = rows[n]; });
          fn.apply(null, [rows, map].concat(Array.prototype.slice.call(args)));
        });
      };
    }

    onPage.forEach(function (b, n) {
      var li = el('li', b.shown ? 'hq-block-row' : 'hq-block-row hq-off');
      var idx = blocks.indexOf(b);
      function rowOf(rows, map) { return saved ? b : map[idx]; }

      var shown = el('input');
      shown.type = 'checkbox';
      shown.checked = b.shown;
      shown.setAttribute('aria-label', 'Show ' + (b.title || KIND_LABEL[b.kind]));
      shown.addEventListener('change', withSaved(function (rows, map) {
        kit.send(host, 'PATCH', base(host) + 'blocks/' + rowOf(rows, map).id + '/', { shown: shown.checked }).then(refresh);
      }));
      li.appendChild(shown);

      var name = el('div', 'hq-block-name');
      name.appendChild(el('span', 'hq-kind', KIND_LABEL[b.kind]));
      var title = el('input', 'hq-block-title-input');
      title.value = b.title || '';
      title.placeholder = 'Heading (optional)';
      title.setAttribute('aria-label', 'Heading');
      title.addEventListener('change', withSaved(function (rows, map) {
        kit.send(host, 'PATCH', base(host) + 'blocks/' + rowOf(rows, map).id + '/', { title: title.value.trim() }).then(refresh);
      }));
      name.appendChild(title);
      if (b.kind === 'materials' || b.kind === 'statements') {
        var cfg = el('input', 'hq-block-config');
        cfg.value = blockConfigText(b);
        cfg.placeholder = b.kind === 'materials' ? 'Groups, comma separated (empty: all)' : 'Names, comma separated (empty: all)';
        cfg.setAttribute('aria-label', b.kind === 'materials' ? 'Groups' : 'Names');
        cfg.addEventListener('change', withSaved(function (rows, map) {
          var words = cfg.value.split(',').map(function (x) { return x.trim(); }).filter(Boolean);
          var conf = {};
          conf[b.kind === 'materials' ? 'groups' : 'names'] = words;
          kit.send(host, 'PATCH', base(host) + 'blocks/' + rowOf(rows, map).id + '/', { config: conf }).then(refresh);
        }));
        name.appendChild(cfg);
      }
      li.appendChild(name);

      function move(delta) {
        return withSaved(function (rows, map) {
          var ids = onPage.map(function (x) { return saved ? x.id : map[blocks.indexOf(x)].id; });
          var to = n + delta;
          if (to < 0 || to >= ids.length) return;
          var t = ids[n]; ids[n] = ids[to]; ids[to] = t;
          kit.post(host, base(host) + 'order/', { kind: 'blocks', ids: ids }).then(refresh);
        });
      }
      var up = el('button', 'hq-quiet', '↑');
      up.type = 'button';
      up.disabled = n === 0;
      up.setAttribute('aria-label', 'Move up');
      up.addEventListener('click', move(-1));
      var down = el('button', 'hq-quiet', '↓');
      down.type = 'button';
      down.disabled = n === onPage.length - 1;
      down.setAttribute('aria-label', 'Move down');
      down.addEventListener('click', move(1));
      var del = el('button', 'hq-quiet', 'Remove');
      del.type = 'button';
      del.addEventListener('click', withSaved(function (rows, map) {
        kit.send(host, 'DELETE', base(host) + 'blocks/' + rowOf(rows, map).id + '/', null).then(refresh);
      }));
      li.appendChild(up);
      li.appendChild(down);
      li.appendChild(del);
      list.appendChild(li);
    });
    box.appendChild(list);

    var add = el('form', 'hq-add-block');
    var kind = el('select');
    kind.setAttribute('aria-label', 'Kind of block');
    Object.keys(KIND_LABEL).forEach(function (k) { kind.appendChild(option(k, KIND_LABEL[k])); });
    var head = el('input');
    head.placeholder = 'Heading (optional)';
    head.setAttribute('aria-label', 'Heading of the new block');
    var go = el('button', null, 'Add block');
    go.type = 'submit';
    add.appendChild(kind);
    add.appendChild(head);
    add.appendChild(go);
    add.addEventListener('submit', function (e) {
      e.preventDefault();
      ensureSaved(kit, host, blocks, saved).then(function () {
        return kit.post(host, base(host) + 'blocks/', { page: current, kind: kind.value, title: head.value.trim(), config: {}, position: onPage.length, shown: true });
      }).then(refresh);
    });
    box.appendChild(add);

    var newPage = el('form', 'hq-add-page');
    var pname = el('input');
    pname.placeholder = 'New page name (e.g. Partners)';
    pname.setAttribute('aria-label', 'New page name');
    var pgo = el('button', null, 'Add page');
    pgo.type = 'submit';
    newPage.appendChild(pname);
    newPage.appendChild(pgo);
    newPage.addEventListener('submit', function (e) {
      e.preventDefault();
      var name = pname.value.trim();
      if (!name) return;
      ensureSaved(kit, host, blocks, saved).then(function () {
        return kit.post(host, base(host) + 'blocks/', { page: name, kind: 'materials', title: '', config: {}, position: 0, shown: true });
      }).then(function () { location.hash = encodeURIComponent(name); refresh(); });
    });
    box.appendChild(newPage);

    var curName = el('form', 'hq-rename-page');
    var rn = el('input');
    rn.value = current;
    rn.setAttribute('aria-label', 'This page\'s name');
    rn.addEventListener('change', withSaved(function (rows, map) {
      var name = rn.value.trim();
      if (!name || name === current) return;
      var targets = saved ? onPage : onPage.map(function (x) { return map[blocks.indexOf(x)]; });
      Promise.all(targets.map(function (x) {
        return kit.send(host, 'PATCH', base(host) + 'blocks/' + x.id + '/', { page: name });
      })).then(function () { location.hash = encodeURIComponent(name); refresh(); });
    }));
    var rl = el('label', 'hq-field');
    rl.appendChild(el('span', null, 'This page\'s name'));
    rl.appendChild(rn);
    curName.appendChild(rl);
    box.appendChild(curName);

    if (data.share_token) {
      var share = el('p', 'hq-share');
      share.appendChild(el('span', null, 'Share page (materials marked shared): '));
      var sa = el('a', null, host.dataset.up.replace(/\/+$/, '') + '/s/' + data.share_token + '/');
      sa.href = sa.textContent;
      sa.target = '_blank';
      share.appendChild(sa);
      box.appendChild(share);
    }
    return box;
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
    define(kit, 'hq-materials', renderMaterials);
    define(kit, 'hq-page', renderPage);
    window.addEventListener('hashchange', function () {
      document.querySelectorAll('hq-page').forEach(function (p) { if (p.load) p.load(false); });
    });
  }, function () {
    document.querySelectorAll('hq-statements, hq-principles, hq-goals, hq-materials, hq-page').forEach(function (card) { card.hidden = true; });
  });
})();
