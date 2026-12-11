// VITHOBA · Stone & Inlay, drawn pixel by pixel.
// Every ornament is a small tile painted here one pixel at a time (after the v5.x ornament library on the Pi), then
// shown enlarged by a whole number (--p) with no smoothing, so every pixel stays a crisp square block:
//   the Paithani pallu band (top frieze) · the bead-and-gem rails of the panels · rosettes and rivets at the corners ·
//   Bidri fish-scale inlay inside panels · Hemadpanti star-plan borders at the sides · the meander and rosette rail below.
// Also here: the pixel sky (real sun and moon, dithered) and the dither that turns the orb into pixel art.
(function () {
  'use strict';
  const P = {
    bg: '#070808', stone: '#0b0b0a', stone2: '#050605', panel: '#0e0d0c', panel2: '#15120f', panel3: '#1f1913', field: '#080807',
    dark: '#120d0a', gold: '#d39e46', gold2: '#8b5e29', copper: '#7e4824', ivory: '#f1e3c2', ivory2: '#e0c897',
    pop: '#e6b036', saffron: '#e47a22', teal: '#5fd3d8', teal2: '#277e82', teal3: '#18484e', wine: '#682130',
    line: '#493828', brick: '#98462c', faint: '#6f6857', bidri: '#1c1b19',
  };
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(v => (v + .5) / 16);
  const bay = (x, y) => BAYER[(y & 3) * 4 + (x & 3)];

  // ------------------------------------------------------------------ painting a tile
  function tile(w, h, paint, flip) {      // flip: 'v' mirrors top-bottom, 'h' left-right, 't' swaps x and y (w, h as drawn)
    const c = document.createElement('canvas');
    const tr = flip === 't' || flip === 'th', tw = tr ? h : w, th = tr ? w : h;
    c.width = tw; c.height = th;
    const g = c.getContext('2d');
    const px = (x, y, col) => {
      if (x < 0 || y < 0 || x >= w || y >= h || !col) return;
      let X = x, Y = y;
      if (flip === 'v') Y = h - 1 - y; else if (flip === 'h') X = w - 1 - x; else if (flip === 't') { X = y; Y = x; } else if (flip === 'th') { X = h - 1 - y; Y = x; }
      g.fillStyle = col; g.fillRect(X, Y, 1, 1);
    };
    const row = (y, col, x0 = 0, x1 = w - 1) => { for (let x = x0; x <= x1; x++) px(x, y, col); };
    const col = (x, c, y0 = 0, y1 = h - 1) => { for (let y = y0; y <= y1; y++) px(x, y, c); };
    const fill = (c) => { for (let y = 0; y < h; y++) row(y, c); };
    paint({ px, row, col, fill, w, h });
    return c.toDataURL();
  }
  // a pixel diamond (lozenge): outline colour, fill, optional heart
  function gem(t, cx, cy, r, out, fill, heart) {
    for (let dy = -r; dy <= r; dy++) {
      const half = r - Math.abs(dy);
      for (let dx = -half; dx <= half; dx++) t.px(cx + dx, cy + dy, Math.abs(dx) === half ? out : fill);
    }
    if (heart) t.px(cx, cy, heart);
  }
  // an eight-petal rosette: dots on a ring, a coloured heart
  function rosette(t, cx, cy, dot, heart, eye) {
    [[3, 0], [-3, 0], [0, 3], [0, -3], [2, 2], [-2, 2], [2, -2], [-2, -2]].forEach(([x, y]) => t.px(cx + x, cy + y, dot));
    [[0, -1], [-1, 0], [1, 0], [0, 1]].forEach(([x, y]) => t.px(cx + x, cy + y, heart));
    t.px(cx, cy, eye);
  }
  // a Hemadpanti star plan: a square and a lozenge laid over each other, stepped at every corner
  function star(t, cx, cy, s, d, out, fill) {
    const inside = (x, y) => (Math.abs(x) <= s && Math.abs(y) <= s) || Math.abs(x) + Math.abs(y) <= d;
    for (let y = -d; y <= d; y++) for (let x = -d; x <= d; x++) {
      if (!inside(x, y)) continue;
      const edge = !inside(x + 1, y) || !inside(x - 1, y) || !inside(x, y + 1) || !inside(x, y - 1);
      t.px(cx + x, cy + y, edge ? out : fill);
    }
  }

  // ------------------------------------------------------------------ the tiles
  // The Paithani pallu band, 24 x 22: zari edges, bead rows, and a peacock-green register of lozenges and asawali
  // rosettes. No spires: every motif is a lozenge or a flower.
  const paithani = () => tile(24, 22, t => {
    t.fill(P.dark);
    t.row(0, P.copper); t.row(1, P.gold); t.row(5, P.gold2); t.row(17, P.gold2); t.row(20, P.gold); t.row(21, P.copper);
    for (let x = 0; x < 24; x += 4) { t.px(x + 1, 3, P.ivory2); t.px(x + 3, 19, P.ivory2); }
    for (let y = 6; y <= 16; y++) t.row(y, P.teal3);
    gem(t, 6, 11, 5, P.gold, P.wine); gem(t, 6, 11, 2, P.pop, P.pop, P.ivory);
    rosette(t, 18, 11, P.ivory2, P.pop, P.wine);
    t.px(12, 7, P.gold2); t.px(12, 15, P.gold2); t.px(0, 7, P.gold2); t.px(0, 15, P.gold2);
  });
  // The panel rail, 16 x 11: copper edge outside, a chain of gems and ivory beads, a teal line inside.
  const rail = flip => tile(16, 11, t => {
    t.fill(P.field);
    t.row(0, P.copper); t.row(10, P.teal3);
    gem(t, 4, 5, 3, P.gold, P.teal2, P.ivory);
    gem(t, 12, 5, 3, P.gold2, P.wine, P.pop);
    t.px(0, 5, P.ivory2); t.px(8, 5, P.ivory2);
  }, flip);
  // the corner of a rail frame: a rosette in a square
  const corner = () => tile(11, 11, t => {
    t.fill(P.dark);
    for (let i = 0; i < 11; i++) { t.px(i, 0, P.copper); t.px(i, 10, P.copper); t.px(0, i, P.copper); t.px(10, i, P.copper); }
    for (let i = 1; i < 10; i++) { t.px(i, 1, P.gold2); t.px(i, 9, P.gold2); t.px(1, i, P.gold2); t.px(9, i, P.gold2); }
    rosette(t, 5, 5, P.gold, P.teal, P.ivory);
  });
  // a rivet for the quiet frames, 5 x 5
  const rivet = () => tile(5, 5, t => {
    [[1, 0], [2, 0], [3, 0], [0, 1], [4, 1], [0, 2], [4, 2], [0, 3], [4, 3], [1, 4], [2, 4], [3, 4]].forEach(([x, y]) => t.px(x, y, P.gold2));
    t.px(1, 1, P.ivory2); t.px(2, 1, P.gold); t.px(1, 2, P.gold); t.px(2, 2, P.gold); t.px(3, 2, P.gold2); t.px(2, 3, P.gold2); t.px(3, 3, P.copper);
  });
  // Bidri: fish-scale inlay, silver on blackened metal, kept faint so it never fights the text
  const bidri = () => tile(16, 16, t => {
    const C = [[0, -8], [16, -8], [8, 0], [0, 8], [16, 8], [8, 16], [0, 24], [16, 24]];
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
      // the scale in front is the one whose centre is lowest above this pixel
      let best = null;
      for (const [cx, cy] of C) { if (cy > y) continue; const dd = Math.hypot(x - cx, y - cy); if (dd <= 8.5 && (!best || cy > best[1])) best = [cx, cy, dd]; }
      if (best && Math.abs(best[2] - 7.8) < .55) t.px(x, y, P.bidri);
    }
  });
  // Hemadpanti side border, 16 x 22: two stepped rails and a column of star plans
  const hemad = () => tile(16, 22, t => {
    t.fill(P.stone);
    t.col(0, P.gold2); t.col(15, P.gold2); t.col(2, P.copper); t.col(13, P.copper);
    for (let y = 0; y < 22; y += 2) { t.px(1, y, P.gold); t.px(14, y + 1, P.gold); }
    star(t, 7, 11, 4, 6, P.gold, P.teal3);
    star(t, 7, 11, 2, 3, P.pop, P.wine);
    t.px(7, 11, P.ivory);
    t.px(7, 0, P.ivory2); t.px(7, 21, P.gold2); t.px(6, 21, P.gold2); t.px(8, 21, P.gold2);
  });
  // the bottom rail: the meander wave with rosettes on its crests, 24 x 12
  const meander = () => tile(24, 12, t => {
    t.fill(P.bg);
    t.row(0, P.teal3); t.row(11, P.teal3);
    for (let x = 0; x < 24; x++) { const k = x % 12, y = 2 + Math.round(7 * Math.abs(k / 6 - 1)); t.px(x, y, P.gold2); t.px(x, y + 1, P.copper); }
    rosette(t, 12, 5, P.gold, P.teal2, P.ivory);
  });
  // a thin band of lozenges, for the rule under the tabs (after paithani_band(strong) on the Pi), 96 x 9
  const band = () => tile(96, 9, t => {
    t.row(0, P.gold2); t.row(8, P.line);
    for (let n = 0; n < 6; n++) {
      const cx = 8 + n * 16;
      for (let dy = -3; dy <= 3; dy++) { const h = 3 - Math.abs(dy); t.px(cx - h, 4 + dy, n % 2 ? P.gold2 : P.gold); t.px(cx + h, 4 + dy, n % 2 ? P.gold2 : P.gold); }
      if (n === 2) t.px(cx, 4, P.teal);
      t.px(cx + 8, 4, P.ivory2);
    }
  });
  // beads along the top of a tab, 6 x 4
  const beads = () => tile(6, 4, t => { t.row(0, P.gold2); t.px(2, 2, P.gold); t.px(1, 2, P.gold2); t.px(3, 2, P.gold2); t.px(2, 1, P.gold2); t.px(2, 3, P.gold2); });
  // small gems for lists and the house: 7 x 7
  const dot = (out, fill, heart) => tile(7, 7, t => gem(t, 3, 3, 3, out, fill, heart));
  // a stone floor: dark, faintly mottled
  const stone = () => tile(32, 32, t => {
    t.fill(P.bg); let s = 7;
    const r = () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
    for (let i = 0; i < 70; i++) t.px(Math.floor(r() * 32), Math.floor(r() * 32), r() < .55 ? P.stone : P.stone2);
  });

  // ------------------------------------------------------------------ putting them on the page
  function scale() {
    if (document.body && document.body.classList.contains('rail')) return Math.max(1, Math.min(3, Math.round(innerHeight / 700)));
    return Math.max(1, Math.min(4, Math.round(Math.min(innerHeight / 480, innerWidth / 850))));
  }
  function apply() {
    const s = document.documentElement.style, p = scale();
    s.setProperty('--p', p);
    s.setProperty('--ip', Math.max(1, Math.round(p * 2 / 3)));   // app icons: 32 pixels, enlarged a whole number of times
    if (apply.done) return p;
    const u = v => 'url(' + v + ')';
    s.setProperty('--o-paithani', u(paithani()));
    s.setProperty('--o-rail-t', u(rail())); s.setProperty('--o-rail-b', u(rail('v')));
    s.setProperty('--o-rail-l', u(rail('t')));
    s.setProperty('--o-rail-r', u(rail('th')));
    s.setProperty('--o-corner', u(corner()));
    s.setProperty('--o-rivet', u(rivet()));
    s.setProperty('--o-bidri', u(bidri()));
    s.setProperty('--o-hemad', u(hemad()));
    s.setProperty('--o-meander', u(meander()));
    s.setProperty('--o-band', u(band()));
    s.setProperty('--o-beads', u(beads()));
    s.setProperty('--o-stone', u(stone()));
    s.setProperty('--o-gem', u(dot(P.gold, P.pop, P.ivory)));
    s.setProperty('--o-ok', u(dot(P.teal2, P.teal, P.ivory)));
    s.setProperty('--o-off', u(dot(P.brick, '#3a2a1f')));
    s.setProperty('--o-unset', u(dot(P.line, P.panel2)));
    const ic = draw => u(tile(7, 7, draw));                      // the window buttons' icons
    s.setProperty('--o-i-min', u(tile(7, 7, t => { t.row(5, P.ivory2, 1, 5); t.row(6, P.gold2, 1, 5); })));
    s.setProperty('--o-i-win', ic(t => { t.row(0, P.ivory2); t.row(1, P.ivory2); t.row(6, P.ivory2); t.col(0, P.ivory2); t.col(6, P.ivory2); }));
    s.setProperty('--o-i-full', ic(t => { [[0, 0], [1, 0], [0, 1], [5, 0], [6, 0], [6, 1], [0, 5], [0, 6], [1, 6], [6, 5], [6, 6], [5, 6]].forEach(([x, y]) => t.px(x, y, P.ivory2)); t.px(3, 3, P.gold); }));
    s.setProperty('--o-i-rail', ic(t => { t.col(0, P.pop); t.col(1, P.pop); t.row(0, P.ivory2, 3, 6); t.row(6, P.ivory2, 3, 6); t.col(3, P.ivory2); t.col(6, P.ivory2); }));
    s.setProperty('--o-i-x', ic(t => { for (let i = 0; i < 7; i++) { t.px(i, i, P.saffron); t.px(6 - i, i, P.saffron); } }));
    apply.done = true;
    return p;
  }

  // ------------------------------------------------------------------ dithering a canvas into the palette
  // Every pixel becomes one of the Stone & Inlay colours, chosen through a 4 x 4 ordered dither; see-through glows
  // become scattered pixels instead of a smooth haze.
  const PAL = ['#0e0b08', '#1a140e', '#2a2016', P.copper, P.gold2, P.gold, P.pop, P.saffron, P.ivory2, P.ivory,
               P.teal3, P.teal2, P.teal, P.wine, '#3a3833', '#6f6a60', '#b9c0cc', '#0c1430', '#18224a', '#2d2a5a']
    .map(h => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]);
  let LUT = null;
  function lut() {
    if (LUT) return LUT;
    LUT = new Uint8Array(32768);
    for (let i = 0; i < 32768; i++) {
      const r = ((i >> 10) & 31) * 8 + 4, g = ((i >> 5) & 31) * 8 + 4, b = (i & 31) * 8 + 4;
      let best = 0, bd = 1e9;
      PAL.forEach((c, k) => { const d = (c[0] - r) ** 2 * .3 + (c[1] - g) ** 2 * .59 + (c[2] - b) ** 2 * .11; if (d < bd) { bd = d; best = k; } });
      LUT[i] = best;
    }
    return LUT;
  }
  function dither(ctx, w, h, spread = 34) {
    if (!w || !h) return;
    const L = lut(), im = ctx.getImageData(0, 0, w, h), d = im.data;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4, a = d[i + 3];
      if (!a) continue;
      // laid over the panel's dark first, then dithered: a faint glow becomes a few dark-gold pixels, not bright specks
      const f = a / 255, o = (bay(x, y) - .5) * spread;
      const r = Math.max(0, Math.min(255, d[i] * f + 14 * (1 - f) + o)), g = Math.max(0, Math.min(255, d[i + 1] * f + 13 * (1 - f) + o)),
            b = Math.max(0, Math.min(255, d[i + 2] * f + 12 * (1 - f) + o));
      const k = L[((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)], c = PAL[k];
      if (k === 0) { d[i + 3] = 0; continue; }                     // as dark as the panel: let the Bidri show through
      d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = 255;
    }
    ctx.putImageData(im, 0, 0);
  }

  // ------------------------------------------------------------------ the sky over the house, in pixels
  // x follows the compass from east (left) through south to west (right); y follows the height above the horizon.
  const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * Math.max(0, Math.min(1, t)));
  const hex = h => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const NIGHT = [hex('#05060f'), hex('#121632')], DUSK = [hex('#141a3a'), hex('#8a4a24')], DAY = [hex('#1d4a5e'), hex('#5f9aa0')];
  function skyColours(alt) {
    if (alt < -12) return NIGHT;
    if (alt < 0) { const t = (alt + 12) / 12; return [mix(NIGHT[0], DUSK[0], t), mix(NIGHT[1], DUSK[1], t)]; }
    if (alt < 8) { const t = alt / 8; return [mix(DUSK[0], DAY[0], t), mix(DUSK[1], DAY[1], t)]; }
    return DAY;
  }
  // the skyline: the flat-topped Sahyadri hills round Pune, with a fort wall on one of them
  function ridge(x, w, h) {
    const f = x / w;
    let y = .80 - .07 * Math.max(0, 1 - Math.abs(f - .18) * 6) - .11 * Math.max(0, Math.min(1, (1 - Math.abs(f - .63) * 5.5) * 1.8))
      - .04 * Math.sin(f * 21) * .5;
    y = Math.round(y * h / 2) * 2 / h;                              // flat steps, like the Deccan traps
    return Math.round(y * h);
  }
  function drawSky(ctx, w, h, ms, t) {
    if (!w || !h || !window.SKY) return null;
    const B = SKY.bodies(ms), sun = B.sun, moon = B.moon;
    const [top, low] = skyColours(sun.alt);
    const im = ctx.createImageData(w, h), d = im.data;
    const X = az => (az - 60) / 240 * w, Y = alt => Math.round(h * .74 - alt / 70 * h * .7);
    for (let y = 0; y < h; y++) {
      const c = mix(top, low, y / (h * .8));
      for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 4, o = (bay(x, y) - .5) * 22;
        d[i] = Math.round((c[0] + o) / 12) * 12; d[i + 1] = Math.round((c[1] + o) / 12) * 12; d[i + 2] = Math.round((c[2] + o) / 12) * 12; d[i + 3] = 255;
      }
    }
    const put = (x, y, c) => { x = Math.round(x); y = Math.round(y); if (x < 0 || y < 0 || x >= w || y >= h) return; const i = (y * w + x) * 4; d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; };
    // stars when it is dark enough
    if (sun.alt < -4) {
      const dark = Math.min(1, (-4 - sun.alt) / 8);
      for (let k = 0; k < 46; k++) {
        const hs = q => { const v = Math.sin(q * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); };
        const sx = hs(k) * w, sy = hs(k + 91) * h * .62;
        if (bay(k, k * 3) > dark) continue;
        const tw = Math.sin(t * (.6 + k % 5 * .2) + k) > -.3;
        if (tw) put(sx, sy, k % 7 ? hex('#cfc4a8') : hex('#5fd3d8'));
      }
    }
    // the sun: a dithered disc, saffron near the horizon, with a ring of glow pixels
    const sr = Math.max(3, Math.round(h * .085));
    if (sun.alt > -2) {
      const sx = X(sun.az), sy = Y(sun.alt), low2 = sun.alt < 10;
      const core = low2 ? hex(P.saffron) : hex(P.pop), rim = low2 ? hex(P.brick) : hex(P.gold);
      for (let y = -sr * 3; y <= sr * 3; y++) for (let x = -sr * 3; x <= sr * 3; x++) {
        const dd = Math.hypot(x, y) / sr;
        if (dd <= 1) put(sx + x, sy + y, dd > .8 && bay(x + 9, y + 9) < .6 ? rim : (dd < .45 && bay(x, y) < .5 ? hex(P.ivory) : core));
        else if (dd < 2.6 && bay(x + 50, y + 50) < .42 * (2.6 - dd) / 1.6) put(sx + x, sy + y, mix(core, top, .35));
      }
    }
    // the moon: its real phase, lit side ivory, the rest a faint earthshine, edges dithered
    const mr = Math.max(4, Math.round(h * .12));
    if (moon.alt > -2) {
      const mx = X(moon.az), my = Y(moon.alt), lit = hex(P.ivory), lit2 = hex('#b9c0cc'), dim = mix(top, hex('#3a3833'), .16);
      const cp = 1 - 2 * moon.lit;                                   // cosine of the phase angle
      for (let y = -mr; y <= mr; y++) for (let x = -mr; x <= mr; x++) {
        const nx = x / mr, ny = y / mr, r2 = nx * nx + ny * ny;
        if (r2 > 1) { if (r2 < 1.9 && moon.lit > .3 && bay(x + 3, y + 7) < .18 * moon.lit) put(mx + x, my + y, mix(top, lit2, .4)); continue; }
        const edge = Math.sqrt(1 - ny * ny), sxn = moon.waxing ? nx : -nx;
        const on = sxn >= edge * cp;
        if (on) put(mx + x, my + y, r2 > .72 && bay(x, y) < .5 ? lit2 : ((x * 7 + y * 3) % 11 === 0 && r2 < .6 ? hex('#cfc4a8') : lit));
        else if (bay(x, y) < .25) put(mx + x, my + y, mix(mix(top, low, (my + y) / (h * .8)), dim, .6));   // the dark side: barely there
      }
    }
    // the hills, a fort wall and the town's lamps
    const hill = hex('#0a0812'), hill2 = hex('#120e1c'), lamp = hex(P.pop);
    for (let x = 0; x < w; x++) {
      const top0 = ridge(x, w, h);
      for (let y = top0; y < h; y++) put(x, y, y === top0 && x % 3 ? hill2 : hill);
      const f = x / w;
      if (f > .58 && f < .68 && (x % 4 < 2)) put(x, top0 - 1, hill);   // the fort's battlements
      if (sun.alt < -2 && (x * 37) % 23 === 0) put(x, h - 2 - (x % 3), lamp);
    }
    ctx.putImageData(im, 0, 0);
    return B;
  }

  window.STONE = { P, apply, scale, dither, drawSky, bay, mix, hex, skyColours };
  apply();
})();
