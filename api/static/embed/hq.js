// HQ web components. Vanilla custom elements: no framework, no build step, no
// shadow DOM. Style them from the host page by tag name.
//
//   <hq-items data-up="<this backend's URL>" data-limit="5">
//     The signed-in person's latest items (data-limit, default 5), one per row. Hides itself
//     when there is nothing to show.

(function () {
  'use strict';

  var SLUG = 'hq';
  var KIT = new URL('kit.js', document.currentScript.src).href;

  function loadKit() {
    return new Promise(function (resolve, reject) {
      var script = document.createElement('script');
      script.src = KIT;
      script.onload = function () { resolve(window.embedKits[KIT](SLUG)); };
      script.onerror = reject;
      document.head.appendChild(script);
    });
  }

  function defineItems(kit) {
    if (customElements.get(SLUG + '-items')) return;
    customElements.define(SLUG + '-items', class extends HTMLElement {
      connectedCallback() {
        this.path = '/api/items/?limit=' + encodeURIComponent(this.dataset.limit || '5');
        this.load();
      }

      load() {
        var host = this;
        kit.getJSON(host, host.path).then(function (items) {
          if (!Array.isArray(items) || items.length === 0) return kit.hide(host);
          var list = document.createElement('ul');
          items.forEach(function (item) {
            var row = document.createElement('li');
            row.textContent = item.title;
            list.appendChild(row);
          });
          host.replaceChildren(list);
          host.hidden = false;
        }).catch(function () { kit.hide(host); });
      }
    });
  }

  loadKit().then(defineItems, function () {
    document.querySelectorAll(SLUG + '-items').forEach(function (card) { card.hidden = true; });
  });
})();
