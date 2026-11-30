/* Map icon samples: three looks (A, B, C) for the animated map. Samples only, nothing here is used by the live pages.
   window.MAPICONS.icon(look, type, state, color, flip, scale) -> self-contained SVG string
   window.MAPICONS.size(look, type) -> {w,h}  (places 48x48, vehicles 64x40 facing right)
   looks: 'A' same family as the simulator, 'B' illustrated pictograms, 'C' badges
   types: farm, dairy, retail, logistics, manufacturer, exit, exitship (ship for a port or ferry exit), tanker, truck
   states: normal, lit (alarm touched a place), recall (truck with recalled lots), dim
   color: optional hex, used by trucks (their customer's colour)
   flip: true draws the mirrored variant (vehicle travelling west); scale: multiplies width and height (use 2 for sharp canvas icons) */
(function () {
  var RED = '#D13438', ORANGE = '#C2620A', GREY = '#9AA6B8', INK = '#16202F', PALE = '#FDECEC', PALE_A = '#FFF1E0';
  /* the twin's map (twin.html, look C): the White Tile page's palette (#205) for farm, customers, ways out and lab; the tanker keeps the farm's colour */
  var COL = { farm: '#2F6B5A', dairy: '#0F6CBD', logistics: '#475569', retail: '#3F6FA0', manufacturer: '#0F766E',
    exit: '#64748B', exitship: '#64748B', tanker: '#2F6B5A', truck: '#6B4FBB', lab: '#0F1720' };
  var VEH = { tanker: 1, truck: 1 };

  function hex(h) { h = h.replace('#', ''); return [parseInt(h.substr(0, 2), 16), parseInt(h.substr(2, 2), 16), parseInt(h.substr(4, 2), 16)]; }
  function rgb(a) { return '#' + a.map(function (v) { v = Math.max(0, Math.min(255, Math.round(v))); return (v < 16 ? '0' : '') + v.toString(16); }).join('').toUpperCase(); }
  function shade(h, f) { return rgb(hex(h).map(function (v) { return v * f; })); }
  function tint(h, w) { return rgb(hex(h).map(function (v) { return v + (255 - v) * w; })); }

  function wrap(w, h, inner, state, scale, flip) {
    var k = scale || 1, g = inner;
    if (flip) g = '<g transform="translate(' + w + ' 0) scale(-1 1)">' + g + '</g>';
    if (state === 'dim') g = '<g opacity=".45">' + g + '</g>';
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + (w * k) + '" height="' + (h * k) + '" viewBox="0 0 ' + w + ' ' + h + '">' + g + '</svg>';
  }
  function shadow(cx, cy, rx, ry) { return '<ellipse cx="' + cx + '" cy="' + cy + '" rx="' + rx + '" ry="' + ry + '" fill="' + INK + '" opacity=".18"/>'; }
  function edge(sil) { return '<g fill="#fff" stroke="#fff" stroke-width="5" stroke-linejoin="round">' + sil + '</g>'; }
  function bang(cx, cy, r, fill) {
    return '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="' + fill + '" stroke="#fff" stroke-width="2"/>' +
      '<rect x="' + (cx - 1.4) + '" y="' + (cy - r * .58) + '" width="2.8" height="' + (r * .72) + '" rx="1.4" fill="#fff"/>' +
      '<circle cx="' + cx + '" cy="' + (cy + r * .46) + '" r="1.6" fill="#fff"/>';
  }

  /* ================= LOOK A: the simulator's own drawings on a white plate ================= */
  var SRC = {
    farm: { w: 134, h: 84, cx: 1, cy: -2, s: '<polygon class="b" points="-66,-6 -20,-44 26,-6"/><rect class="b" x="-58" y="-6" width="76" height="46"/><rect class="b" x="-20" y="8" width="18" height="32"/><rect class="b" x="30" y="-12" width="38" height="52" rx="4"/><path class="s" d="M30 8H68"/><rect class="t" x="40" y="14" width="18" height="20" rx="2"/>' },
    dairy: { w: 124, h: 84, cx: 0, cy: -2, s: '<rect class="b" x="38" y="-44" width="16" height="48"/><rect class="b" x="-62" y="-8" width="124" height="48"/><polygon class="t" points="-62,-8 -62,-30 -30,-8 -30,-30 2,-8 2,-30 34,-8"/><polygon class="b" points="-62,-8 -62,-30 -30,-8 -30,-30 2,-8 2,-30 34,-8"/><rect class="b" x="-14" y="14" width="28" height="26"/>' },
    manufacturer: { w: 124, h: 84, cx: 0, cy: -2, s: '<g transform="scale(-1 1)"><rect class="b" x="38" y="-44" width="16" height="48"/><rect class="b" x="-62" y="-8" width="124" height="48"/><polygon class="t" points="-62,-8 -62,-30 -30,-8 -30,-30 2,-8 2,-30 34,-8"/><polygon class="b" points="-62,-8 -62,-30 -30,-8 -30,-30 2,-8 2,-30 34,-8"/><rect class="b" x="-14" y="14" width="28" height="26"/></g>' },
    retail: { w: 132, h: 76, cx: 0, cy: 2, s: '<rect class="b" x="-58" y="-16" width="116" height="56"/><rect class="b" x="-66" y="-36" width="33" height="20"/><rect class="t" x="-33" y="-36" width="33" height="20"/><rect class="b" x="0" y="-36" width="33" height="20"/><rect class="t" x="33" y="-36" width="33" height="20"/><rect class="b" x="6" y="8" width="44" height="32"/><rect class="t" x="-46" y="-2" width="38" height="26"/>' },
    logistics: { w: 110, h: 80, cx: 0, cy: 0, s: '<rect class="b" x="-55" y="-40" width="110" height="80"/><rect class="t" x="-55" y="-40" width="110" height="18"/><rect class="b" x="-43" y="-4" width="26" height="44"/><rect class="b" x="-13" y="-4" width="26" height="44"/><rect class="b" x="17" y="-4" width="26" height="44"/>' },
    exit: { w: 118, h: 76, cx: 7, cy: 0, s: '<circle class="b" cx="-14" cy="0" r="38"/><ellipse class="s" cx="-14" cy="0" rx="16" ry="38"/><path class="s" d="M-52 0H24M-46-18H18M-46 18H18"/><path class="f" d="M30-14l36 14-36 14z"/>' },
    tanker: { w: 144, h: 56, cx: 0, cy: 1.5, s: '<rect class="b" x="-72" y="-26" width="96" height="40" rx="20"/><rect class="t" x="-72" y="-26" width="96" height="40" rx="20"/><path class="b" d="M30-12h24l18 14v12H30z"/><circle class="w" cx="-48" cy="20" r="9"/><circle class="w" cx="-6" cy="20" r="9"/><circle class="w" cx="52" cy="20" r="9"/>' },
    truck: { w: 140, h: 59, cx: 0, cy: 1.5, s: '<rect class="b" x="-72" y="-30" width="88" height="46" rx="4"/><rect class="t" x="-72" y="-30" width="88" height="46" rx="4"/><path class="b" d="M22-14h26l20 16v14H22z"/><circle class="w" cx="-48" cy="20" r="9"/><circle class="w" cx="-14" cy="20" r="9"/><circle class="w" cx="46" cy="20" r="9"/>' }
  };
  SRC.exitship = SRC.exit;
  function skin(s, C, sw) {
    return s.replace(/class="b"/g, 'fill="#fff" stroke="' + C + '" stroke-width="' + sw + '" stroke-linejoin="round"')
      .replace(/class="t"/g, 'fill="' + C + '" fill-opacity=".17"')
      .replace(/class="s"/g, 'fill="none" stroke="' + C + '" stroke-width="' + sw + '" stroke-linecap="round"')
      .replace(/class="f"/g, 'fill="' + C + '"')
      .replace(/class="w"/g, 'fill="#fff" stroke="' + C + '" stroke-width="' + sw + '"');
  }
  function lookA(type, st, color) {
    var veh = VEH[type], C = st === 'dim' ? GREY : (st === 'lit' || st === 'recall') ? RED : (type === 'truck' ? (color || COL.truck) : COL[type]);
    var g = SRC[type], W = veh ? 64 : 48, H = veh ? 40 : 48, out = '', plate;
    var box = veh ? [58, 30] : [31, 27];
    var s = Math.min(box[0] / g.w, box[1] / g.h);
    if (veh) s = Math.min(46 / g.w, 21 / g.h);
    var sw = (2.1 / s).toFixed(2);
    if (veh) {
      out += shadow(32, 37.5, 24, 2.6) + '<rect x="1" y="1" width="62" height="36" rx="12" fill="#fff"/>' +
        '<rect x="4.25" y="4.25" width="55.5" height="29.5" rx="9.5" fill="#fff" stroke="' + C + '" stroke-width="2"/>';
    } else {
      out += shadow(24, 44.5, 18, 3) + '<rect x="2" y="2" width="44" height="44" rx="12.5" fill="#fff"/>' +
        '<rect x="4.25" y="4.25" width="39.5" height="39.5" rx="10" fill="#fff" stroke="' + C + '" stroke-width="2"/>';
    }
    var cx = W / 2, cy = veh ? 19 : 24;
    out += '<g transform="translate(' + cx + ' ' + cy + ') scale(' + s.toFixed(4) + ') translate(' + (-g.cx) + ' ' + (-g.cy) + ')">' + skin(g.s, C, sw) + '</g>';
    if (st === 'lit') out += bang(40, 9, 8, RED);
    if (st === 'recall') out += bang(56, 8.5, 8, ORANGE);
    return { w: W, h: H, svg: out };
  }

  /* ================= LOOK B: illustrated pictograms ================= */
  function pal(type, st, color) {
    var c = st === 'dim' ? GREY : (st === 'lit' || st === 'recall') ? RED : (type === 'truck' ? (color || COL.truck) : COL[type]);
    return { c: c, d: shade(c, .72), l: tint(c, .62) };
  }
  var B = {};
  B.farm = function (p) {
    var c = p.c, d = p.d, dk = '#2F3A4B';
    var sil = '<path d="M3 21 L18 6 L33 21 Z"/><rect x="4" y="19" width="28" height="21" rx="2"/><rect x="22" y="27" width="18" height="11.5" rx="4.5"/><rect x="36" y="24" width="10" height="10" rx="4"/><rect x="23" y="36" width="16" height="5"/>';
    var art = '<path d="M3.5 20.5 L18 7.5 L32.5 20.5 Z" fill="' + d + '" stroke="' + d + '" stroke-width="3" stroke-linejoin="round"/>' +
      '<circle cx="18" cy="14.5" r="2.4" fill="#fff"/>' +
      '<rect x="4" y="19.5" width="28" height="20.5" rx="2" fill="' + c + '"/>' +
      '<rect x="9" y="26.5" width="13" height="13.5" rx="1.5" fill="#fff"/>' +
      '<path d="M11.2 28.8 L19.8 38 M19.8 28.8 L11.2 38" stroke="' + c + '" stroke-width="2" stroke-linecap="round"/>' +
      /* the cow, in front, facing right */
      '<rect x="22" y="27.5" width="17" height="10.5" rx="5" fill="#C3CEDC"/><rect x="22" y="27.5" width="17" height="7.5" rx="3.75" fill="#fff"/>' +
      '<path d="M22.6 30 Q19.5 31 19.6 35.6" fill="none" stroke="' + dk + '" stroke-width="2" stroke-linecap="round"/>' +
      '<ellipse cx="27.5" cy="31.2" rx="3.2" ry="2.3" fill="' + dk + '"/><ellipse cx="34.6" cy="33" rx="2.7" ry="1.9" fill="' + dk + '"/>' +
      '<rect x="36" y="24.8" width="9.6" height="9.4" rx="3.8" fill="#fff"/><ellipse cx="37.4" cy="25" rx="2.6" ry="1.5" transform="rotate(-30 37.4 25)" fill="' + dk + '"/><ellipse cx="39.8" cy="28" rx="2.1" ry="2" fill="' + dk + '"/>' +
      '<rect x="41" y="30" width="4.6" height="4.2" rx="1.9" fill="#E7B7C1"/><circle cx="42.6" cy="32.2" r=".8" fill="' + dk + '"/><circle cx="44.2" cy="32.2" r=".8" fill="' + dk + '"/>' +
      '<rect x="23.5" y="36.5" width="2.6" height="4.5" rx="1" fill="' + dk + '"/><rect x="27" y="36.5" width="2.6" height="4.5" rx="1" fill="' + dk + '"/>' +
      '<rect x="33.5" y="36.5" width="2.6" height="4.5" rx="1" fill="' + dk + '"/><rect x="36.8" y="36.5" width="2.6" height="4.5" rx="1" fill="' + dk + '"/>';
    return [sil, art];
  };
  B.dairy = function (p) {
    var c = p.c, d = p.d, l = p.l;
    var sil = '<rect x="4" y="14" width="27" height="26" rx="2"/><rect x="32" y="9" width="7" height="31" rx="3.5"/><rect x="40" y="15" width="6.5" height="25" rx="3.2"/>';
    var art = '<rect x="4" y="22" width="27" height="18" rx="1.5" fill="' + c + '"/>' +
      '<path d="M4.8 22.5 V15 L12.4 22.5 V15 L20 22.5 V15 L30.2 22.5 Z" fill="' + d + '" stroke="' + d + '" stroke-width="1.6" stroke-linejoin="round"/>' +
      '<rect x="32.2" y="9" width="7" height="31" rx="3.5" fill="' + l + '"/><rect x="40" y="15" width="6.4" height="25" rx="3.2" fill="' + l + '"/>' +
      '<rect x="32.2" y="20" width="7" height="2.6" fill="' + d + '"/><rect x="40" y="26" width="6.4" height="2.6" fill="' + d + '"/>' +
      '<rect x="34" y="12" width="1.8" height="20" rx=".9" fill="#fff"/><rect x="41.6" y="18" width="1.6" height="14" rx=".8" fill="#fff"/>' +
      '<path d="M17.5 25.5 C17.5 25.5 23 30.8 23 34 A5.5 5.5 0 0 1 12 34 C12 30.8 17.5 25.5 17.5 25.5Z" fill="#fff"/>';
    return [sil, art];
  };
  B.retail = function (p) {
    var c = p.c, d = p.d, art = '', i, sil = '<rect x="5" y="11" width="38" height="10" rx="1.5"/><rect x="7" y="19" width="34" height="21" rx="1.5"/>';
    art += '<rect x="7" y="19.5" width="34" height="20.5" rx="1.5" fill="' + d + '"/>';
    for (i = 0; i < 6; i++) {
      var x = 5 + i * 6.333, f = i % 2 ? '#fff' : c;
      art += '<rect x="' + x.toFixed(2) + '" y="11" width="6.4" height="9" fill="' + f + '"' + (i === 0 || i === 5 ? ' rx="1.5"' : '') + '/>' +
        '<circle cx="' + (x + 3.17).toFixed(2) + '" cy="20" r="3.17" fill="' + f + '"/>';
      sil += '<circle cx="' + (x + 3.17).toFixed(2) + '" cy="20" r="3.17"/>';
    }
    art += '<rect x="9.5" y="26.5" width="9" height="8.5" rx="1.5" fill="#fff"/><rect x="29.5" y="26.5" width="9" height="8.5" rx="1.5" fill="#fff"/>' +
      '<rect x="20.5" y="27" width="7" height="13" rx="1.5" fill="' + c + '"/><circle cx="25.6" cy="34" r="1" fill="#fff"/>';
    return [sil, art];
  };
  B.logistics = function (p) {
    var c = p.c, d = p.d;
    var sil = '<path d="M2.5 19 L24 8 L45.5 19 Z"/><rect x="4" y="17" width="40" height="24" rx="2"/><rect x="29" y="38" width="16" height="4"/>';
    var art = '<rect x="4" y="17.5" width="40" height="22.5" rx="2" fill="' + c + '"/>' +
      '<path d="M3.2 19.6 L24 9 L44.8 19.6 Z" fill="' + d + '" stroke="' + d + '" stroke-width="2.4" stroke-linejoin="round"/>' +
      '<rect x="8" y="22.5" width="20" height="17.5" rx="1.2" fill="' + d + '"/>' +
      '<rect x="9.8" y="26.4" width="16.4" height="2" rx="1" fill="#fff"/><rect x="9.8" y="31" width="16.4" height="2" rx="1" fill="#fff"/><rect x="9.8" y="35.6" width="16.4" height="2" rx="1" fill="#fff"/>' +
      '<rect x="29.5" y="38.6" width="15" height="2.4" rx="1" fill="' + d + '"/>' +
      '<rect x="30.5" y="31.5" width="6.4" height="7" rx="1" fill="#fff"/><rect x="37.6" y="31.5" width="6" height="7" rx="1" fill="#fff"/><rect x="34" y="24.5" width="6.4" height="7" rx="1" fill="#fff"/>' +
      '<rect x="32.6" y="35" width="2.2" height="1.8" fill="' + c + '"/><rect x="39.4" y="35" width="2.2" height="1.8" fill="' + c + '"/><rect x="36.1" y="28" width="2.2" height="1.8" fill="' + c + '"/>';
    return [sil, art];
  };
  B.manufacturer = function (p) {
    var c = p.c, d = p.d, cheese = '#FFE9A3';
    var sil = '<rect x="4" y="14" width="32" height="26" rx="2"/><rect x="31" y="6" width="8" height="18" rx="2"/><path d="M26 41.5 L45 41.5 L45 29 Z"/>';
    var art = '<rect x="31.2" y="6.5" width="7.6" height="17" rx="1.6" fill="' + d + '"/><rect x="31.2" y="10.5" width="7.6" height="2.6" fill="#fff"/>' +
      '<rect x="4" y="22" width="32" height="18" rx="1.5" fill="' + c + '"/>' +
      '<path d="M4.8 22.5 V15 L12.4 22.5 V15 L20 22.5 V15 L27.6 22.5 V15 L35.2 22.5 Z" fill="' + d + '" stroke="' + d + '" stroke-width="1.6" stroke-linejoin="round"/>' +
      '<rect x="8" y="27" width="6" height="5" rx="1" fill="#fff"/><rect x="17" y="27" width="6" height="5" rx="1" fill="#fff"/>' +
      '<path d="M26.6 41 L44.4 41 L44.4 29.8 Z" fill="' + cheese + '" stroke="' + cheese + '" stroke-width="1.4" stroke-linejoin="round"/>' +
      '<circle cx="40.6" cy="36.8" r="1.9" fill="' + d + '"/><circle cx="34.6" cy="38.7" r="1.6" fill="' + d + '"/><circle cx="41" cy="32.8" r="1.2" fill="' + d + '"/>';
    return [sil, art];
  };
  B.exit = function (p) {
    var c = p.c, d = p.d;
    var sil = '<rect x="7" y="8" width="34" height="24" rx="5"/><rect x="21" y="30" width="6" height="11"/><rect x="15" y="38" width="18" height="4" rx="1.5"/>';
    var art = '<rect x="21.5" y="30" width="5" height="10" fill="' + d + '"/><rect x="15" y="38.5" width="18" height="3.5" rx="1.5" fill="' + d + '"/>' +
      '<rect x="7" y="8" width="34" height="24" rx="5" fill="' + c + '"/>' +
      '<rect x="7" y="25" width="34" height="7" rx="3.5" fill="' + d + '" opacity=".0"/>' +
      '<rect x="12" y="17.2" width="15" height="5.6" rx="1.8" fill="#fff"/><path d="M25.5 12.2 L35.5 20 L25.5 27.8 Z" fill="#fff" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>';
    return [sil, art];
  };
  B.exitship = function (p) {
    var c = p.c, d = p.d, l = p.l;
    var sil = '<path d="M5 30 H43 L37.5 39.5 H10.5 Z"/><rect x="7.5" y="13" width="24" height="18"/><rect x="32" y="11" width="9" height="20"/>';
    var art = '<rect x="7.5" y="22" width="7.5" height="8" fill="' + c + '"/><rect x="15.8" y="22" width="7.5" height="8" fill="' + c + '"/><rect x="24.1" y="22" width="7.5" height="8" fill="' + c + '"/>' +
      '<rect x="11.5" y="13.8" width="7.5" height="7.4" fill="' + l + '"/><rect x="19.8" y="13.8" width="7.5" height="7.4" fill="' + l + '"/>' +
      '<rect x="32.5" y="15.5" width="8.5" height="14.5" rx="1.5" fill="#fff"/><rect x="34" y="18.5" width="5.5" height="3" rx=".8" fill="' + d + '"/><rect x="34.5" y="11" width="4.5" height="5" rx="1" fill="' + c + '"/>' +
      '<path d="M5.4 30.4 H42.6 L37.3 39 H10.7 Z" fill="' + d + '" stroke="' + d + '" stroke-width="1.6" stroke-linejoin="round"/>' +
      '<rect x="8.6" y="32.2" width="30.8" height="1.9" rx=".95" fill="#fff"/>';
    return [sil, art];
  };
  function wheels(xs, y) {
    return xs.map(function (x) { return '<circle cx="' + x + '" cy="' + y + '" r="5" fill="#2B3544"/><circle cx="' + x + '" cy="' + y + '" r="1.9" fill="#AEB9C9"/>'; }).join('');
  }
  B.tanker = function (p) {
    var c = p.c, d = p.d;
    var sil = '<rect x="3" y="7" width="40" height="21" rx="10.5"/><path d="M44 13 H52.5 L60 21 V29.5 H44 Z"/><rect x="4" y="25" width="55" height="6" rx="2"/><circle cx="12" cy="31.5" r="5"/><circle cx="25" cy="31.5" r="5"/><circle cx="50" cy="31.5" r="5"/>';
    var art = '<rect x="4" y="26" width="55" height="4.4" rx="2" fill="#3A4658"/>' +
      '<rect x="3" y="7" width="40" height="21" rx="10.5" fill="#F4F7FB"/>' +
      '<path d="M3 17.5 A10.5 10.5 0 0 0 13.5 28 H32.5 A10.5 10.5 0 0 0 43 17.5 Q23 22.5 3 17.5Z" fill="#C9D3E0"/>' +
      '<rect x="9" y="10.4" width="27" height="2.6" rx="1.3" fill="#fff"/>' +
      '<path d="M44.8 14 H52 L59 21.4 V28.6 H44.8 Z" fill="' + c + '" stroke="' + c + '" stroke-width="2" stroke-linejoin="round"/>' +
      '<path d="M47.4 16.4 H51.2 L55.8 21.4 H47.4 Z" fill="#E3F1F6"/><rect x="45" y="26" width="14.5" height="3.2" rx="1" fill="' + d + '"/>' +
      wheels([12, 25, 50], 31.5);
    return [sil, art];
  };
  B.truck = function (p) {
    var c = p.c, d = p.d, ck = '#3A4658', s = '';
    var sil = '<rect x="3" y="5" width="39" height="24" rx="3"/><path d="M44 12 H52.5 L60 20 V29.5 H44 Z"/><rect x="4" y="26" width="55" height="6" rx="2"/><circle cx="12" cy="32" r="5"/><circle cx="24" cy="32" r="5"/><circle cx="50" cy="32" r="5"/>';
    [0, 60, 120].forEach(function (a) { s += '<path d="M22.5 8.8 V20.2" stroke="#fff" stroke-width="2" stroke-linecap="round" transform="rotate(' + a + ' 22.5 14.5)"/>'; });
    var art = '<rect x="4" y="27" width="55" height="4" rx="2" fill="#2B3544"/>' +
      '<rect x="3" y="5" width="39" height="24" rx="3" fill="' + c + '"/>' +
      '<path d="M3 24 H42 V26 A3 3 0 0 1 39 29 H6 A3 3 0 0 1 3 26Z" fill="' + d + '"/>' + s +
      '<path d="M44.8 13 H52 L59 20.4 V28.6 H44.8 Z" fill="' + ck + '" stroke="' + ck + '" stroke-width="2" stroke-linejoin="round"/>' +
      '<path d="M47.4 15.4 H51.2 L55.8 20.4 H47.4 Z" fill="#AFC3DA"/>' +
      wheels([12, 24, 50], 32);
    return [sil, art];
  };
  function lookB(type, st, color) {
    var veh = VEH[type], p = pal(type, st, color), a = B[type](p), W = veh ? 64 : 48, H = veh ? 40 : 48, out;
    out = (veh ? shadow(32, 37.5, 25, 2.4) : shadow(24, 43.5, 19, 3.2)) + edge(a[0]) + a[1];
    if (st === 'lit') out += bang(40.5, 8.5, 8, RED);
    if (st === 'recall') out += bang(56, 8.5, 8, ORANGE);
    return { w: W, h: H, svg: out };
  }

  /* ================= LOOK C: badges ================= */
  var CG = {};
  CG.farm = function (c, f) {
    return '<ellipse cx="-11" cy="-3" rx="4.6" ry="2.5" transform="rotate(-25 -11 -3)" fill="' + c + '"/><ellipse cx="11" cy="-3" rx="4.6" ry="2.5" transform="rotate(25 11 -3)" fill="' + c + '"/>' +
      '<path d="M-6.5 -9 Q-7.5 -13.5 -11 -13 M6.5 -9 Q7.5 -13.5 11 -13" fill="none" stroke="' + c + '" stroke-width="2.4" stroke-linecap="round"/>' +
      '<path d="M-7 -9 H7 Q9 -9 9.5 -6 L8 4 Q7 10 0 10 Q-7 10 -8 4 L-9.5 -6 Q-9 -9 -7 -9Z" fill="' + c + '"/>' +
      '<rect x="-5.6" y="2.4" width="11.2" height="6.6" rx="3.3" fill="' + f + '"/><circle cx="-2.4" cy="5.7" r="1.2" fill="' + c + '"/><circle cx="2.4" cy="5.7" r="1.2" fill="' + c + '"/>' +
      '<circle cx="-4.3" cy="-3.4" r="1.8" fill="' + f + '"/><circle cx="4.3" cy="-3.4" r="1.8" fill="' + f + '"/>';
  };
  CG.retail = function (c, f) {
    return '<path d="M-13 -11.5 H-9.5 L-5 6.5 H9" fill="none" stroke="' + c + '" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>' +
      '<polygon points="-7.6,-6.6 13,-6.6 10,3 -5,3" fill="' + c + '" stroke="' + c + '" stroke-width="1.6" stroke-linejoin="round"/>' +
      '<circle cx="-2" cy="10.2" r="2.7" fill="' + c + '"/><circle cx="8" cy="10.2" r="2.7" fill="' + c + '"/>';
  };
  CG.logistics = function (c, f) {
    var s = '';
    [[-11.5, 3], [1, 3], [-5.25, -7.5]].forEach(function (b) {
      s += '<rect x="' + b[0] + '" y="' + b[1] + '" width="10.5" height="9.5" rx="1.6" fill="' + c + '"/><rect x="' + (b[0] + 4.2) + '" y="' + b[1] + '" width="2.2" height="3.6" fill="' + f + '"/>';
    });
    return s;
  };
  CG.manufacturer = function (c, f) {
    return '<path d="M-11 8.5 L11 8.5 L11 -7Z" fill="' + c + '" stroke="' + c + '" stroke-width="2" stroke-linejoin="round"/>' +
      '<circle cx="6" cy="3.2" r="2.2" fill="' + f + '"/><circle cx="-1.5" cy="6" r="1.7" fill="' + f + '"/>';
  };
  CG.exit = function (c, f) {
    return '<path d="M-3 -11 H-11.5 V11 H-3" fill="none" stroke="' + c + '" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>' +
      '<path d="M-6 0 H7" stroke="' + c + '" stroke-width="3" stroke-linecap="round"/><path d="M5 -7.4 L14 0 L5 7.4Z" fill="' + c + '" stroke="' + c + '" stroke-width="2" stroke-linejoin="round"/>';
  };
  CG.exitship = function (c, f) {
    return '<path d="M-14 3.5 H14 L9.5 11 H-9.5Z" fill="' + c + '" stroke="' + c + '" stroke-width="1.6" stroke-linejoin="round"/>' +
      '<rect x="-12.5" y="-3.6" width="6.4" height="6" fill="' + c + '"/><rect x="-5.2" y="-3.6" width="6.4" height="6" fill="' + c + '"/><rect x="-8.9" y="-10.4" width="6.4" height="6" fill="' + c + '"/>' +
      '<rect x="3" y="-8" width="9.5" height="11" rx="1.4" fill="' + c + '"/><rect x="4.8" y="-5.2" width="5.9" height="2.6" fill="' + f + '"/>';
  };
  /* the contract laboratory: a flask (look C only; looks A and B draw it as look C) */
  CG.lab = function (c, f) {
    return '<path d="M-2.8 -11.5 V-3.6 L-10.2 8 Q-11.6 11 -8.2 11 H8.2 Q11.6 11 10.2 8 L2.8 -3.6 V-11.5" fill="none" stroke="' + c + '" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>' +
      '<path d="M-5.4 -12.2 H5.4" stroke="' + c + '" stroke-width="2.8" stroke-linecap="round"/>' +
      '<path d="M-6.6 2.6 H6.6 L10.2 8 Q11.6 11 8.2 11 H-8.2 Q-11.6 11 -10.2 8Z" fill="' + c + '"/>' +
      '<circle cx="-2.4" cy="6.4" r="1.5" fill="' + f + '"/><circle cx="3" cy="8" r="1.1" fill="' + f + '"/>';
  };
  function lookC(type, st, color) {
    var veh = VEH[type], out = '', c, f, W = veh ? 64 : 48, H = veh ? 40 : 48;
    if (!veh) {
      var ring = COL[type], fill = '#fff', gl = ring;
      if (st === 'lit') { ring = RED; fill = PALE; gl = RED; }
      if (st === 'follow') { ring = ORANGE; fill = PALE_A; gl = ORANGE; } /* followed lot: the page's amber */
      if (st === 'dim') { ring = gl = GREY; }
      if (type === 'dairy') {
        var bf = st === 'lit' ? PALE : st === 'follow' ? PALE_A : st === 'dim' ? '#fff' : COL.dairy, g = st === 'lit' ? RED : st === 'follow' ? ORANGE : st === 'dim' ? GREY : '#fff';
        out += shadow(24, 46, 17, 2.2) + '<rect x="0.5" y="0.5" width="47" height="47" rx="14.5" fill="#fff"/>';
        if (st === 'normal') out += '<rect x="3" y="3" width="42" height="42" rx="12" fill="' + bf + '"/>';
        else out += '<rect x="4.75" y="4.75" width="38.5" height="38.5" rx="10.25" fill="' + bf + '" stroke="' + g + '" stroke-width="3.5"/>';
        out += '<g transform="translate(24 24)"><path d="M-15 8 V0 L-8.5 8 V0 L-2 8Z" fill="' + g + '" stroke="' + g + '" stroke-width="1.4" stroke-linejoin="round"/>' +
          '<rect x="-15" y="8" width="30" height="11" rx="1.6" fill="' + g + '"/>' +
          '<rect x="-11" y="11.6" width="5" height="4.6" fill="' + bf + '"/><rect x="-2.5" y="11.6" width="5" height="4.6" fill="' + bf + '"/><rect x="6" y="11.6" width="5" height="4.6" fill="' + bf + '"/>' +
          '<path d="M9 -17 C9 -17 15.5 -9.5 15.5 -5.5 A6.5 6.5 0 0 1 2.5 -5.5 C2.5 -9.5 9 -17 9 -17Z" fill="' + g + '"/></g>';
      } else {
        out += shadow(24, 45.5, 16, 2.5) + '<circle cx="24" cy="23.5" r="22.5" fill="#fff"/>' +
          '<circle cx="24" cy="23.5" r="18.25" fill="' + fill + '" stroke="' + ring + '" stroke-width="3.5"/>' +
          '<g transform="translate(24 23.5)">' + CG[type](gl, fill) + '</g>';
      }
      if (st === 'lit') out += bang(40, 8.5, 8, RED);
      return { w: W, h: H, svg: out };
    }
    c = st === 'dim' ? GREY : st === 'recall' || st === 'lit' ? RED : st === 'follow' ? ORANGE : (type === 'truck' ? (color || COL.truck) : COL.tanker);
    var rec = (st === 'recall' || st === 'lit'), fol = (st === 'follow'), body = rec ? RED : fol ? ORANGE : '#fff', gl = (rec || fol) ? '#fff' : c;
    out += shadow(32, 37.5, 24, 2.4) + '<rect x="0.5" y="3" width="63" height="34" rx="17" fill="#fff"/>' +
      '<rect x="4.75" y="7.25" width="54.5" height="25.5" rx="12.75" fill="' + body + '" stroke="' + c + '" stroke-width="3.5"/>';
    var box = type === 'tanker' ? '<rect x="11" y="12" width="27" height="11" rx="5.5" fill="' + gl + '"/>' : '<rect x="10" y="11.5" width="28" height="12" rx="2.6" fill="' + gl + '"/>';
    out += box + '<path d="M40 14 H46.5 L52 19.5 V23 H40Z" fill="' + gl + '" stroke="' + gl + '" stroke-width="1.6" stroke-linejoin="round"/>' +
      '<path d="M42.6 15.8 H46 L48.9 19 H42.6Z" fill="' + body + '"/>';
    [19, 31, 47].forEach(function (x) { out += '<circle cx="' + x + '" cy="26" r="3.1" fill="' + gl + '" stroke="' + body + '" stroke-width="1.3"/>'; });
    if (rec) out += bang(55, 9, 8.5, ORANGE);
    return { w: W, h: H, svg: out };
  }

  function norm(type, st) {
    st = st || 'normal';
    if (VEH[type]) { if (st === 'lit') st = 'recall'; } else if (st === 'recall') st = 'lit';
    return st;
  }
  window.MAPICONS = {
    colors: COL,
    types: ['farm', 'dairy', 'retail', 'logistics', 'manufacturer', 'exit', 'exitship', 'tanker', 'truck', 'lab'],
    size: function (look, type) { return VEH[type] ? { w: 64, h: 40 } : { w: 48, h: 48 }; },
    icon: function (look, type, state, color, flip, scale) {
      var st = norm(type, state), r = (type === 'lab' || look === 'C' || (look !== 'A' && look !== 'B') ? lookC : look === 'A' ? lookA : lookB)(type, st, color);
      return wrap(r.w, r.h, r.svg, st, scale, flip);
    }
  };
})();
