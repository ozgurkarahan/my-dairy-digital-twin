/* The new 3D dairy, wave 3, task 3-0 (issue 249): the second picture layer of the live page, for the eye-level scenes.
   Classic script, sets DAIRY.stops. Uses look.js, cards.js and stop-kit.js and changes none of them.

   NOTHING HERE COMES FROM A RECORD and nothing is read: a scene is handed its machine and the journey's story.
   DRAWN: the dissolve between the model and a scene, and the darker corners of the picture at eye level (a page layer).

   A second canvas, #dairy-stop, lies over the model's canvas with its own renderer. ONE scene is loaded at a time. A
   scene is built and prepared (renderer.compileAsync, the shadow, one picture) while it is still hidden; then the layer
   dissolves in by a style transition (stops.css). The model stays as it is underneath; while a scene covers it the
   page does not draw it (DAIRY.stops.covers). The scene is drawn on change, every frame with spin=1, and whenever its
   frame(dt) says it moved something. The ONE card stays the journey's: after every picture change here its line
   follows the scene's camera (cards.update(sceneCamera, stopCanvas)); the page does not call cards.update with the
   model's camera while DAIRY.stops.current is set.

   Doors:
     DAIRY.stops.register(name, { make(env) -> Promise(handle), alone(q) -> Promise({machine, S, step, card, state}) })
     DAIRY.stops.has(name)
     DAIRY.stops.prepare(name, { machine, S }) -> Promise(handle)     builds and compiles, shows nothing (the scene before it is let go)
     DAIRY.stops.enter(name, { machine, step, S, extra, shown(handle) }) -> Promise(true when dissolved in | false: cancelled or failed)
     DAIRY.stops.leave() -> Promise (dissolved out; the scene stays loaded for a way back)
     DAIRY.stops.unload()                                             lets the loaded scene go
     DAIRY.stops.current ('pasteuriser' | null: shown or dissolving in), .covers (true: fully shown), .handle, .canvas
     DAIRY.stops.alone(name) -> Promise                               a scene's own page stop-<name>.html (canvas #c)
   The shape of env and handle: README.md, section "An eye-level scene". */
(function () {
  'use strict';
  var T = window.THREE, D = (window.DAIRY = window.DAIRY || {}), L = D.look, C = D.cards, K = D.stopKit;
  var q = new URLSearchParams(window.location.search);
  var SPIN = q.get('spin') === '1', STILL = q.get('still') === '1';
  var DISSOLVE = STILL ? 0 : 700;                                  /* milliseconds; the same figure as in stops.css */

  var defs = {}, layer = null, canvas = null, renderer = null, alone = false;
  var loaded = null;                                               /* { key, name, handle } */
  var pending = null, chain = Promise.resolve(), tok = 0, running = false, dirty = false, last = 0;
  var stops = (D.stops = { current: null, covers: false, handle: null, canvas: null, dissolve: DISSOLVE });

  stops.register = function (name, def) { if (!def || typeof def.make !== 'function') throw new Error('DAIRY.stops.register("' + name + '"): make(env) is missing'); defs[name] = def; };
  stops.has = function (name) { return !!defs[name] && !!K; };
  stops.names = function () { return Object.keys(defs); };

  function wait(ms) { return new Promise(function (ok) { if (ms > 0) window.setTimeout(ok, ms); else ok(); }); }
  function mount() {
    if (canvas) return;
    layer = document.createElement('div'); layer.id = 'dairy-stop-layer'; layer.className = 'dairy-stop-layer' + (STILL ? ' is-still' : '');
    canvas = document.createElement('canvas'); canvas.id = 'dairy-stop'; canvas.className = 'dairy-stop';
    var lens = document.createElement('div'); lens.className = 'dairy-stop-lens';
    layer.appendChild(canvas); layer.appendChild(lens);
    var model = document.querySelector('canvas.dairy-canvas');     /* straight after the model's canvas: under every page element */
    if (model) model.after(layer); else document.body.insertBefore(layer, document.body.firstChild);
    renderer = K.makeRenderer(canvas); stops.canvas = canvas;
    window.addEventListener('resize', size);
  }
  function size() {
    if (!renderer) return;
    var w = window.innerWidth, h = window.innerHeight; if (w < 2 || h < 2) return;
    renderer.setSize(w, h, false);
    var hd = loaded && loaded.handle;
    if (hd) { if (hd.stop) L.applyStop(hd.camera, hd.stop, w / h); else { hd.camera.aspect = w / h; hd.camera.updateProjectionMatrix(); } if (hd.resize) hd.resize(w, h); }
    draw(); line();
  }
  function draw() {
    var hd = loaded && loaded.handle; if (!hd || !renderer) return;
    renderer.render(hd.scene, hd.camera); dirty = false;
    if (stops.current) window.__info = { triangles: renderer.info.render.triangles, calls: renderer.info.render.calls };
  }
  /* the card's line: to the scene's point, through the scene's camera */
  function line() { var hd = loaded && loaded.handle; if (stops.current && hd && C && !(alone && q.get('bare') === '1')) C.update(hd.camera, canvas); }
  function loop(now) {
    if (!running) return;
    var dt = STILL ? 0 : Math.min(0.1, Math.max(0, (now - last) / 1000)); last = now;
    var hd = loaded && loaded.handle, moved = false;
    if (hd && hd.frame) { try { moved = hd.frame(dt) === true; } catch (e) { console.error(e); } }
    if (SPIN || dirty || moved) draw();
    window.requestAnimationFrame(loop);
  }
  function run(on) { if (on && !running) { running = true; last = performance.now(); window.requestAnimationFrame(loop); } else if (!on) running = false; }
  stops.redraw = function () { dirty = true; };

  function unloadNow() {
    if (!loaded) return;
    var hd = loaded.handle; loaded = null; stops.handle = null;
    try { if (hd.dispose) hd.dispose(); K.dispose(hd.scene); renderer.renderLists.dispose(); } catch (e) { console.error(e); }
  }
  function build(name, o) {
    var def = defs[name];
    if (!def) return Promise.reject(new Error('No eye-level scene is registered as "' + name + '"'));
    mount();
    var env = { canvas: canvas, renderer: renderer, kit: K, machine: o.machine || null, S: o.S || null, bare: !!o.bare, alone: alone, q: K.q };
    return Promise.resolve(def.make(env)).then(function (hd) {
      loaded = { key: name + '|' + (o.machine || ''), name: name, handle: hd }; stops.handle = hd;
      var w = window.innerWidth, h = window.innerHeight;
      renderer.setSize(w, h, false); if (hd.stop) L.applyStop(hd.camera, hd.stop, w / h);
      return renderer.compileAsync(hd.scene, hd.camera).then(function () {
        L.redrawShadows(renderer); if (hd.resize) hd.resize(w, h); draw();   /* the shadow and the first picture: drawn while still hidden */
        return hd;
      });
    });
  }
  stops.prepare = function (name, o) {
    o = o || {}; var key = name + '|' + (o.machine || '');
    if (pending && pending.key === key) return pending.p;
    var p = chain.then(function () {
      if (loaded && loaded.key === key) return loaded.handle;
      return hide().then(function () { unloadNow(); return build(name, o); });
    });
    var mine = (pending = { key: key, p: p });
    chain = p.then(function () { if (pending === mine) pending = null; }, function () { if (pending === mine) pending = null; });
    return p;
  };
  stops.unload = function () { chain = chain.then(function () { if (!stops.current) return out.then(function () { if (!stops.current) unloadNow(); }); }); return chain; };

  var out = Promise.resolve();                                     /* the running dissolve out, if any */
  stops.enter = function (name, o) {
    o = o || {}; var my = ++tok;
    return stops.prepare(name, o).then(function (hd) {
      if (my !== tok) return false;
      try { if (hd.show) hd.show(o.step || null, o.S || null, o.extra || null); } catch (e) { console.error(e); }
      stops.current = name; document.body.classList.add('dairy-at-stop');
      draw(); layer.classList.add('is-on'); run(true);
      try { if (o.shown) o.shown(hd); } catch (e) { console.error(e); }
      line();
      return wait(DISSOLVE).then(function () { if (my !== tok) return false; stops.covers = true; return true; });
    }, function (e) { console.error(e); return false; });
  };
  function hide() {
    stops.covers = false;
    if (!stops.current) return out;
    stops.current = null; document.body.classList.remove('dairy-at-stop');
    layer.classList.remove('is-on');
    out = wait(DISSOLVE).then(function () { if (!stops.current) run(false); });
    return out;
  }
  stops.leave = function () { ++tok; return hide(); };                /* also cancels an enter that is still preparing */
  stops.is = function (name, machine) { return stops.current === name && !!loaded && loaded.key === name + '|' + (machine || ''); };

  /* ---------- a scene's own page: stop-<name>.html?run=demo-A (&bare=1 no card, &spin=1, &lens=0, &step=A1) ---------- */
  stops.alone = function (name) {
    alone = true; K.q = q;
    function fail(e) {
      window.__error = String((e && e.stack) || e); console.error(e);
      var d = document.createElement('div'); d.className = 'dairy-error'; d.textContent = String((e && e.message) || e); document.body.appendChild(d);
    }
    var def = defs[name], bare = q.get('bare') === '1';
    if (!def) { fail(new Error('No eye-level scene is registered as "' + name + '"')); return Promise.resolve(false); }
    canvas = document.getElementById('c'); stops.canvas = canvas; renderer = K.makeRenderer(canvas);
    if (q.get('lens') !== '0') { var lens = document.createElement('div'); lens.className = 'dairy-stop-lens'; canvas.after(lens); }
    document.body.classList.add('dairy-at-stop');
    window.addEventListener('resize', size);
    return Promise.resolve(def.alone ? def.alone(q) : {}).then(function (a) {
      a = a || {};
      return build(name, { machine: a.machine, S: a.S, bare: bare }).then(function (hd) {
        if (hd.show) hd.show(a.step || null, a.S || null, null);
        if (a.state) window.__state = a.state;
        stops.current = name; stops.covers = true;
        if (!bare && C) { if (a.card) { if (!a.card.anchor && hd.anchor) a.card.anchor = hd.anchor; C.card(a.card); } C.standing(); }
        size(); run(true);
        return new Promise(function (ok) { window.requestAnimationFrame(function () { window.requestAnimationFrame(function () { draw(); window.__ready = true; ok(true); }); }); });
      });
    }).catch(function (e) { fail(e); return false; });
  };
})();
