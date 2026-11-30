/* The live 3D dairy (wave 2, task 2A, issue 226): the page. Scene, camera, loop, clock bar, the twin's message link, signals.
   Classic script, sets DAIRY.page. Uses plan.js, look.js, cards.js, reads.js, model-kit.js, model-site.js, model-plant.js
   and data.js as they are; calls live.js, panels.js, follow.js, journey.js only when they are there. The eye-level
   scenes of wave 3 are stops.js's (a second canvas over this one); this page only stands back for them (see changed()).

   FROM THE RECORDS: nothing is drawn here from a record. What the records drive is live.js's (it is given `state` after
   every clock step) and the station panels are panels.js's. Until panels.js exists this page shows the clock of the
   records' read time and the standing line.
   DRAWN: the still model (the same as model.html: the site, the buildings, every machine of plan.js, the soft dark
   patches under machines), the light and the environment. The amber line is not drawn here (Follow draws amber).

   Address:  twin-dairy.html?run=demo-A&as_of=2026-11-01T15:00    (or db=twin; no as_of: the run's cursor)
             &play=1&speed=60   start playing (minutes a second: 10, 60 or 360)
             &embed=1           inside the twin: its clock, its records, no bar
             &cam=az,el,dist,tx,tz,fov   another view to open on (degrees, metres; for a picture)
             &spin=1 draw every frame   &ui=0 no page elements   &still=1 no glides, no drawn movement   &fast=1 no shadow, no environment
   Signals:  window.__ready, __error, __info = {triangles, calls}, __state (the state of data.js plus drawn and panels).
   Test hooks: window.__go(iso) -> promise of the state; window.__playTo(iso[, speed]) plays from the current time, pauses there.
   Camera: DAIRY.page.camera.to(stopNameOrObject, seconds) -> promise (true at the end, false when cancelled),
           DAIRY.page.camera.cancel(). Drag turns, the wheel zooms, right-drag or shift-drag pans. */
(function () {
  'use strict';
  var T = window.THREE, D = window.DAIRY, P = D.plan, L = D.look, C = D.cards, M = D.model, data = D.data, PI = Math.PI;
  var q = new URLSearchParams(window.location.search);
  var SPIN = q.get('spin') === '1', UI = q.get('ui') !== '0', STILL = q.get('still') === '1', FAST = q.get('fast') === '1', EMBED = data.embed;
  /* inmap=1 (task M2): the model in the twin's map. inmap.js gives the camera (orthographic, set from a rectangle), the
     see-through ground and the messages; this page then has no orbit, no glide and no opening view */
  var IM = D.inmap && D.inmap.on ? D.inmap : null;
  var $ = function (id) { return document.getElementById(id); };
  document.body.classList.toggle('embed', EMBED);
  if (!UI) document.body.classList.add('bare');

  var page = (D.page = { ctx: null, camera: null, mode: 'live', controls: null });
  var st = { renderer: null, scene: null, camera: null, canvas: null, controls: null, dirty: true, state: null, glide: null, ready: false };

  function fail(e) {
    window.__error = String((e && e.stack) || e);
    var d = document.createElement('div'); d.className = 'dairy-error'; d.textContent = 'The live dairy could not start: ' + String((e && e.message) || e); document.body.appendChild(d);
  }
  function say(text) { var e = $('dairy-status'); if (!e) return; e.textContent = text || ''; e.hidden = !text; }

  /* ---------- camera: the model view of wave 1 to open on, a free orbit, glides to the stops ---------- */
  var VIEW = { az: 15, el: 38.5, dist: 338, tx: -8.5, tz: -8, fov: 20.5 };      // model.js's still camera
  /* &cam=az,el,dist,tx,tz,fov (as model.js): another view to open on, for a picture; a part left empty keeps the opening view's */
  (q.get('cam') || '').split(',').forEach(function (v, i) { var k = ['az', 'el', 'dist', 'tx', 'tz', 'fov'][i]; if (k && v !== '' && isFinite(+v)) VIEW[k] = +v; });
  function opening() {
    var az = VIEW.az * PI / 180, el = VIEW.el * PI / 180;
    return { id: 'opening', pos: [VIEW.tx + VIEW.dist * Math.sin(az) * Math.cos(el), VIEW.dist * Math.sin(el), VIEW.tz + VIEW.dist * Math.cos(az) * Math.cos(el)], target: [VIEW.tx, 0, VIEW.tz], fov: VIEW.fov };
  }
  /* on a screen narrower than 16:9 a stop's lens is widened so the sides of its 16:9 picture stay in frame (as look.applyStop) */
  function lensFor(fov) { var a = st.camera.aspect; return a < 16 / 9 ? 2 * Math.atan(Math.tan(fov * PI / 360) * (16 / 9) / a) * 180 / PI : fov; }
  var LIMIT = { x0: -150, x1: 150, z0: -110, z1: 130, y1: 40 };                  // where the orbit's centre may go: the plate and its edge
  function keepNear() {                                                          // above the ground, near the plant; near plane from the distance
    var c = st.camera, t = st.controls.target;
    t.x = Math.min(LIMIT.x1, Math.max(LIMIT.x0, t.x)); t.z = Math.min(LIMIT.z1, Math.max(LIMIT.z0, t.z)); t.y = Math.min(LIMIT.y1, Math.max(0, t.y));
    if (c.position.y < 0.6) c.position.y = 0.6;
    var d = c.position.distanceTo(t), near = Math.min(20, Math.max(0.1, d / 60));
    if (Math.abs(c.near - near) > near * 0.05) { c.near = near; c.far = 1500; c.updateProjectionMatrix(); }
  }
  function pose(p, t, fov) {
    var c = st.camera; c.position.set(p[0], p[1], p[2]); st.controls.target.set(t[0], t[1], t[2]); c.fov = fov; c.lookAt(st.controls.target);
    c.updateProjectionMatrix(); keepNear(); c.updateMatrixWorld();
  }
  function stopOf(x) {
    var s = typeof x === 'string' ? (x === 'opening' ? opening() : P.stops[x]) : x;
    if (!s || !s.pos || !s.target) throw new Error('No such camera stop: ' + (typeof x === 'string' ? x : JSON.stringify(x)));
    return s;
  }
  function ease(u) { return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; }
  /* glide: position and centre move on straight lines with an ease in and out, so the view never spins */
  function to(x, seconds) {
    if (IM) return Promise.resolve(false);                       // in the map the twin's rectangle places the camera
    var s; try { s = stopOf(x); } catch (e) { return Promise.reject(e); }
    cancel();
    var fov = lensFor(s.fov || st.camera.fov), ms = (seconds == null ? 2 : +seconds) * 1000;
    if (STILL || !(ms > 0)) { pose(s.pos, s.target, fov); changed(); return Promise.resolve(true); }
    return new Promise(function (done) {
      st.glide = { from: { p: st.camera.position.clone(), t: st.controls.target.clone(), fov: st.camera.fov },
        to: { p: new T.Vector3(s.pos[0], s.pos[1], s.pos[2]), t: new T.Vector3(s.target[0], s.target[1], s.target[2]), fov: fov }, t0: performance.now(), ms: ms, done: done };
    });
  }
  function cancel() { var g = st.glide; if (g) { st.glide = null; g.done(false); } }
  function glideFrame(now) {
    var g = st.glide; if (!g) return false;
    var u = Math.min(1, (now - g.t0) / g.ms), e = ease(u), c = st.camera;
    c.position.lerpVectors(g.from.p, g.to.p, e); st.controls.target.lerpVectors(g.from.t, g.to.t, e);
    c.fov = g.from.fov + (g.to.fov - g.from.fov) * e; c.lookAt(st.controls.target); c.updateProjectionMatrix(); keepNear();
    if (u >= 1) { st.glide = null; g.done(true); }
    return true;
  }
  page.camera = { to: to, cancel: cancel, get object() { return st.camera; } };

  /* ---------- still pieces made here: the soft dark patches under machines (as model.js) ---------- */
  function blotMesh() {
    var c = document.createElement('canvas'); c.width = c.height = 128; var g = c.getContext('2d'), img = g.createImageData(128, 128), sm = M.smooth;
    for (var y = 0; y < 128; y++) for (var x = 0; x < 128; x++) { var u = Math.min(x, 127 - x) / 127, v = Math.min(y, 127 - y) / 127, a = sm(0, 0.3, u) * sm(0, 0.3, v), i = (y * 128 + x) * 4; img.data[i] = 34; img.data[i + 1] = 27; img.data[i + 2] = 20; img.data[i + 3] = Math.round(255 * a); }
    g.putImageData(img, 0, 0);
    var tex = new T.CanvasTexture(c); tex.colorSpace = T.SRGBColorSpace;
    var geos = (M.blots || []).map(function (b) { var pg = new T.PlaneGeometry(b[2], b[3]); pg.rotateX(-PI / 2); pg.translate(b[0], 0.012, b[1]); return pg; });
    if (!geos.length) return null;
    var mesh = new T.Mesh(T.BufferGeometryUtils.mergeGeometries(geos, false), new T.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.42, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
    mesh.name = 'soft dark patches under machines'; mesh.renderOrder = 0.5; mesh.matrixAutoUpdate = false;
    return mesh;
  }

  /* ---------- drawing ---------- */
  /* after every camera move: walls between the camera and the floors switch off (model-kit.js), and the shadow is drawn again when they did */
  /* wave 3: while an eye-level scene is on screen (DAIRY.stops.current) the card's line belongs to the scene's camera,
     and while the scene covers the model (DAIRY.stops.covers) the model is not drawn; it is drawn again when the scene leaves */
  function atStop() { return !!(D.stops && D.stops.current); }
  function changed() { st.dirty = true; if (M.cutaway && st.renderer && M.cutaway(st.camera)) L.redrawShadows(st.renderer); if (!atStop()) C.update(st.camera, st.canvas); }
  function render() {
    st.renderer.render(st.scene, st.camera);
    window.__info = { triangles: st.renderer.info.render.triangles, calls: st.renderer.info.render.calls };
    st.dirty = false;
  }
  function size() {
    var w = window.innerWidth, h = window.innerHeight; if (w < 2 || h < 2) return;     // a frame put away has no size
    if (IM) { st.renderer.setSize(w, h, false); IM.resize(); return; }                  // IM.resize calls changed()
    st.renderer.setSize(w, h, false); st.camera.aspect = w / h; st.camera.updateProjectionMatrix(); changed();
  }
  /* film=1: drawn movement stands still until a film tool steps it, picture by picture (tools/dairy3d_live_film.py):
     __filmFrame(dt, {pos, target, fov}) moves the drawn things on by dt seconds, sets the camera if one is given, and draws */
  var FILM = new URLSearchParams(window.location.search).get('film') === '1';
  window.__filmFrame = function (dt, cam) {
    if (cam && !IM) pose(cam.pos, cam.target, cam.fov || st.camera.fov);
    if (D.live && D.live.frame && st.state) D.live.frame(dt, st.state);
    changed(); render(); return true;
  };
  var last = performance.now();
  function loop(now) {
    var dt = STILL ? 0 : Math.min(0.1, Math.max(0, (now - last) / 1000)); last = now;
    if (glideFrame(now)) changed();
    if (!FILM && D.live && D.live.frame && st.state) { try { if (D.live.frame(dt, st.state) === true) st.dirty = true; } catch (e) { console.error(e); } }
    if ((SPIN || st.dirty) && !(D.stops && D.stops.covers)) render();
    window.requestAnimationFrame(loop);
  }

  /* ---------- after every clock step ---------- */
  var DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  function clockWords(s) { var d = new Date(Date.parse(s.as_of + 'Z')); return DAYS[d.getUTCDay()] + ' ' + C.when(s.as_of); }
  function apply(s) {
    st.state = s;
    /* (wave 4) the alarm's four labels first: they hand live.js the red set of the reads (drawn with this step) and the
       panels and the labels keep clear of them */
    if (D.alarm && D.alarm.apply) { try { D.alarm.apply(s); } catch (e) { console.error(e); } }
    if (D.live && D.live.apply) s.drawn = D.live.apply(s);
    if (D.panels && D.panels.apply) s.panels = D.panels.apply(s);
    else {                                                       // until panels.js exists: the clock of the read, top left
      var h = C.headline(null, 'Twin clock: ' + clockWords(s) + (s.capped ? ' (the run’s limit)' : ''));
      /* top left; inside the twin below its 2D | 3D switch */
      if (h) { h.style.left = 'calc(48 * var(--u))'; h.style.top = EMBED ? 'calc(84 * var(--u))' : 'calc(24 * var(--u))'; h.style.transform = 'none'; h.style.fontSize = 'calc(40 * var(--u))'; }
      C.standing();
    }
    /* the figures on the things (labels.js, M3): apply returns the labels (or sets s.labels); in the map they are laid
       out again through this page's camera */
    if (D.labels && D.labels.apply) { try { var lb = D.labels.apply(s); if (lb) s.labels = lb; } catch (e) { console.error(e); } }
    if (IM) C.update(st.camera, st.canvas);
    if (D.alarm && D.alarm.last) s.alarm_labels = D.alarm.last;
    window.__state = s;
    syncBar(s);
    page.ctx.redraw();
  }

  /* ---------- the clock bar (alone; inside the twin the twin's clock rules) ---------- */
  var words = function (m) { return C.when(data.iso(m)); };
  function syncBar(s) {
    if (EMBED) return;
    var b = $('dairy-play'); if (!b) return;
    b.innerHTML = s.playing ? '&#10074;&#10074;' : '&#9654;'; b.setAttribute('aria-label', s.playing ? 'Pause' : 'Play');
    $('dairy-clock').textContent = clockWords(s);
    [].forEach.call($('dairy-speeds').querySelectorAll('button'), function (x) { x.classList.toggle('on', +x.getAttribute('data-s') === s.speed); });
    var j = $('dairy-jump'); if (document.activeElement !== j) j.value = s.as_of;
    var st0 = data.status();
    $('dairy-limit').textContent = isFinite(st0.limit) ? 'This run is recorded up to ' + words(st0.limit) + '. Only the twin moves it.' : '';
    b.parentNode.title = $('dairy-limit').textContent;           // the note is not on the picture: it is the bar's tooltip, and the status line says it when the limit is reached
    say(s.capped ? 'This run is recorded up to ' + words(st0.limit) + ': shown at that time.' : '');
  }
  function wireBar() {
    if (EMBED) return;
    $('dairy-play').onclick = function () { data.play(!data.status().playing); };
    $('dairy-speeds').addEventListener('click', function (e) { var v = +(e.target.getAttribute && e.target.getAttribute('data-s')); if (v > 0) data.speed(v); });
    var go = function () { var v = $('dairy-jump').value; if (v) data.go(v).catch(function (e) { say('The records could not be read: ' + e.message); }); };
    $('dairy-go').onclick = go;
    $('dairy-jump').addEventListener('keydown', function (e) { if (e.key === 'Enter') go(); });
  }
  /* keys: alone, Space plays and pauses; inside the twin the keys go to the twin, which has the clock and the views */
  window.addEventListener('keydown', function (e) {
    if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    if (EMBED) {
      if (e.key === ' ' || /^[0-6]$/.test(e.key) || e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'Escape') { window.parent.postMessage({ src: 'twin-3d', kind: 'key', key: e.key, code: e.code }, window.location.origin); e.preventDefault(); }
      return;
    }
    if (e.key === ' ' && e.target.tagName !== 'BUTTON') { data.play(!data.status().playing); e.preventDefault(); }
  });

  /* ---------- start ---------- */
  function start() {
    var canvas = st.canvas = $('dairy-live');
    if (IM) IM.context(canvas);                                  // a context with alpha: the ground outside the plate is see-through
    var renderer = st.renderer = L.makeRenderer(canvas, { shadows: !FAST });
    var scene = st.scene = new T.Scene(); scene.background = new T.Color(L.background);
    var cam = st.camera = IM ? IM.camera : new T.PerspectiveCamera(VIEW.fov, window.innerWidth / window.innerHeight, 20, 900);
    L.keyLight(scene, { bounds: P.site.plate, shadows: !FAST });
    var k = new M.Kit(); M.buildSite(k, scene); M.buildPlant(k); M.still = k.build(scene); M.stillTriangles = Math.round(k.triangles);
    var blot = blotMesh(); if (blot) scene.add(blot);
    var controls = st.controls = page.controls = new T.OrbitControls(cam, canvas);
    controls.enableDamping = false; controls.enabled = !STILL; controls.minDistance = 3; controls.maxDistance = 700; controls.maxPolarAngle = PI * 0.5; controls.zoomSpeed = 1.1;
    controls.addEventListener('start', cancel);                  // a drag or the wheel stops a glide at once
    controls.addEventListener('change', function () { if (!st.glide) { keepNear(); changed(); } });
    if (IM) controls.enabled = false; else pose(opening().pos, opening().target, lensFor(VIEW.fov));
    window.addEventListener('resize', size);
    canvas.addEventListener('pointerdown', function () { if (EMBED && !IM) window.parent.postMessage({ src: 'twin-3d', kind: 'tap' }, window.location.origin); });

    page.ctx = { scene: scene, camera: cam, renderer: renderer, canvas: canvas, controls: controls, redraw: function () { st.dirty = true; } };
    ['live', 'alarm', 'panels', 'follow', 'journey', 'labels'].forEach(function (name) { var m = D[name]; if (m && m.init) m.init(page.ctx); });
    if (IM) IM.init(page.ctx, { changed: changed });             // no background, no table, the first rectangle
    wireBar();
    data.on(apply, function (e) { say('The records could not be read: ' + ((e && e.message) || e)); });
    say('Reading the records…');

    return Promise.all([L.ready(), FAST ? null : L.loadEnvironment(renderer, scene, 'studio'), data.start()]).then(function () {
      L.redrawShadows(renderer); changed(); render();
      return new Promise(function (done) { window.requestAnimationFrame(function () { render(); window.requestAnimationFrame(function () { changed(); render(); done(); }); }); });
    }).then(function () {
      if (!data.state || !data.state.capped) say('');
      window.__ready = true; st.ready = true;
      if (EMBED) window.parent.postMessage({ src: 'twin-3d', kind: 'ready' }, window.location.origin);
      if (IM) IM.drawn();                                        // { type: 'dairy-inmap-ready', aspect } to the twin
      window.requestAnimationFrame(loop);
      if (!EMBED && q.get('play') === '1') data.play(true);
    });
  }

  /* for tests */
  window.__go = function (x) { return data.go(x).then(function () { return window.__state; }); };
  window.__playTo = function (x, speed) { return data.playTo(x, speed).then(function () { return window.__state; }); };

  try { start().catch(fail); } catch (e) { fail(e); }
})();
