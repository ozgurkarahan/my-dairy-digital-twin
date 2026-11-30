/* The new 3D dairy: the page elements every scene shares (style in dairy.css). Classic script, sets
   window.DAIRY.cards. Needs THREE only for the two functions that place an element on a 3D point.

   One card at a time (plan 4.4): cards.card({...}) replaces the card that is shown.
     cards.card({ kicker: 'Pasteuriser · PAST-2',      small capitals: what and the machine's id
                  value: '18,420', unit: 'L',          the key figure, 52 px at 1080 lines
                  sub: 'Make lot M2665-55',            one line under it (optional)
                  rows: [['Lowest', '72.4 °C'], ...],  label and value pairs (optional)
                  pass: true | false | 'awaited',      the PASS badge beside the figure (optional)
                  record: 'PAST/M2665-55', time: '2026-09-20T05:10',   the record's id and time
                  source: 'records' | 'calculated' | 'drawn',          default 'records'
                  note: 'counted between the recorded start and end',  small last line (optional)
                  tone: 'amber' | 'red' | 'plain',     default amber (the followed batch)
                  side: 'left' | 'right', low: true,   where the card sits (default top left)
                  anchor: [x, y, z] })                 the 3D point the thin line goes to (optional)
   Every text is set with textContent: values from the records are never read as HTML.
   After a camera move call cards.update(camera, canvas): it redraws the thin line and moves the panels
   and counters that were given a 3D point. */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {});
  var NS = 'http://www.w3.org/2000/svg';
  var STANDING = 'Synthetic records. Movement and the amber line are drawn; figures on cards are read from the records at the time shown.';
  var SOURCE = { records: 'From the records', calculated: 'Calculated from the records', drawn: 'Drawn, no record' };
  var layer = null, svg = null, current = null, placed = [];

  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }
  function root() {
    if (layer && layer.isConnected) return layer;
    layer = el('div', 'dairy-layer'); document.body.appendChild(layer);
    svg = document.createElementNS(NS, 'svg'); svg.setAttribute('class', 'dairy-anchor');
    svg.appendChild(document.createElementNS(NS, 'line')); svg.appendChild(document.createElementNS(NS, 'circle'));
    svg.style.display = 'none'; layer.appendChild(svg);
    return layer;
  }
  /* minute text of the records, '2026-11-01T06:05', as '1 Nov 2026, 06:05' */
  function when(t) {
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(t || ''));
    if (!m) return String(t || '');
    return (+m[3]) + ' ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+m[2] - 1] + ' ' + m[1] + ', ' + m[4] + ':' + m[5];
  }
  /* whole numbers with a thin space-free comma: 32760 -> '32,760' */
  function num(n) { return n == null || n === '' || isNaN(n) ? '' : Number(n).toLocaleString('en-GB'); }

  function badge(pass) {
    if (pass === true) return el('span', 'dairy-pass', 'PASS');
    if (pass === false) return el('span', 'dairy-pass is-fail', 'FAIL');
    if (pass === 'awaited') return el('span', 'dairy-pass is-awaited', 'RESULT AWAITED');
    return null;
  }

  function card(o) {
    o = o || {}; root(); clearCard();
    var c = el('div', 'dairy-card' + (o.tone === 'red' ? ' is-red' : o.tone === 'plain' ? ' is-plain' : '') + (o.side === 'right' ? ' is-right' : '') + (o.low ? ' is-low' : ''));
    if (o.kicker) c.appendChild(el('div', 'k', o.kicker));
    var v = el('div', 'v', o.value == null ? '' : o.value);
    if (o.unit) v.appendChild(el('small', '', o.unit));
    var b = badge(o.pass); if (b) v.appendChild(b);
    c.appendChild(v);
    if (o.sub) c.appendChild(el('div', 's', o.sub));
    if (o.rows && o.rows.length) { var dl = el('dl', 'rows'); o.rows.forEach(function (r) { dl.appendChild(el('dt', '', r[0])); dl.appendChild(el('dd', '', r[1])); }); c.appendChild(dl); }
    if (o.record || o.time) c.appendChild(el('div', 'r', [o.record ? 'Record ' + o.record : '', o.time ? when(o.time) : ''].filter(Boolean).join(' · ')));
    var src = o.source || 'records';
    c.appendChild(el('div', 'f' + (src === 'calculated' ? ' is-calculated' : src === 'drawn' ? ' is-drawn' : ''), SOURCE[src] || SOURCE.records));
    if (o.note) c.appendChild(el('div', 'n', o.note));
    layer.appendChild(c);
    svg.setAttribute('class', 'dairy-anchor' + (o.tone === 'red' ? ' is-red' : o.tone === 'plain' ? ' is-plain' : ''));
    current = { el: c, anchor: o.anchor || null, side: o.side === 'right' ? 'right' : 'left', low: !!o.low };
    svg.style.display = 'none';
    return c;
  }
  function clearCard() { if (current) { current.el.remove(); current = null; } if (svg) svg.style.display = 'none'; }

  /* a 3D point as page pixels: { x, y, visible } (visible false behind the camera or off the picture) */
  function project(point, camera, canvas) {
    var T = window.THREE; camera.updateMatrixWorld();   // also brings the camera's inverse matrix up to date
    var v = new T.Vector3(point[0], point[1], point[2]).project(camera);
    var r = canvas.getBoundingClientRect();
    return { x: r.left + (v.x + 1) / 2 * r.width, y: r.top + (1 - v.y) / 2 * r.height, visible: v.z > -1 && v.z < 1 && Math.abs(v.x) <= 1.02 && Math.abs(v.y) <= 1.02 };
  }

  /* a station's small panel: cards.panel({ title, value, unit, sub, none: 'not recorded', tone, point: [x, y, z] })
     returns { el, set(fields), flash(), remove() }. flash() once when a record arrives. */
  function panel(o) {
    root();
    var p = el('div', 'dairy-panel'), t = el('div', 't'), v = el('div', 'v'), s = el('div', 's');
    p.appendChild(t); p.appendChild(v); p.appendChild(s); layer.appendChild(p);
    var item = { el: p, point: null,
      set: function (f) {
        f = f || {};
        if ('title' in f) t.textContent = f.title || '';
        if ('value' in f || 'unit' in f) { v.textContent = f.value == null ? '' : String(f.value); if (f.unit) v.appendChild(el('small', '', f.unit)); v.style.display = f.value == null || f.value === '' ? 'none' : ''; }
        if ('sub' in f || 'none' in f) { s.textContent = f.none || f.sub || ''; s.className = 's' + (f.none ? ' is-none' : ''); }
        if ('tone' in f) p.className = 'dairy-panel' + (f.tone === 'amber' ? ' is-amber' : f.tone === 'red' ? ' is-red' : '');
        if ('point' in f) item.point = f.point;
        return item;
      },
      flash: function () { p.classList.remove('flash'); void p.offsetWidth; p.classList.add('flash'); return item; },
      remove: function () { p.remove(); placed = placed.filter(function (x) { return x !== item; }); } };
    item.set(o); placed.push(item);
    return item;
  }

  /* the counter at the end of a cold-store aisle: cards.counter({ aisle: 'B', count: 12, tone: 'amber' | 'red', point })
     returns { el, set(count, tone), remove() }. A count of 0 is shown pale. */
  function counter(o) {
    root();
    var c = el('div', 'dairy-count'), a = el('div', 'a', 'AISLE ' + o.aisle), n = el('div', 'c');
    c.appendChild(a); c.appendChild(n); layer.appendChild(c);
    var item = { el: c, point: o.point || null,
      set: function (count, tone) { n.textContent = String(count); c.className = 'dairy-count' + (count > 0 && tone === 'red' ? ' is-red' : count > 0 && tone === 'amber' ? ' is-amber' : ''); return item; },
      remove: function () { c.remove(); placed = placed.filter(function (x) { return x !== item; }); } };
    item.set(o.count || 0, o.tone); placed.push(item);
    return item;
  }

  /* the headline: cards.headline(30, 'pallets of lot L263053A') or cards.headline(null) to remove; tone 'red' for the alarm */
  var head = null;
  function headline(count, text, tone) {
    root(); if (head) { head.remove(); head = null; }
    if (count == null && !text) return null;
    head = el('div', 'dairy-headline' + (tone === 'red' ? ' is-red' : ''));
    if (count != null) { head.appendChild(el('b', '', count)); head.appendChild(document.createTextNode(' ')); }
    head.appendChild(document.createTextNode(text || '')); layer.appendChild(head);
    return head;
  }

  /* the one standing line; call once per page */
  var standingEl = null;
  function standing() { root(); if (!standingEl) { standingEl = el('div', 'dairy-standing', STANDING); layer.appendChild(standingEl); } return standingEl; }

  /* after the camera moved, or the window changed */
  function update(camera, canvas) {
    if (current && current.anchor) {
      var p = project(current.anchor, camera, canvas), r = current.el.getBoundingClientRect();
      if (p.visible) {
        var x1 = Math.min(Math.max(p.x, r.left + 30), r.right - 30), y1 = p.y > r.bottom ? r.bottom : p.y < r.top ? r.top : (r.top + r.bottom) / 2;
        if (y1 !== r.bottom && y1 !== r.top) x1 = p.x > r.right ? r.right : r.left;
        var line = svg.firstChild, dot = svg.lastChild, u = window.innerHeight / 1080;
        line.setAttribute('x1', x1); line.setAttribute('y1', y1); line.setAttribute('x2', p.x); line.setAttribute('y2', p.y);
        dot.setAttribute('cx', p.x); dot.setAttribute('cy', p.y); dot.setAttribute('r', 6 * u);
        svg.style.display = '';
      } else svg.style.display = 'none';
    }
    placed.forEach(function (it) {
      if (!it.point) return;
      var q = project(it.point, camera, canvas);
      it.el.style.display = q.visible ? '' : 'none'; it.el.style.left = q.x + 'px'; it.el.style.top = q.y + 'px';
    });
    after.forEach(function (fn) { try { fn(camera, canvas); } catch (e) { console.error(e); } });
  }
  /* cards.onUpdate(fn): fn(camera, canvas) runs at the end of every cards.update (the live page's station panels lay
     themselves out there, so that a page that calls update after a camera move moves them too) */
  var after = [];
  function onUpdate(fn) { if (typeof fn === 'function' && after.indexOf(fn) < 0) after.push(fn); return fn; }
  function clear() { clearCard(); placed.slice().forEach(function (it) { it.remove(); }); headline(null); }

  D.cards = { card: card, clearCard: clearCard, panel: panel, counter: counter, headline: headline, standing: standing, update: update, project: project, onUpdate: onUpdate,
    clear: clear, when: when, num: num, STANDING: STANDING, SOURCE: SOURCE };
})();
