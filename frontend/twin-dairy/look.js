/* The new 3D dairy: the one look (plan of 24 November 2026, section 4.2). Classic script, needs window.THREE
   (frontend/vendor/three-0.187.0/three-r187.global.min.js). Sets window.DAIRY.look.

   THE COLOUR RULE. Whites, pale warm greys, stainless steel, one wood tone (the base plate), dark cut faces.
   AMBER = the followed batch. RED = in scope by the rule. Green only inside the small PASS badge (a page
   element, never a 3D material). A dark band with the word HOLD only where the records say a person put the
   stock on hold. Nothing else is coloured. A scene takes every material from DAIRY.look.mat and makes none
   of its own colours.

   Materials are made once and shared: do not change a shared material's colour (clone it if a scene truly
   needs a variant, and say why). Reflections are set for the whole scene with scene.environmentIntensity,
   never per material. */
(function () {
  'use strict';
  var T = window.THREE;
  if (!T) throw new Error('look.js needs window.THREE (load the three.js bundle first)');
  var D = (window.DAIRY = window.DAIRY || {});
  var here = (document.currentScript && document.currentScript.src) || window.location.href;
  var VENDOR = new URL('../vendor/', here).href;

  /* ---------- palette ---------- */
  var palette = {
    white: 0xf1efea, wall: 0xe6e2db, panel: 0xeeeeea, warmGrey: 0xb9b6b0, midGrey: 0x8f969d, darkGrey: 0x4b4f55, cut: 0x55504b,
    brick: 0xc6b8a5, wood: 0xc8a273, woodDark: 0xb8946a, woodLight: 0xdcc19a, board: 0xdcd7ce, table: 0xaaa49b,
    road: 0x9d9891, apron: 0xc2bdb5, steel: 0xdfe3e6, steelDark: 0x8f969d,
    floorRaw: 0xd4d2cd, floorCheese: 0xd9d4c8, floorHighcare: 0xcdd3d6, floorCold: 0xd6dadb, floorDock: 0xcfcac2, floorOffice: 0xddd6c9,
    palletPale: 0xe4e1da, rack: 0xd9d8d4, cheese: 0xece3c2, crate: 0xcfd0cc, brine: 0xb7c063, glass: 0xbfd3dc,
    amber: 0xf59300, amberTint: 0xf2c779, red: 0xd42a20, hold: 0x2b2b2e, pass: 0x2e9e5b, ink: 0x1f2328
  };
  function css(n) { return '#' + ('000000' + n.toString(16)).slice(-6); }
  /* the page's style sheet (dairy.css) reads the same colours through these variables */
  function setCssVariables(el) {
    el = el || document.documentElement;
    [['amber', palette.amber], ['red', palette.red], ['pass', palette.pass], ['hold', palette.hold], ['ink', palette.ink], ['paper', palette.white]]
      .forEach(function (p) { el.style.setProperty('--dairy-' + p[0], css(p[1])); });
  }
  setCssVariables();

  /* ---------- small textures made in code ---------- */
  function canvasTexture(w, h, draw, repeat) {
    var c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
    var t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8;
    if (repeat) { t.wrapS = t.wrapT = T.RepeatWrapping; }
    return t;
  }
  var texCache = {};
  function plyTexture() {            // the layered edge of the wooden base plate
    return texCache.ply || (texCache.ply = canvasTexture(8, 64, function (g) { for (var i = 0; i < 8; i++) { g.fillStyle = i % 2 ? css(palette.woodDark) : css(palette.woodLight); g.fillRect(0, i * 8, 8, 8); } }, true));
  }
  function brickTexture() {          // pale brick in running bond; one repeat = 4 bricks by 8 courses, about 1 m x 0.6 m
    return texCache.brick || (texCache.brick = canvasTexture(256, 256, function (g, w, h) {
      g.fillStyle = '#d6cdbf'; g.fillRect(0, 0, w, h); var seed = 11, rnd = function () { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
      for (var r = 0; r < 8; r++) for (var c = -1; c < 4; c++) { var v = 186 + Math.floor(rnd() * 22); g.fillStyle = 'rgb(' + (v + 8) + ',' + (v - 4) + ',' + (v - 22) + ')'; g.fillRect(c * 64 + (r % 2 ? 32 : 0) + 2, r * 32 + 2, 60, 28); }
    }, true));
  }
  function shadowTexture() {         // a soft round blot, for things that move
    return texCache.blot || (texCache.blot = canvasTexture(128, 128, function (g) {
      var gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, 'rgba(30,24,18,0.62)'); gr.addColorStop(0.55, 'rgba(30,24,18,0.28)'); gr.addColorStop(1, 'rgba(30,24,18,0)');
      g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
    }));
  }

  /* ---------- downloaded pictures (CC0): the brushed steel of ambientCG Metal009 ---------- */
  var pending = [];
  function loadTexture(file, srgb) {
    var tex;
    pending.push(new Promise(function (resolve) {
      tex = new T.TextureLoader().load(VENDOR + file, function () { resolve(true); }, undefined, function () { console.warn('look.js: texture not loaded: ' + file); resolve(false); });
    }));
    tex.wrapS = tex.wrapT = T.RepeatWrapping; tex.anisotropy = 8; if (srgb) tex.colorSpace = T.SRGBColorSpace;
    return tex;
  }

  /* ---------- materials, made once ---------- */
  var mat = null;
  function std(color, roughness, metalness, more) {
    return new T.MeshStandardMaterial(Object.assign({ color: color, roughness: roughness == null ? 0.85 : roughness, metalness: metalness || 0 }, more || {}));
  }
  function materials() {
    if (mat) return mat;
    var steelRough = loadTexture('ambientcg-Metal009/Metal009_1K-JPG_Roughness.jpg', false);
    var steelNormal = loadTexture('ambientcg-Metal009/Metal009_1K-JPG_NormalGL.jpg', false);
    mat = {
      /* building */
      wall: std(palette.wall, 0.85),                     // white panel, outside and inside walls
      white: std(palette.white, 0.6),                    // machine covers, cabinets, trailers, the cold room's panels
      panel: std(palette.panel, 0.5),                    // hygienic wall panel in high care
      brick: std(0xffffff, 0.95, 0, { map: brickTexture() }),   // the pale brick base of outside walls
      cut: std(palette.cut, 0.7),                        // the dark cut face on top of a wall cut down for the model
      roof: std(0xdedad3, 0.9),
      warmGrey: std(palette.warmGrey, 0.7),              // parapets, frames, kerbs
      dark: std(palette.darkGrey, 0.6),                  // tyres, screens, dock shelters, rubber
      /* the model's table */
      wood: std(palette.wood, 0.75),
      woodEdge: std(0xffffff, 0.8, 0, { map: plyTexture() }),   // the side of the base plate
      board: std(palette.board, 0.95),                   // the white board on the plate
      table: std(palette.table, 0.95),
      road: std(palette.road, 0.95),
      apron: std(palette.apron, 0.95),                   // yards
      roadMark: std(palette.white, 0.8),
      /* resin floors, one per zone: differences are small on purpose */
      floorRaw: std(palette.floorRaw, 0.5),
      floorCheese: std(palette.floorCheese, 0.5),
      floorHighcare: std(palette.floorHighcare, 0.32),
      floorCold: std(palette.floorCold, 0.6),
      floorDock: std(palette.floorDock, 0.75),
      floorOffice: std(palette.floorOffice, 0.7),
      /* steel */
      steelBrushed: std(palette.steel, 0.8, 0.82, { roughnessMap: steelRough, normalMap: steelNormal, normalScale: new T.Vector2(0.12, 0.12) }),   // roughness 0.8 x the picture's 0.45 = about 0.36
      steel: std(palette.steel, 0.3, 0.8),               // plain polished steel: pipes, small parts, far machines.
      /* metalness is 0.8, not 1: a pure metal shows only its reflections, and the dark studio would make every tank dark */
      steelDark: std(palette.steelDark, 0.45, 0.6),      // frames, legs, catwalks, rack steel
      /* goods */
      palletPale: std(palette.palletPale, 0.9),          // every pallet not concerned
      palletAmber: new T.MeshBasicMaterial({ color: palette.amber, toneMapped: false }),   // the followed lot
      palletRed: new T.MeshBasicMaterial({ color: palette.red, toneMapped: false }),       // in scope and still in store
      redOutline: new T.LineBasicMaterial({ color: palette.red, toneMapped: false }),      // uncertain: outline only
      holdBand: std(palette.hold, 0.6),                  // the dark band of a pallet on hold
      rack: std(palette.rack, 0.9),                      // the pale slab that stands for a rack row
      cheese: std(palette.cheese, 0.7),                  // blocks, and bagged blocks in crates
      crate: std(palette.crate, 0.8),
      plasticPallet: std(0xc9ccce, 0.6),                 // high care: plastic pallets only
      woodPallet: std(palette.wood, 0.8),                // outside high care only
      carton: std(0xd9d2c4, 0.9),
      belt: std(0xb4bcc2, 0.6),
      brine: std(palette.brine, 0.12, 0, { transparent: true, opacity: 0.86 }),   // greenish-yellow, never blue
      /* glass */
      glass: std(palette.glass, 0.08, 0, { transparent: true, opacity: 0.28, depthWrite: false }),
      glassOffice: std(0xa9c0cb, 0.1, 0.1, { transparent: true, opacity: 0.45, depthWrite: false }),
      /* the two signal colours, not lit, the same in every light */
      amber: new T.MeshBasicMaterial({ color: palette.amber, toneMapped: false }),
      red: new T.MeshBasicMaterial({ color: palette.red, toneMapped: false }),
      amberTint: std(palette.amberTint, 0.4, 0.5),       // a silo holding the followed milk among other loads
      contactShadow: new T.MeshBasicMaterial({ map: shadowTexture(), transparent: true, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })
    };
    Object.keys(mat).forEach(function (k) { mat[k].name = k; });
    return mat;
  }
  /* brushed steel whose streaks repeat every 'metres' on a face of u x v metres (texture coordinates 0..1).
     Cached: the same sizes give the same material, so merging by material still works. */
  var brushedCache = {};
  function brushed(u, v, metres) {
    var m = materials().steelBrushed, per = metres || 1.2, ru = Math.max(1, Math.round(u / per)), rv = Math.max(1, Math.round(v / per)), key = ru + 'x' + rv;
    if (ru === 1 && rv === 1) return m;
    if (!brushedCache[key]) {
      var c = m.clone(); c.name = 'steelBrushed ' + key;
      c.roughnessMap = m.roughnessMap.clone(); c.normalMap = m.normalMap.clone();
      c.roughnessMap.repeat.set(ru, rv); c.normalMap.repeat.set(ru, rv);
      brushedCache[key] = c;
    }
    return brushedCache[key];
  }
  function floorFor(zone) {
    var m = materials();
    return { raw: m.floorRaw, cheese: m.floorCheese, highcare: m.floorHighcare, cold: m.floorCold, dock: m.floorDock, office: m.floorOffice, outside: m.apron }[zone] || m.floorRaw;
  }
  /* resolves when the downloaded textures are in (or have failed: the steel is then plain) */
  function ready() { materials(); return Promise.all(pending).then(function () { return true; }); }

  /* ---------- renderer ---------- */
  function makeRenderer(canvas, opts) {
    opts = opts || {};
    var r = new T.WebGLRenderer({ canvas: canvas, antialias: true, powerPreference: 'high-performance' });
    r.setPixelRatio(opts.pixelRatio || 1);               // decided by measuring at the real output, not assumed
    var w = opts.width || (canvas && canvas.clientWidth) || window.innerWidth, h = opts.height || (canvas && canvas.clientHeight) || window.innerHeight;
    r.setSize(w, h, false);
    r.toneMapping = T.NeutralToneMapping;                // keeps base colours true
    r.toneMappingExposure = opts.exposure || 0.86;       // lowered
    r.shadowMap.enabled = opts.shadows !== false;
    r.shadowMap.type = shadowType(opts.shadowType);      // default 'pcf'. r187: PCFSoftShadowMap is retired
    r.shadowMap.autoUpdate = false;                      // the shadow is drawn once: call redrawShadows after a change
    r.shadowMap.needsUpdate = true;
    return r;
  }
  function redrawShadows(renderer) { renderer.shadowMap.needsUpdate = true; }
  /* the shadow types three.js r187 has: 'pcf' (the default: filtered, soft by the key light's radius),
     'vsm' (softer and wider, can leak light under thin things), 'basic' (hard edge, cheapest).
     makeRenderer(canvas, { shadowType: 'vsm' }); the size of the map is keyLight's { mapSize: 2048 }. */
  function shadowType(name) {
    if (typeof name === 'number') return name;
    return { pcf: T.PCFShadowMap, vsm: T.VSMShadowMap, basic: T.BasicShadowMap }[name || 'pcf'] || T.PCFShadowMap;
  }

  /* ---------- environment: what the steel reflects ----------
     'studio' = a neutral photo studio (model height), 'hall' = a bright empty hall (eye-level stops). Both
     are Poly Haven pictures (CC0) kept in frontend/vendor/polyhaven/. If a file cannot be read, the room made
     in code is used and the promise still resolves (fallback: true). */
  var ENV = { studio: { file: 'polyhaven/studio_small_08_1k.hdr', intensity: 0.6 }, hall: { file: 'polyhaven/empty_warehouse_01_1k.hdr', intensity: 0.65 } };
  var envCache = new WeakMap();
  function loadEnvironment(renderer, scene, name, opts) {
    opts = opts || {};
    var e = ENV[name];
    if (!e) return Promise.reject(new Error("look.loadEnvironment: name must be 'studio' or 'hall', not " + name));
    var perRenderer = envCache.get(renderer); if (!perRenderer) { perRenderer = {}; envCache.set(renderer, perRenderer); }
    function apply(entry) {
      scene.environment = entry.texture;
      scene.environmentIntensity = opts.intensity == null ? e.intensity : opts.intensity;
      if (opts.background) { scene.background = entry.texture; scene.backgroundBlurriness = 0.5; }
      return { name: name, texture: entry.texture, fallback: entry.fallback };
    }
    if (!perRenderer[name]) {
      perRenderer[name] = new Promise(function (resolve) {
        var pm = new T.PMREMGenerator(renderer);
        new T.HDRLoader().load(VENDOR + e.file, function (hdr) {
          hdr.mapping = T.EquirectangularReflectionMapping;
          var tex = pm.fromEquirectangular(hdr).texture; hdr.dispose(); pm.dispose();
          resolve({ texture: tex, fallback: false });
        }, undefined, function () {
          console.warn('look.js: environment picture not loaded, using the room made in code: ' + e.file);
          var tex = pm.fromScene(new T.RoomEnvironment(), 0.04).texture; pm.dispose();
          resolve({ texture: tex, fallback: true });
        });
      });
    }
    return perRenderer[name].then(apply);
  }

  /* ---------- light ----------
     One soft warm key with the drawn-once shadow, a sky-and-ground fill, and (model height) three weak fills
     without shadows. bounds = the ground rectangle the shadow must cover, {x0, x1, z0, z1}. */
  function keyLight(scene, opts) {
    opts = opts || {};
    var b = opts.bounds || { x0: -100, x1: 96, z0: -58, z1: 78 };
    var cx = (b.x0 + b.x1) / 2, cz = (b.z0 + b.z1) / 2, half = Math.hypot(b.x1 - b.x0, b.z1 - b.z0) / 2;
    var from = opts.from || [-0.52, 0.76, 0.61];          // direction to the light: from the south-west, high
    var n = Math.hypot(from[0], from[1], from[2]), dist = half * 2.2;
    var key = new T.DirectionalLight(opts.color == null ? 0xfff1dc : opts.color, opts.intensity == null ? 2.1 : opts.intensity);
    key.position.set(cx + from[0] / n * dist, from[1] / n * dist, cz + from[2] / n * dist); key.target.position.set(cx, 0, cz);
    key.castShadow = opts.shadows !== false;
    var s = key.shadow, size = opts.mapSize || 4096;
    s.mapSize.set(size, size); s.camera.left = -half; s.camera.right = half; s.camera.top = half; s.camera.bottom = -half; s.camera.near = dist * 0.1; s.camera.far = dist * 2.2;
    s.bias = -0.0006; s.normalBias = Math.max(0.02, half / 600); s.radius = opts.radius == null ? 5 : opts.radius; s.blurSamples = 16;
    scene.add(key); scene.add(key.target);
    var hemi = new T.HemisphereLight(0xf4f6ff, 0x9d948a, opts.fill == null ? 0.34 : opts.fill); scene.add(hemi);
    var fills = [];
    if (opts.fills !== false) [[0.55, 0.9, 0.27, 0.30, 0xe8f0ff], [-0.13, 0.86, -0.49, 0.26, 0xffffff], [0.14, 0.84, 0.52, 0.24, 0xffffff]].forEach(function (f) {
      var l = new T.DirectionalLight(f[4], f[3] * (opts.fillScale == null ? 1 : opts.fillScale)); l.position.set(cx + f[0] * dist, f[1] * dist, cz + f[2] * dist); l.target.position.set(cx, 0, cz); scene.add(l); scene.add(l.target); fills.push(l);
    });
    return { key: key, hemi: hemi, fills: fills };
  }
  /* a lamp inside a hall, for an eye-level stop: a weak warm point of light without a shadow.
     pos = [x, y, z]; opts = { intensity (candela, default 40), reach (metres, default 16), color }.
     Use two or three at most: every lamp is worked out for every lit point of the picture. */
  function lamp(scene, pos, opts) {
    opts = opts || {};
    var l = new T.PointLight(opts.color == null ? 0xffe6c4 : opts.color, opts.intensity == null ? 40 : opts.intensity, opts.reach == null ? 16 : opts.reach, 2);
    l.position.set(pos[0], pos[1], pos[2]); l.castShadow = false; l.name = 'lamp';
    if (scene) scene.add(l);
    return l;
  }

  /* a soft round shadow for something that moves (tanker, pallet, person): the drawn-once shadow does not
     follow it. Lies flat just above the floor; add it to the moving group at y = 0.02 above the ground.
     rx, rz = half sizes in metres. Moving things should not cast into the shadow map (castShadow = false). */
  var blotGeo = null;
  function contactShadow(rx, rz, opacity) {
    if (!blotGeo) { blotGeo = new T.PlaneGeometry(2, 2); blotGeo.rotateX(-Math.PI / 2); }
    var m = materials().contactShadow;
    if (opacity != null && opacity !== 1) { m = m.clone(); m.opacity = opacity; }
    var mesh = new T.Mesh(blotGeo, m); mesh.scale.set(rx * 1.35, 1, (rz == null ? rx : rz) * 1.35); mesh.position.y = 0.02; mesh.renderOrder = 2;
    mesh.castShadow = false; mesh.receiveShadow = false;
    return mesh;
  }

  /* text lying on the ground, engraved style: hall names on the plate, the aisle letters of the cold store.
     width in metres; the plane is 8 times as wide as high unless opts.square (one large letter). */
  function groundText(text, width, opts) {
    opts = opts || {};
    var sq = !!opts.square, c = document.createElement('canvas'); c.width = sq ? 256 : 1024; c.height = sq ? 256 : 128;
    var g = c.getContext('2d'), px = sq ? 210 : 74, font = function (n) { g.font = (opts.weight || 600) + ' ' + n + 'px "Segoe UI", system-ui, sans-serif'; if (!sq) { try { g.letterSpacing = Math.round(14 * n / 74) + 'px'; } catch (e) { /* older browsers: no spacing */ } } };
    font(px); g.textAlign = 'center'; g.textBaseline = 'middle';
    /* a long name is written smaller so that its first and last letters stay on the plane */
    var wide = g.measureText(text).width, room = c.width - 48;
    if (!sq && wide > room) font(Math.floor(px * room / wide));
    var x = c.width / 2, y = c.height / 2 + (sq ? 12 : 0);
    g.fillStyle = 'rgba(255,255,255,.9)'; g.fillText(text, x + 2, y + 3); g.fillStyle = opts.color || 'rgba(92,84,74,.92)'; g.fillText(text, x, y);
    var t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8;
    var geo = new T.PlaneGeometry(width, sq ? width : width / 8); geo.rotateX(-Math.PI / 2);
    var mesh = new T.Mesh(geo, new T.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, toneMapped: false })); mesh.renderOrder = 1;
    return mesh;
  }

  /* put a camera on a stop of plan.js. On a screen narrower than 16:9 the view is widened so that the sides
     of the 16:9 picture stay in frame. */
  function applyStop(camera, stop, aspect) {
    aspect = aspect || camera.aspect || 16 / 9;
    var fov = stop.fov;
    if (aspect < 16 / 9) fov = 2 * Math.atan(Math.tan(stop.fov * Math.PI / 360) * (16 / 9) / aspect) * 180 / Math.PI;
    camera.fov = fov; camera.aspect = aspect; camera.near = stop.near || 0.1; camera.far = stop.far || 900;
    camera.position.set(stop.pos[0], stop.pos[1], stop.pos[2]); camera.lookAt(stop.target[0], stop.target[1], stop.target[2]);
    camera.updateProjectionMatrix(); camera.updateMatrixWorld();
    return camera;
  }

  D.look = {
    palette: palette, css: css, setCssVariables: setCssVariables, vendor: VENDOR,
    materials: materials, get mat() { return materials(); }, brushed: brushed, floorFor: floorFor, ready: ready,
    makeRenderer: makeRenderer, redrawShadows: redrawShadows, loadEnvironment: loadEnvironment, environments: ENV,
    keyLight: keyLight, lamp: lamp, shadowTypes: ['pcf', 'vsm', 'basic'], contactShadow: contactShadow, groundText: groundText, applyStop: applyStop,
    background: palette.table, exposure: 0.86
  };
})();
