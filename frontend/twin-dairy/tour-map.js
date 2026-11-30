/* The new 3D dairy, wave 3, task 3E (issue 254): the guided journey's map steps on the twin's real map.
   Classic script, sets DAIRY.tourMap. Script order: after journey and tour-cold, before page; style file tour-map.css.

   Only inside the twin (twin.html ... mode=3d&v3=dairy, this page in its frame with embed=1): on a map step this page's
   canvas fades out (a style transition, tour-map.css) and its body turns see-through, so the twin's map under the frame
   shows; the calendar, the one card and the ribbon stay. The twin is told what to show by one kind of message,
   { type: 'dairy-tour', id, step, phase, ... }, answered by its fragment frontend/src/twin-page/76-dairy-tour.js.
   Alone, show() resolves false and the page stays as it is (wave 2's picture and the line "On the map in the full tour").

   Doors (each returns a promise; calls run one after the other, and a call that a newer one has overtaken is skipped).
   They may be called while the journey's camera glides: each waits until the model's camera stands still, and the map
   then matches THAT view (same heading, tilt, lens and scale at the centre), so the two pictures cross-fade at one angle.
     DAIRY.tourMap.show(step, S, extra) -> true if the map shows the step
        step.id '1', '2', '12', 'A4': from the model, the map takes the model camera's view, the canvas fades out, then
          the map flies to the step; from a map step the map just flies on.
        step.id '3': the way in. If the map is shown, it flies to the dairy and tilts to the model camera's view (the
          step's view, once the glide has ended), then the model fades in. Resolves false: the model shows step 3.
     DAIRY.tourMap.hide() -> leave the map the same way (a step that is not on the map, or the journey stops); nothing
        happens if the map is not shown. The model's camera is never moved here.
     DAIRY.tourMap.onMap -> true while the map is what is seen.
   &drive=1 (for a film; the twin hands it on from its own address): at step 2 the tanker is seen driving its round on the map,
     the litres adding up farm by farm; its place between the stops is drawn, not recorded. &drive_ms= the drive's length.
   FROM THE RECORDS: the farm, its litres and times, the round's farms and litres, the customers and their pallets: the
   story pack S at steps 1, 2 and 12; at A4 only the journey's `notice` read at the alarm's time (extra.notice; wave 4: no
   figure of the pack at A4). DRAWN, NO RECORD: the roads, the pulse, the line "abroad". */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {});
  var q = new URLSearchParams(window.location.search);
  var EMBED = q.get('embed') === '1' && window.parent !== window;
  var FADE = 900;                                       // ms: the canvas's style transition in tour-map.css
  var ROOT = document.documentElement;
  var seq = 0, waits = {}, chain = Promise.resolve();
  var tm = { onMap: false };

  window.addEventListener('message', function (e) {
    var m = e.data;
    if (e.origin !== window.location.origin || e.source !== window.parent || !m || m.src !== 'twin' || m.type !== 'dairy-tour') return;
    var w = waits[m.id]; if (!w) return;
    if (m.k === 'got') w.got = true;
    else if (m.k === 'done') { delete waits[m.id]; w.ok(!!m.shown); }
  });
  /* one message to the twin; false if the twin does not answer (an older twin page) or not in time */
  function send(msg, ms) {
    return new Promise(function (ok) {
      var id = ++seq; waits[id] = { ok: ok, got: false };
      msg.type = 'dairy-tour'; msg.id = id;
      window.parent.postMessage(msg, window.location.origin);
      setTimeout(function () { if (waits[id] && !waits[id].got) { delete waits[id]; ok(false); } }, 1500);
      setTimeout(function () { if (waits[id]) { delete waits[id]; ok(false); } }, ms || 12000);
    });
  }
  function wait(ms) { return new Promise(function (ok) { setTimeout(ok, ms); }); }
  /* the model's camera standing still (the journey may be gliding it): six frames alike, or 4 s at most */
  function settled() {
    return new Promise(function (ok) {
      var c = D.page && D.page.camera && D.page.camera.object, last = '', still = 0, t0 = performance.now();
      if (!c) { ok(); return; }
      (function f() {
        var p = c.position, k = p.x.toFixed(3) + ',' + p.y.toFixed(3) + ',' + p.z.toFixed(3) + ',' + c.fov.toFixed(3);
        if (k === last) still++; else { still = 0; last = k; }
        if (still >= 6 || performance.now() - t0 > 4000) ok(); else window.requestAnimationFrame(f);
      })();
    });
  }

  /* the model camera as the map needs it: heading, tilt, metres per pixel at the centre, lens, the centre in metres */
  function camNow() {
    var c = D.page && D.page.camera && D.page.camera.object, t = D.page && D.page.controls && D.page.controls.target;
    if (!c || !t) return null;
    var dx = c.position.x - t.x, dy = c.position.y - t.y, dz = c.position.z - t.z, dist = Math.sqrt(dx * dx + dy * dy + dz * dz);
    var el = Math.atan2(dy, Math.sqrt(dx * dx + dz * dz)) * 180 / Math.PI;
    return { bearing: Math.atan2(-dx, dz) * 180 / Math.PI, pitch: 90 - el, fov: c.fov,
      mpp: 2 * dist * Math.tan(c.fov * Math.PI / 360) / Math.max(1, window.innerHeight), east: t.x, north: -t.z };
  }
  /* the free part of the picture: under the calendar, above the ribbon, left of the card (px inside this page) */
  function pad() {
    var W = window.innerWidth, H = window.innerHeight, r = function (sel) { var e = document.querySelector(sel); if (!e || e.hidden) return null; var b = e.getBoundingClientRect(); return b.width > 1 ? b : null; };
    var cal = r('.dairy-calendar'), rib = r('.dairy-ribbon'), card = r('.dairy-card.is-journey') || r('.dairy-card'), sl = r('.dairy-standing');
    var low = Math.min(rib ? rib.top : H - 90, sl && sl.top > H / 2 ? sl.top : H);          // the standing line stands above the ribbon inside the twin
    return { top: Math.round(cal ? cal.bottom + 30 : 120), bottom: Math.round(H - low + 60), left: 60,
      right: Math.round(card && card.left > W / 2 ? W - card.left + 40 : 80) };
  }
  function farmOf(S, id) { return (S.farms || []).filter(function (f) { return f.farm_id === id; })[0] || null; }
  /* what the twin draws, plain data from the story pack (and the notice at A4) */
  function payload(id, S, extra) {
    if (!S) return null;
    if (id === '1') { var f = S.farm; return f ? { farm: { id: f.farm_id, name: f.name, village: f.village, lat: f.lat, lon: f.lon }, litres: S.stop1.litres, t: S.stop1.t_pickup } : null; }
    if (id === '2') return { route: S.run.route, tanker: S.run.tanker_id, drive: q.get('drive') === '1', drive_ms: +q.get('drive_ms') || 0, t_depart: S.run.t_depart, t_arrive: S.run.t_arrive, stops: S.run.stops.map(function (s) { var f = farmOf(S, s.farm_id); return { farm_id: s.farm_id, stop_no: s.stop_no, litres: s.litres, t: s.t_pickup, lat: f && f.lat, lon: f && f.lon }; }) };
    if (id === '12') return { customers: S.customers.map(function (c) {
      var tr = (S.trucks || []).filter(function (t) { return t.customer_gln === c.customer_gln; })[0];
      return { place_id: c.place_id, name: c.name, town: c.town, pallets: c.pallets, pallets_arrived: c.pallets_arrived, t: c.t_first_arrive, planned: !!(tr && tr.arrival_is_plan) };
    }) };
    if (id === 'A4') {
      var n = extra && extra.notice;
      /* wave 4: only the notice read of the alarm's minute; it failed or names no customer: the map does not show the step
         (the model's dock and the journey's card, which says so); never the story pack's customers in its place */
      if (n && n.customers && n.customers.length) return { customers: n.customers.map(function (c) { return { place_id: c.place_id, name: c.name, town: c.town, pallets: c.pallets, pallets_arrived: c.pallets_arrived, on_road: (c.on_road || {}).pallets || 0 }; }) };
      return null;
    }
    return null;
  }
  /* model -> map: the map takes the camera's view, then the canvas fades out */
  function enter(id) {
    return settled().then(function () {
      var cam = camNow(); if (!cam || cam.pitch > 70) return false;                  // an eye-level view has no map twin
      return send({ step: id, phase: 'match', cam: cam });
    }).then(function (ok) {
      if (!ok) { send({ step: null }); return false; }
      ROOT.classList.add('dairy-tour-see', 'dairy-tour-map'); tm.onMap = true;
      return wait(FADE).then(function () { return true; });
    });
  }
  /* map -> model: once the model's camera stands still (unseen), the map flies to its view, then the canvas fades in */
  function leave() {
    if (!tm.onMap) return Promise.resolve(false);
    /* the flight starts at once, to the view the camera has now; once its glide has ended, a short move to the view it ended on */
    var cam0 = camNow(), ok = function (c) { return c && c.pitch <= 70; };
    var fly = ok(cam0) ? send({ step: '3', phase: 'match', cam: cam0, fly: true, ms: 3000 }, 15000) : Promise.resolve(false);
    return Promise.all([fly, settled()]).then(function () {
      var cam = camNow(); if (!ok(cam)) return false;
      if (ok(cam0) && JSON.stringify(cam) === JSON.stringify(cam0)) return true;
      return send({ step: '3', phase: 'match', cam: cam, fly: true, ms: 1100 }, 8000);
    }).then(function () {
      ROOT.classList.remove('dairy-tour-map');
      return wait(FADE);
    }).then(function () {
      ROOT.classList.remove('dairy-tour-see'); tm.onMap = false;
      return send({ step: null }).then(function () { return true; });
    });
  }
  function doShow(step, S, extra) {
    if (!EMBED || !step) return Promise.resolve(false);
    var id = String(step.id);
    if (id === '3') return leave().then(function () { return false; });
    var p = payload(id, S, extra); if (!p) return Promise.resolve(false);
    return (tm.onMap ? Promise.resolve(true) : enter(id)).then(function (ok) {
      if (!ok) return false;
      return send({ step: id, phase: 'show', data: p, pad: pad() }, 15000);
    });
  }
  var gen = 0;
  function queue(fn) { var my = ++gen, run = function () { return my === gen ? fn() : false; }, p = chain.then(run, run); chain = p.catch(function () {}); return p; }
  tm.show = function (step, S, extra) { return queue(function () { return doShow(step, S, extra); }).catch(function (e) { console.warn('3D dairy tour map: ' + e.message); return false; }); };
  tm.hide = function () { return queue(function () { return leave(); }).then(function () { return true; }, function (e) { console.warn('3D dairy tour map: ' + e.message); return true; }); };
  D.tourMap = tm;
})();
