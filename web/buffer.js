// VITHOBA · BUFFER. The river view: a slow passage down the rivers past the old towns of Maharashtra, drawn in pixels.
// It follows the real clock: each town has its own three hours of the day and passes the middle of the view at the middle
// of them, so the scene drifts about one pixel every eight seconds. The real sun and moon (sky.js) light it, and the
// weather and air from the brain (clouds, rain, mist, haze) change it. A little plane goes over now and then.
// Everything is drawn small, one ornament pixel at a time, and shown enlarged with no smoothing.
(function () {
  'use strict';
  const TOWNS = [
    { name: 'NASHIK', by: 'ON THE GODAVARI', note: 'Ramkund and the Kalaram temple' },
    { name: 'PAITHAN', by: 'ON THE GODAVARI', note: 'Eknath’s town' },
    { name: 'ALANDI', by: 'ON THE INDRAYANI', note: 'Dnyaneshwar’s samadhi' },
    { name: 'DEHU', by: 'ON THE INDRAYANI', note: 'Tukaram’s town' },
    { name: 'JEJURI', by: 'KHANDOBA’S HILL', note: 'the golden temple of Khandoba' },
    { name: 'PANDHARPUR', by: 'ON THE CHANDRABHAGA', note: 'Vithoba’s own town' },
    { name: 'MENAVALI', by: 'ON THE KRISHNA', note: 'the ghat, the bell and Nana’s wada' },
    { name: 'TULJAPUR', by: 'BHAVANI’S TOWN', note: 'Tulja Bhavani in the hills' },
  ];
  const LEG_H = 3;                                   // hours given to each town
  const hs = q => { const v = Math.sin(q * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); };
  const h2 = (x, y) => hs(x * 12.9898 + y * 78.233);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  // where on the river the clock says we are
  function where(ms) {
    const d = new Date(ms), hours = d.getHours() + d.getMinutes() / 60 + d.getSeconds() / 3600 + d.getMilliseconds() / 3600000;
    const pos = hours / LEG_H, i = Math.floor(pos) % TOWNS.length, j = (i + 1) % TOWNS.length;
    const nextAt = new Date(d); nextAt.setHours((j * LEG_H) % 24 + Math.floor(LEG_H / 2), (LEG_H % 2) * 30, 0, 0);
    if (nextAt <= d) nextAt.setDate(nextAt.getDate() + 1);
    return { pos, i, town: TOWNS[i], next: TOWNS[j], nextAt: nextAt.getTime(), frac: pos - Math.floor(pos) };
  }

  // ------------------------------------------------------------------ the towns, built once into a map of kinds
  // 0 nothing · 1 stone and earth · 2 a lit edge · 3 a window (a lamp after dark) · 4 a flame · 5 a saffron flag
  // 6 gold · 7 ghat steps · 8 trees · 9 the town's own hills · 10 a doorway (always dark)
  const K = { body: 1, rim: 2, win: 3, fire: 4, flag: 5, gold: 6, step: 7, tree: 8, hill: 9, door: 10 };
  function builder(W, H, H0, u) {
    const m = new Uint8Array(W * H), yb = H0 - Math.max(3, Math.round(4 * u));
    const S = v => Math.max(1, Math.round(v * u));
    const set = (x, y, k) => { x = Math.round(x); y = Math.round(y); if (x >= 0 && y >= 0 && x < W && y < H) m[y * W + x] = k; };
    const get = (x, y) => (x >= 0 && y >= 0 && x < W && y < H) ? m[Math.round(y) * W + Math.round(x)] : 0;
    const rect = (x0, y0, x1, y1, k) => { for (let y = Math.round(y0); y <= Math.round(y1); y++) for (let x = Math.round(x0); x <= Math.round(x1); x++) set(x, y, k); };
    const B = {
      W, H, H0, yb, u, S, m, set, get, rect,
      flag(x, y, big) { const p = S(big ? 9 : 6); for (let k = 0; k < p; k++) set(x, y - k, K.rim); const f = S(big ? 4 : 3);
        for (let r = 0; r < f; r++) for (let c = 0; c <= f - r; c++) set(x + 1 + c, y - p + r, K.flag); },
      // a curvilinear spire of the Hemadpanti and Maratha temples: ribbed tiers, the amalaka, the gold kalash, a flag
      shikhara(cx, base, w, h, flag = true) {
        for (let r = 0; r <= h; r++) {
          const f = r / h, hw = w / 2 * (.22 + .78 * Math.pow(f, .62));
          for (let x = Math.round(cx - hw); x <= Math.round(cx + hw); x++) set(x, base - h + r, r % S(4) === 0 && r > 2 ? K.rim : K.body);
          set(Math.round(cx - hw), base - h + r, K.rim);
        }
        const a = Math.max(2, Math.round(w * .2));
        rect(cx - a, base - h - S(2), cx + a, base - h - 1, K.body); rect(cx - a + 1, base - h - S(2), cx + a - 1, base - h - S(2), K.rim);
        rect(cx - Math.max(1, S(1)), base - h - S(5), cx + Math.max(1, S(1)) - 1, base - h - S(2) - 1, K.gold);
        if (flag) B.flag(Math.round(cx) + S(1), base - h - S(5), true);
      },
      // the hall before the shrine: pillared, with a stepped roof and a dark door
      mandapa(cx, base, w, h) {
        rect(cx - w / 2, base - h, cx + w / 2, base, K.body);
        for (let k = 0; k < 3; k++) rect(cx - w / 2 + k * S(3) - S(1), base - h - (k + 1) * S(2), cx + w / 2 - k * S(3) + S(1), base - h - k * S(2) - 1, k % 2 ? K.body : K.rim);
        for (let x = cx - w / 2 + S(3); x < cx + w / 2 - S(2); x += S(5)) rect(x, base - h + S(4), x, base - S(2), K.rim);
        const dw = Math.max(2, Math.round(w * .12));
        for (let y = base - Math.round(h * .62); y <= base; y++) { const n = y < base - Math.round(h * .62) + 2 ? dw - 1 : dw; rect(cx - n, y, cx + n, y, K.door); }
      },
      temple(cx, base, w, h) { B.mandapa(cx - w * .55, base, w * 1.1, Math.round(h * .3)); B.shikhara(cx + w * .25, base, w, h); },
      // a lamp tower: a stone pillar studded with little brackets for oil lamps
      deepmala(cx, base, h) {
        for (let r = 0; r < h; r++) { const y = base - r, hw = r < h * .15 ? S(2) : S(1); rect(cx - hw, y, cx + hw, y, K.body);
          if (r > S(3) && r % S(3) === 0) { set(cx - hw - 1, y, K.fire); set(cx + hw + 1, y, K.fire); } }
        rect(cx - S(2), base - h - 1, cx + S(2), base - h, K.rim); set(cx, base - h - 2, K.fire);
      },
      house(x, base, w, h, floors = 1) {
        rect(x, base - h, x + w, base, K.body);
        for (let r = 0; r < S(4); r++) rect(x - S(1) + r, base - h - r, x + w + S(1) - r, base - h - r, r ? K.body : K.rim);
        for (let f = 0; f < floors; f++) for (let wx = x + S(3); wx < x + w - S(2); wx += S(6))
          rect(wx, base - h + S(3) + f * Math.round(h / floors), wx + Math.max(1, S(1)), base - h + S(3) + f * Math.round(h / floors) + S(2), K.win);
      },
      // a wada: a big house of the old families, with its floors of windows, a wooden gallery and a great door
      wada(cx, base, w, h, floors) {
        const x0 = cx - w / 2;
        B.house(x0, base, w, h, floors);
        for (let f = 1; f < floors; f++) rect(x0, base - h + f * Math.round(h / floors), x0 + w, base - h + f * Math.round(h / floors), K.rim);
        const dw = Math.max(2, S(3)), dh = Math.round(h * .42);
        for (let y = base - dh; y <= base; y++) { const n = y < base - dh + 2 ? dw - 1 : dw; rect(cx - n, y, cx + n, y, K.door); }
      },
      // ghat steps from the bank down into the water
      ghat(x0, x1, base) {
        for (let y = base; y < H0; y++) { const g = y - base; rect(x0 - g, y, x1 + g, y, g % 2 ? K.step : K.rim); }
      },
      tree(cx, base, s, kind) {
        if (kind === 'palm') {
          const th = Math.round(s * 1.6);
          for (let r = 0; r < th; r++) set(cx + Math.round(Math.sin(r / th * 1.4) * s * .18), base - r, K.body);
          const tx = cx + Math.round(Math.sin(1.4) * s * .18), ty = base - th;
          for (let a = 0; a < 7; a++) { const ang = Math.PI + a / 6 * Math.PI; for (let r = 1; r < s * .7; r++) set(tx + Math.cos(ang) * r, ty + Math.sin(ang) * r * .55 + r * r / (s * 1.4), K.tree); }
          return;
        }
        const tr = Math.round(s * (kind === 'banyan' ? .55 : .7));
        rect(cx - Math.max(1, Math.round(s * .07)), base - tr, cx + Math.max(1, Math.round(s * .07)), base, K.body);
        if (kind === 'banyan') for (let k = -2; k <= 2; k++) if (k) for (let r = 0; r < tr * .8; r++) if (r % 2) set(cx + k * s * .3, base - r, K.body);
        const blobs = kind === 'banyan' ? 9 : 5, cy = base - tr - s * (kind === 'banyan' ? .35 : .45);
        for (let b = 0; b < blobs; b++) {
          const bx = cx + (hs(cx + b) - .5) * s * (kind === 'banyan' ? 1.7 : 1), by = cy + (hs(cx * 3 + b) - .5) * s * .5, br = s * (kind === 'banyan' ? .36 : .4) * (.7 + hs(b + cx * 7) * .5);
          for (let y = -br; y <= br * .7; y++) for (let x = -br; x <= br; x++) if (x * x + y * y * 1.6 <= br * br) set(bx + x, by + y, K.tree);
        }
      },
      // a hill of the Deccan: steep sides and a flat top
      hill(cx, base, w, h, k = K.hill) {
        for (let x = -w / 2; x <= w / 2; x++) {
          const f = Math.abs(x) / (w / 2), top = Math.round(h * Math.min(1, 1.35 * (1 - Math.pow(f, 1.7)))) + Math.round((hs(Math.round(x / 3) + cx) - .5) * 2);
          for (let y = base - top; y <= base; y++) if (!get(cx + x, y))      // the Deccan traps: rock in level bands
            set(cx + x, y, (y - base) % S(7) === 0 && h2(cx + x >> 2, y) < .7 ? K.rim : (h2(cx + x, y) < .025 ? K.tree : k));
        }
      },
      wall(x0, x1, base, h) {
        rect(x0, base - h, x1, base, K.body);
        for (let x = x0; x <= x1; x++) if (Math.floor((x - x0) / S(2)) % 2 === 0) rect(x, base - h - S(2), x, base - h - 1, K.body);
        rect(x0, base - h + S(2), x1, base - h + S(2), K.rim);
      },
      // a great gateway: an arched door under a little pavilion
      gate(cx, base, w, h) {
        rect(cx - w / 2, base - h, cx + w / 2, base, K.body);
        const aw = Math.round(w * .2), ah = Math.round(h * .6);
        for (let y = base - ah; y <= base; y++) { const t = clamp((y - (base - ah)) / (aw * 1.2), 0, 1), n = Math.round(aw * Math.sqrt(t)); if (n) rect(cx - n, y, cx + n, y, K.door); }
        rect(cx - w / 2 - S(1), base - h - S(1), cx + w / 2 + S(1), base - h - 1, K.rim);
        B.mandapa(cx, base - h - S(1), Math.round(w * .5), Math.round(h * .3));
        B.flag(Math.round(cx + w / 2), base - h - S(1), false);
      },
      bell(cx, base, h) {        // Menavali's great bell, hung in a stone frame on the ghat
        rect(cx - S(6), base - h, cx - S(5), base, K.body); rect(cx + S(5), base - h, cx + S(6), base, K.body); rect(cx - S(7), base - h - S(1), cx + S(7), base - h, K.rim);
        const bh = S(6);
        for (let r = 0; r < bh; r++) { const n = Math.round(S(1) + r * S(3) / bh); rect(cx - n, base - h + S(1) + r, cx + n, base - h + S(1) + r, K.gold); }
      },
      bank(x0, x1) { rect(x0, yb, x1, H0 - 1, K.body); for (let x = x0; x <= x1; x++) if (h2(x, 7) < .45) set(x, yb - 1, K.tree); else set(x, yb, K.rim); },
      village(x0, x1, base, density = .5) {
        for (let x = x0; x < x1;) {
          const w = S(9 + hs(x) * 12), h = S(7 + hs(x + 3) * 9);
          if (hs(x * 1.7) < density) B.house(x, base, w, h, h > S(12) ? 2 : 1);
          x += w + S(2 + hs(x + 9) * 8);
        }
      },
    };
    return B;
  }

  // each town, drawn around its centre c with its bank at b.yb
  const BUILD = [
    function nashik(b, c) {             // Ramkund: ghats crowded with little shrines, the black-stone Kalaram temple behind
      const { S, yb } = b;
      b.bank(0, b.W - 1); b.village(c - S(230), c - S(70), yb, .9); b.village(c + S(80), c + S(240), yb, .9);
      b.temple(c + S(40), yb - S(6), S(28), S(66)); b.wall(c - S(10), c + S(90), yb, S(8));
      for (let k = -6; k <= 6; k++) b.shikhara(c + k * S(24) - S(8), yb, S(9 + (k & 1) * 4), S(16 + (k & 3) * 4), k % 3 === 0);
      b.ghat(c - S(170), c + S(170), yb); b.deepmala(c - S(60), yb, S(26)); b.tree(c - S(200), yb, S(30), 'banyan'); b.tree(c + S(230), yb, S(18), 'palm');
    },
    function paithan(b, c) {            // Eknath's samadhi on the Godavari, old wadas, palms
      const { S, yb } = b;
      b.bank(0, b.W - 1); b.wada(c - S(115), yb, S(70), S(34), 2); b.wada(c + S(105), yb, S(60), S(28), 2);
      b.temple(c, yb, S(22), S(48)); b.deepmala(c - S(45), yb, S(24)); b.shikhara(c + S(55), yb, S(10), S(20), false);
      b.village(c - S(220), c - S(160), yb, .7); b.village(c + S(150), c + S(230), yb, .7);
      b.ghat(c - S(120), c + S(120), yb); b.tree(c - S(170), yb, S(18), 'palm'); b.tree(c + S(160), yb, S(20), 'palm'); b.tree(c + S(185), yb, S(15), 'palm');
    },
    function alandi(b, c) {             // Dnyaneshwar's samadhi temple, the ghats of the Indrayani, the old tree
      const { S, yb } = b;
      b.bank(0, b.W - 1); b.village(c - S(220), c - S(120), yb, .8); b.village(c + S(90), c + S(210), yb, .8);
      b.mandapa(c - S(20), yb, S(54), S(22)); b.shikhara(c + S(16), yb, S(30), S(72));
      b.deepmala(c - S(55), yb, S(36)); b.deepmala(c + S(55), yb, S(32)); b.tree(c - S(95), yb, S(40), 'banyan');
      b.shikhara(c + S(105), yb, S(13), S(28), false); b.ghat(c - S(150), c + S(150), yb); b.tree(c + S(225), yb, S(18), 'palm'); b.tree(c - S(235), yb, S(16), 'palm');
    },
    function dehu(b, c) {               // Tukaram's temple on the Indrayani, the Bhandara hill behind
      const { S, yb } = b;
      b.hill(c - S(110), yb, S(240), S(44)); b.bank(0, b.W - 1);
      b.temple(c, yb, S(24), S(52)); b.deepmala(c - S(42), yb, S(28)); b.tree(c + S(95), yb, S(34), 'banyan');
      b.village(c - S(200), c - S(70), yb, .6); b.village(c + S(140), c + S(220), yb, .6); b.ghat(c - S(70), c + S(70), yb);
      b.tree(c - S(215), yb, S(18), 'palm'); b.tree(c + S(55), yb, S(16), 'palm');
    },
    function jejuri(b, c) {             // Khandoba on his hill: the fort wall on top, lamp towers, stairs yellow with bhandara
      const { S, yb, set } = b;
      b.bank(0, b.W - 1); b.hill(c, yb, S(320), S(74));
      const top = yb - S(74);
      b.wall(c - S(62), c + S(62), top, S(12)); b.shikhara(c, top - S(12), S(22), S(36)); b.deepmala(c - S(44), top - S(12), S(22)); b.deepmala(c + S(44), top - S(12), S(22));
      // the stairs zigzag up the face of the hill, with little arched gates on the way and turmeric on the steps
      let x = c - S(120), y = yb - S(4), dir = 1;
      while (y > top + S(6)) {
        for (let k = 0; k < S(36) && y > top + S(6); k++) { set(x, y, 2); if (h2(x, y) < .3) set(x, y - 1, 6); x += dir; if (k % 2) y--; }
        b.gate(x, y, S(8), S(8)); dir = -dir;
      }
      b.village(c - S(240), c - S(150), yb, .9); b.village(c + S(150), c + S(240), yb, .9); b.ghat(c + S(165), c + S(200), yb);
    },
    function pandharpur(b, c) {         // Vithoba's temple behind the long ghats of the Chandrabhaga, flags of the warkaris, Pundalik in the river
      const { S, yb, H0 } = b;
      b.bank(0, b.W - 1); b.village(c - S(240), c - S(150), yb, .9); b.village(c + S(170), c + S(240), yb, .9);
      b.wall(c - S(95), c + S(95), yb - S(4), S(16));
      b.shikhara(c - S(48), yb - S(20), S(18), S(40)); b.shikhara(c + S(52), yb - S(20), S(22), S(50));
      b.mandapa(c - S(14), yb - S(20), S(40), S(14)); b.shikhara(c + S(6), yb - S(20), S(34), S(78));
      b.gate(c - S(115), yb, S(28), S(30)); b.deepmala(c + S(115), yb, S(36));
      b.ghat(c - S(210), c + S(210), yb);
      for (let x = c - S(200); x < c + S(200); x += S(9)) b.flag(x, yb - 1, false);
      // Pundalik's temple on its rock in the river
      const px = c + S(150), pb = H0 + S(10);
      b.rect(px - S(14), H0 + S(4), px + S(14), pb, 7); b.rect(px - S(14), H0 + S(4), px + S(14), H0 + S(4), 2);
      b.temple(px, H0 + S(4), S(10), S(22));
    },
    function menavali(b, c) {           // the ghat on the Krishna, the Meneshwar shrines, the great bell, Nana Phadnavis's wada
      const { S, yb } = b;
      b.bank(0, b.W - 1); b.tree(c - S(110), yb, S(42), 'banyan'); b.tree(c + S(185), yb, S(38), 'banyan');
      b.wada(c + S(95), yb, S(92), S(44), 2);
      b.temple(c - S(28), yb, S(20), S(42)); b.shikhara(c - S(62), yb, S(12), S(24), false);
      b.ghat(c - S(80), c + S(60), yb); b.bell(c + S(25), yb, S(18)); b.deepmala(c - S(5), yb, S(26));
      b.village(c - S(230), c - S(150), yb, .5);
    },
    function tuljapur(b, c) {           // Tulja Bhavani's temple down in its valley between the hills, the great gate before it
      const { S, yb, set } = b;
      b.hill(c - S(160), yb, S(220), S(62)); b.hill(c + S(165), yb, S(240), S(56)); b.bank(0, b.W - 1);
      for (let k = 0; k < 26; k++) { const x = c + (k < 13 ? -1 : 1) * S(70 + hs(k) * 120), w = S(6 + hs(k + 5) * 6); let y = yb; while (b.get(x, y - 1) === 9 && y > yb - S(50)) y--;
        if (y < yb - S(4)) b.house(x, y + S(2), w, S(6), 1); }
      b.temple(c + S(10), yb, S(26), S(56)); b.gate(c - S(52), yb, S(30), S(30)); b.deepmala(c - S(88), yb, S(30)); b.deepmala(c + S(62), yb, S(30));
      b.ghat(c - S(30), c + S(40), yb);
      for (let x = c - S(260); x < c + S(260); x++) if (h2(x, 3) < .02) set(x, yb - S(2), 3);
    },
  ];
  // the country between the towns: fields, a hamlet, trees, a wayside shrine
  function country(b, x0, x1, seed) {
    const { S, yb } = b;
    for (let x = x0; x < x1; x += S(14 + hs(x + seed) * 26)) {
      const r = hs(x * .37 + seed);
      if (r < .45) b.tree(x, yb, S(14 + hs(x) * 18), r < .12 ? 'banyan' : r < .3 ? 'neem' : 'palm');
      else if (r < .55) b.house(x, yb, S(8 + hs(x) * 6), S(6 + hs(x + 1) * 4), 1);
      else if (r < .6) b.shikhara(x, yb, S(8), S(14), true);
      else if (r < .63) b.deepmala(x, yb, S(16));
    }
  }

  let cacheKey = '', maps = [];
  function townMap(i, W, H, H0, u) {
    const key = [W, H, H0, u].join(',');
    if (key !== cacheKey) { cacheKey = key; maps = []; }
    if (!maps[i]) {
      const b = builder(W, H, H0, u), c = Math.round(W / 2);
      BUILD[i](b, c);
      const half = Math.round(b.S(262));
      country(b, 0, c - half, i * 31); country(b, c + half, W, i * 17 + 5);
      maps[i] = b.m;
    }
    return maps[i];
  }

  // ------------------------------------------------------------------ the frame
  const { bay, mix, hex, skyColours, P } = window.STONE;
  const q = (c, s = 6) => [Math.round(c[0] / s) * s, Math.round(c[1] / s) * s, Math.round(c[2] / s) * s];
  const C = {
    dayBody: hex('#4a3626'), nightBody: hex('#07060a'), dayRim: hex('#9a6a32'), nightRim: hex('#1a1622'),
    dayStep: hex('#6a5038'), nightStep: hex('#15121a'), dayTree: hex('#24382a'), nightTree: hex('#0a110e'),
    dayHill: hex('#3d4048'), nightHill: hex('#100e18'), dayWin: hex('#1a120c'), lamp: hex(P.pop), lamp2: hex(P.saffron),
    flag: hex(P.saffron), gold: hex(P.gold), ivory: hex(P.ivory), silver: hex('#b9c0cc'), red: hex('#d2402c'),
  };

  function draw(ctx, w, h, ms, t, wx) {
    if (!w || !h || !window.SKY) return null;
    wx = wx || {};
    const B = SKY.bodies(ms), sun = B.sun, moon = B.moon, at = where(ms);
    const u = Math.max(.55, h / 190), H0 = Math.round(h * .68);
    const legW = Math.round(Math.max(w * 1.6, 560 * u));
    const camX = at.pos * legW;                                      // the middle of the view, in river pixels
    const left = Math.round(camX - w / 2);
    const L = clamp((sun.alt + 6) / 14, 0, 1);                       // daylight, 0 night to 1 day
    const dusk = clamp(1 - Math.abs(sun.alt - 1) / 9, 0, 1);         // the warm hour at either end of the day
    const night = 1 - clamp((sun.alt + 2) / 6, 0, 1);                // when the lamps are lit
    const cover = clamp((wx.cloud || 0) / 100, 0, 1), code = wx.code || 0;
    const rain = code >= 51 && code <= 67 || code >= 80 && code <= 82 || code >= 95 ? clamp(.35 + (wx.rain || 0) / 4, .35, 1) : 0;
    const storm = code >= 95, fog = code === 45 || code === 48 ? .55 : 0;
    const haze = clamp(((wx.pm25 || 0) - 25) / 140, 0, .45);         // dust and smoke soften the distance
    let [top, low] = skyColours(sun.alt);
    const grey = mix(hex('#3a3f46'), hex('#0e1014'), 1 - L);
    top = mix(top, grey, cover * .55 + rain * .2); low = mix(low, mix(grey, hex('#6b6560'), L * .5), cover * .5 + rain * .25);
    const im = ctx.createImageData(w, h), d = im.data;
    const put = (x, y, c) => { x = Math.round(x); y = Math.round(y); if (x < 0 || y < 0 || x >= w || y >= h) return; const i = (y * w + x) * 4; d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = 255; };
    const getc = (x, y) => { const i = (y * w + x) * 4; return [d[i], d[i + 1], d[i + 2]]; };
    // the sky
    for (let y = 0; y < H0; y++) {
      const c = mix(top, low, y / H0);
      for (let x = 0; x < w; x++) { const o = (bay(x, y) - .5) * 22; put(x, y, [Math.round((c[0] + o) / 12) * 12, Math.round((c[1] + o) / 12) * 12, Math.round((c[2] + o) / 12) * 12]); }
    }
    // stars
    if (sun.alt < -4 && cover < .9) {
      const dark = Math.min(1, (-4 - sun.alt) / 8) * (1 - cover);
      for (let k = 0; k < 140; k++) { if (hs(k + 3) > dark) continue; if (Math.sin(t * (.5 + k % 7 * .15) + k) < -.5) continue;
        put(hs(k) * w, hs(k + 91) * H0 * .7, k % 9 ? hex('#cfc4a8') : hex(P.teal)); }
    }
    // the sun and the moon, where they really are (east at the left, west at the right)
    const X = az => (az - 60) / 240 * w, Y = alt => Math.max(Math.round(h * .07), Math.round(H0 * .86 - alt / 50 * H0 * .8));
    const sr = Math.max(3, Math.round(h * .055));
    if (sun.alt > -3) {
      const sx = X(sun.az), sy = Y(sun.alt), lowSun = sun.alt < 10, core = lowSun ? hex(P.saffron) : hex(P.pop), rim = lowSun ? hex(P.brick) : hex(P.gold);
      for (let y = -sr * 3; y <= sr * 3; y++) for (let x = -sr * 3; x <= sr * 3; x++) {
        const dd = Math.hypot(x, y) / sr;
        if (dd <= 1) put(sx + x, sy + y, mix(dd > .8 && bay(x + 9, y + 9) < .6 ? rim : (dd < .45 && bay(x, y) < .5 ? C.ivory : core), grey, cover * .6));
        else if (dd < 2.8 && bay(x + 50, y + 50) < .4 * (2.8 - dd) / 1.8 * (1 - cover)) put(sx + x, sy + y, mix(core, top, .4));
      }
    }
    const mr = Math.max(4, Math.round(h * .06));
    if (moon.alt > -3) {
      const mx = X(moon.az), my = Y(moon.alt), cp = 1 - 2 * moon.lit, lit2 = C.silver;
      for (let y = -mr; y <= mr; y++) for (let x = -mr; x <= mr; x++) {
        const nx = x / mr, ny = y / mr, r2 = nx * nx + ny * ny; if (r2 > 1) continue;
        const edge = Math.sqrt(1 - ny * ny), on = (moon.waxing ? nx : -nx) >= edge * cp;
        if (on) put(mx + x, my + y, mix(r2 > .72 && bay(x, y) < .5 ? lit2 : ((x * 7 + y * 3) % 11 === 0 && r2 < .6 ? hex('#cfc4a8') : C.ivory), grey, cover * .5 + L * .25));
        else if (L < .4 && bay(x, y) < .2) put(mx + x, my + y, mix(top, hex('#3a3833'), .5));
      }
    }
    // clouds: flat-bottomed pixel heaps, as many as the sky really has, drifting with the wind
    const nc = Math.round(cover * 9 + (rain ? 3 : 0)), drift = t * (.6 + (wx.wind || 6) * .05);
    const cloudLit = mix(mix(hex('#3a3a44'), hex('#d8d2c4'), L), hex('#e0a070'), dusk * .5), cloudShade = mix(mix(hex('#15151c'), hex('#8a8a90'), L), hex('#7a4a3a'), dusk * .4);
    for (let k = 0; k < nc; k++) {
      const cw = (30 + hs(k + 40) * 70) * u, ch = cw * .28, span = w + cw * 2;
      const cx0 = ((hs(k + 10) * span + drift * (.5 + hs(k + 2))) % span) - cw, cy0 = H0 * (.12 + hs(k + 20) * .42);
      for (let b = 0; b < 6; b++) {
        const bx = cx0 + (b / 5) * cw, br = ch * (.5 + hs(k * 9 + b) * .6) * (1 - Math.abs(b - 2.5) / 4);
        for (let y = -br; y <= 0; y++) for (let x = -br * 1.3; x <= br * 1.3; x++) if ((x * x) / 1.69 + y * y <= br * br) {
          const shade = y > -br * .35 ? cloudShade : cloudLit;
          if (bay(x | 0, y | 0) < .9) put(bx + x, cy0 + y, shade);
        }
        for (let x = -br * 1.3; x <= br * 1.3; x++) put(bx + x, cy0 + 1, cloudShade);
      }
    }
    // birds going home at dusk, and out at dawn
    if (dusk > .3 && !rain) {
      for (let k = 0; k < 7; k++) {
        const bx = ((t * 3 + k * 9) % (w + 80)) - 40 + (k % 3) * 6, by = H0 * .3 + (k % 4) * 4 + Math.sin(t + k) * 1.5, flap = Math.sin(t * 6 + k) > 0;
        const c = mix(hex('#100c10'), top, .2); put(bx, by, c); put(bx - 1, by - (flap ? 1 : 0), c); put(bx + 1, by - (flap ? 1 : 0), c);
      }
    }
    // the little plane: one every seven minutes, a minute to cross; lights blink after dark, a white trail by day
    const per = 420, slot = Math.floor(ms / 1000 / per), into = ms / 1000 - slot * per;
    let plane = null;
    if (into < 64) {
      const dir = slot % 2 ? 1 : -1, f = into / 64, px = dir > 0 ? -12 + f * (w + 24) : w + 12 - f * (w + 24), py = H0 * (.1 + hs(slot) * .22);
      plane = { px, py };
      const body = L > .4 ? hex('#5a5e66') : hex('#1b1c22');
      if (L > .3 && cover < .7) for (let k = 4; k < 60 * u; k++) if (bay(k, slot) < .7 - k / (90 * u)) put(px - dir * k, py, mix(hex('#e8e4dc'), top, k / (60 * u)));
      for (let k = -4; k <= 4; k++) put(px + k * dir, py, body);
      put(px - dir * 4, py - 1, body); put(px - dir * 4, py - 2, body); put(px - dir, py + 1, body); put(px, py + 1, body); put(px - dir, py - 1, body);
      if (L < .6) { if ((t * 1.4) % 1 < .25) put(px, py - 1, C.ivory); put(px - dir * 4, py - 3, (t % 1) < .5 ? C.red : body); }
    }
    // the far Sahyadri, drifting much slower than the towns
    const hazeC = mix(low, hex('#8a7a66'), .3);
    const hillTop = new Int16Array(w);
    for (let x = 0; x < w; x++) {
      const X2 = (left + x) * .25 + 9000, f = X2 / 140;
      let y = H0 - h * (.1 + .07 * Math.sin(f) + .05 * Math.sin(f * 2.7 + 1) + .03 * Math.sin(f * 7.3));
      y = Math.round(y / 2) * 2; hillTop[x] = y;
      const c = mix(mix(mix(hex('#2c3a4a'), hex('#0a0a14'), 1 - L), low, .38), hazeC, haze + fog * .4);
      for (let yy = y; yy < H0; yy++) put(x, yy, q(c));
    }
    // the towns: two maps side by side cover any moment of the day
    const lit = (x, y) => h2(x >> 1, y >> 1) < .42 * night;
    const lamps = [];
    const col = (k, x, y) => {
      const hz = haze * .6 + fog * .5;
      switch (k) {
        case 1: return q(mix(mix(C.nightBody, C.dayBody, L), hazeC, hz));
        case 2: return q(mix(mix(C.nightRim, mix(C.dayRim, hex('#d08040'), dusk * .5), L), hazeC, hz));
        case 3: if (lit(x, y)) { lamps.push([x, y]); return h2(x, y) < .2 ? C.lamp2 : C.lamp; } return q(mix(C.nightBody, C.dayWin, L));
        case 4: if (night > .3) { lamps.push([x, y]); return Math.sin(t * 9 + x * 3.1 + y) > .2 ? C.lamp : C.lamp2; } return q(mix(C.nightBody, C.dayBody, L));
        case 5: return q(mix(mix(hex('#3a1c10'), C.flag, Math.max(L, .25)), hazeC, hz * .5));
        case 6: return q(mix(hex('#4a3818'), C.gold, Math.max(L, .3)));
        case 7: return q(mix(mix(C.nightStep, C.dayStep, L), hazeC, hz));
        case 8: return q(mix(mix(C.nightTree, C.dayTree, L), hazeC, hz));
        case 10: return q(mix(hex('#050406'), C.dayWin, L));
        case 9: return q(mix(mix(C.nightHill, C.dayHill, L), hazeC, hz + .15));
      }
      return null;
    };
    for (let x = 0; x < w; x++) {
      const X2 = left + x, leg = Math.floor(X2 / legW), lx = X2 - leg * legW, ti = ((leg % 8) + 8) % 8;
      const m = townMap(ti, legW, h, H0, u);
      for (let y = 0; y < h; y++) { const k = m[y * legW + lx]; if (!k) continue; const c = col(k, X2, y); if (c) put(x, y, c); }
    }
    // the water: the world above, mirrored, darker, broken by the ripples and moving downstream
    const water = mix(mix(hex('#06080e'), hex('#1d3a48'), L), low, .25);
    for (let y = H0; y < h; y++) {
      const depth = (y - H0) / (h - H0), ys0 = 2 * H0 - y - 1;
      const sp = (4 + depth * 16) * (1 + (wx.wind || 0) / 30), wob = Math.round(Math.sin(y * .9 + t * 1.7) * (1 + depth * 1.5));
      for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 4;
        if (d[i + 3] === 255) continue;                    // something already there (Pundalik's rock): keep it
        let c = water;
        const xs = clamp(x + wob, 0, w - 1), ys = clamp(ys0, 0, H0 - 1);
        if (bay(x, y + Math.floor(t * 2)) > .22 + depth * .2) c = mix(getc(xs, ys), water, .45 + depth * .3);
        const dash = h2(y, Math.floor((x + t * sp) / (6 + depth * 10)));
        if (dash < .08 + L * .06) c = mix(c, mix(low, C.ivory, .35), .45);
        put(x, y, q(c, 4));
      }
    }
    // the glitter of the sun or moon on the water
    const glint = (bx, strength, c) => { for (let y = H0 + 1; y < h; y++) { const spread = 2 + (y - H0) * .5;
      for (let x = -spread; x <= spread; x++) if (h2(Math.round(bx + x), y + Math.floor(t * 3)) < strength * (1 - Math.abs(x) / (spread + 1))) put(bx + x, y, c); } };
    if (sun.alt > 0 && sun.alt < 45 && cover < .8) glint(X(sun.az), .35 * (1 - cover), sun.alt < 10 ? C.lamp2 : C.ivory);
    if (moon.alt > 0 && L < .3 && cover < .8) glint(X(moon.az), .25 * moon.lit * (1 - cover), C.silver);
    // the lamps make long wavering streaks on the water
    for (const [lx, ly] of lamps) {
      if (ly >= H0 || h2(lx, ly) > .22) continue;
      const x = lx - left, y0 = 2 * H0 - ly;
      for (let k = 0; k < 8 * u; k += 2) { const yy = y0 + k; if (yy >= h) break; if (h2(lx + k, Math.floor(t * 4)) < .7) put(x + Math.round(Math.sin(t * 2 + k) * .8), yy, k < 3 ? C.lamp : C.lamp2); }
    }
    // a fishing boat rowing slowly across, with a lantern after dark
    {
      const bt = (ms / 1000) % 1100, bx = bt / 1100 * (w + 80) - 40, by = Math.round(H0 + (h - H0) * .42), bc = mix(hex('#0a080a'), hex('#3a2a1e'), L);
      const s = Math.max(1, Math.round(u));
      for (let x = -7 * s; x <= 7 * s; x++) { put(bx + x, by, bc); if (Math.abs(x) < 6 * s) put(bx + x, by + 1, bc); }
      put(bx - 8 * s, by - 1, bc); put(bx + 8 * s, by - 1, bc);
      for (let k = 1; k <= 4 * s; k++) put(bx - 2 * s, by - k, bc);
      put(bx - 2 * s, by - 4 * s - 1, bc); put(bx - 3 * s, by - 3 * s, bc);
      const oar = Math.sin(t * 1.2) > 0; for (let k = 1; k <= 5 * s; k++) put(bx - 2 * s + k, by - 2 * s + k * (oar ? .6 : .9), bc);
      if (night > .4) { put(bx + 5 * s, by - 2 * s, C.lamp); put(bx + 5 * s, by - 3 * s, C.lamp2); for (let k = 2; k < 7; k += 2) put(bx + 5 * s, by + k, C.lamp2); }
    }
    // the near bank sliding past: reeds and grass, faster than everything else
    const near = mix(hex('#050605'), hex('#1a2418'), L);
    for (let x = 0; x < w; x++) {
      const X2 = Math.floor(left * 3.2) + x, n = h2(Math.floor(X2 / 3), 1);
      const tall = n < .35 ? Math.round((2 + h2(X2, 2) * 9) * u) : n < .6 ? Math.round(u) : 0;
      const sway = Math.round(Math.sin(t * 1.3 + X2 * .2) * .6);
      for (let k = 0; k < tall; k++) put(x + (k > tall / 2 ? sway : 0), h - 1 - k, near);
      put(x, h - 1, near);
    }
    // weather laid over everything: rain, mist, a flash of lightning
    if (rain) {
      const rc = mix(hex('#7a8a96'), hex('#2a3038'), 1 - L), n = Math.round(w * h * .004 * rain);
      for (let k = 0; k < n; k++) { const x0 = (h2(k, 1) * w + t * 60) % w, y0 = (h2(k, 2) * h + t * 140) % h;
        for (let s = 0; s < 3 * u; s++) put(x0 - s * .4, y0 + s, rc); }
      for (let k = 0; k < 14 * rain; k++) { const x0 = h2(k, Math.floor(t * 2)) * w, y0 = H0 + 2 + h2(k + 5, Math.floor(t * 2)) * (h - H0 - 4);
        put(x0 - 1, y0, rc); put(x0 + 1, y0, rc); put(x0, y0 - 1, rc); put(x0, y0 + 1, rc); }
    }
    if (fog) { const fc = mix(hex('#20242a'), hex('#b8b4aa'), L);
      for (let y = Math.round(H0 * .5); y < h; y++) for (let x = 0; x < w; x++) if (bay(x, y) < fog * (1 - Math.abs(y - H0) / (h * .6))) put(x, y, fc); }
    if (storm && h2(Math.floor(t * 2), 9) < .015) for (let y = 0; y < H0; y++) for (let x = 0; x < w; x++) if (bay(x, y) < .3) put(x, y, hex('#cfd4e0'));
    ctx.putImageData(im, 0, 0);
    return { where: at, sun, moon, plane, legW, camX };
  }

  window.BUFFER = { TOWNS, LEG_H, where, draw };
})();
