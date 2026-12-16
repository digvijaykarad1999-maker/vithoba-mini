// VITHOBA · BUFFER on the Mac mini. The page's half of the G9's smooth pan (vithoba_pan_w3.PanWindow.draw_into and
// _details, and vithoba_river_w3.RiverWindow's road player), in a canvas. The brain draws, with the original engine:
// the sky (a few times a second) and each layer of the road as a long lit, dithered strip (when the light changes).
// Here every frame places each strip at its exact position, to the screen pixel, and draws the living details on top.
(function () {
  'use strict';
  const ORDER = ['far', 'mid', 'back', 'village', 'fore'];
  const PLAN = [['far', 'land'], ['mid', 'land'], ['back', 'land'], ['far', 'river'], ['mid', 'river'], ['back', 'river'],
                ['village', 'river'], ['village', 'land'], ['fore', 'land']];
  const ease = f => { f = Math.max(0, Math.min(1, f)); return f * f * (3 - 2 * f); };
  const mod = (a, n) => ((a % n) + n) % n;

  function River(canvas, onNote) {
    const ctx = canvas.getContext('2d');
    let W = 0, H = 0, S = 3, meta = null, skew = 0, strips = null, sky = null, busy = false, skyBusy = false, lastSky = 0, lastMeta = 0, problem = null;
    // the road player (RiverWindow): live = the shared clock's place
    let anchor = [0, null], playing = true, glide = null;
    const now = () => Date.now() / 1000 + skew;
    const live0 = () => now() - (meta ? meta.epoch : 0);
    function raw(n) { const [d, at] = anchor; if (at === null) return live0(); return d + (playing ? n - at : 0); }
    function drive(n = now()) {
      let d = raw(n);
      if (glide) { const [off, st, dur] = glide, f = (n - st) / dur; if (f >= 1) glide = null; else d += off * (1 - ease(f)); }
      return d;
    }
    const target = () => raw(now());
    const loop = () => meta.loop;
    function set(d, withGlide = true) {
      const n = now(), shown = drive(n); anchor = [d, n];
      const off = shown - d; glide = withGlide && Math.abs(off) > .01 ? [off, n, Math.min(1.6, .45 + Math.abs(off) / 140)] : null;
    }
    const api = {
      live: () => anchor[1] === null, playing: () => playing,
      toggle() { const n = now(); if (playing) { anchor = [raw(n), n]; playing = false; } else { if (anchor[1] !== null) anchor = [raw(n), n]; playing = true; } },
      goLive() { const n = now(), shown = drive(n); anchor = [0, null]; playing = true;
        const off = mod(shown - raw(n) + loop() / 2, loop()) - loop() / 2; if (Math.abs(off) > .01) glide = [off, n, Math.min(1.6, .45 + Math.abs(off) / 140)]; },
      goTo(i) { const T = meta.towns; if (!T.length) return; const c = T[mod(i, T.length)].centre, d = target(); set(c + Math.round((d - c) / loop()) * loop()); },
      step(s) {
        const w = api.where(), T = meta.towns, d = target(), here = T[w.i].centre, rel = mod(d - here + loop() / 2, loop()) - loop() / 2;
        if (s > 0) api.goTo(w.inTown ? w.i + 1 : w.i); else api.goTo(w.inTown && rel > 2 ? w.i : w.i - 1);
      },
      seek(f) { const tgt = (f * meta.roadL - meta.Wl / 2) / meta.layers.village.speed, d = target(); set(tgt + Math.round((d - tgt) / loop()) * loop()); },
      fraction(d) { d = d === undefined ? drive() : d; return mod(d * meta.layers.village.speed + meta.Wl / 2, meta.roadL) / meta.roadL; },
      // where the road is: the town in the window, or the country and the town ahead (Landscape.place)
      where(d) {
        d = d === undefined ? target() : d;
        const x = mod(d * meta.layers.village.speed + meta.Wl / 2, meta.roadL), T = meta.towns;
        let i = T.findIndex(t => x >= t.x0 && x < t.x1);
        if (i >= 0) return { inTown: true, i, town: T[i] };
        i = T.findIndex(t => t.x0 > x); if (i < 0) i = 0;
        return { inTown: false, i, town: T[i] };
      },
      ready: () => !!(meta && strips), meta: () => meta, problem: () => problem,
      fit(cssW, cssH, scale) {
        S = scale; const w = Math.max(160, Math.min(1600, Math.floor(cssW / S))), h = Math.max(80, Math.min(700, Math.floor(cssH / S)));
        canvas.width = w * S; canvas.height = h * S; canvas.style.width = w * S + 'px'; canvas.style.height = h * S + 'px';
        if (w !== W || h !== H) { W = w; H = h; meta = null; strips = null; sky = null; lastMeta = 0; }
      },
      tick,
    };

    async function loadMeta() {
      if (busy || !W) return; busy = true;
      try {
        const r = await fetch('/api/river/meta?w=' + W + '&h=' + H, { cache: 'no-store' }), j = await r.json();
        if (!r.ok) { problem = r.status === 503 ? 'it needs numpy, which this Mac does not have yet. In Terminal: python3 -m pip install --user numpy, then restart the Mac or the brain' : (j.error || 'the river is not there'); onNote(problem); return; }
        problem = null; skew = j.now - Date.now() / 1000;
        if (j.W !== W || j.H !== H) return;
        if (!strips || !meta || j.version !== meta.version) {
          const got = {};
          await Promise.all(PLAN.map(async ([name, kind]) => {
            const b = await (await fetch('/api/river/strip?w=' + W + '&h=' + H + '&layer=' + name + '&kind=' + kind + '&v=' + j.version)).blob();
            got[name + '.' + kind] = await createImageBitmap(b);
          }));
          strips = got;
        }
        meta = j; onNote('');
      } catch (e) { problem = 'the brain did not answer'; onNote(problem); }
      finally { busy = false; }
    }
    async function loadSky() {
      if (skyBusy || !meta) return; skyBusy = true;
      try { const r = await fetch('/api/river/sky?w=' + W + '&h=' + H, { cache: 'no-store' }); if (r.ok) sky = await createImageBitmap(await r.blob()); }
      catch (e) { } finally { skyBusy = false; }
    }

    function tick(ms) {
      if (!W) return;
      if (ms - lastMeta > (meta ? 10000 : 2000)) { lastMeta = ms; loadMeta(); }
      if (ms - lastSky > 110) { lastSky = ms; loadSky(); }
      ctx.imageSmoothingEnabled = false;
      if (sky) ctx.drawImage(sky, 0, 0, W * S, H * S); else { ctx.fillStyle = '#0e122a'; ctx.fillRect(0, 0, W * S, H * S); }
      if (!meta || !strips) return;
      const d = drive(), offs = {};
      for (const n of ORDER) offs[n] = d * meta.layers[n].speed - meta.layers[n].shift;
      for (const [name, kind] of PLAN) {
        const img = strips[name + '.' + kind], y0 = meta.strips[name + '.' + kind]; if (!img) continue;
        const off = offs[name], ix = Math.floor(off), frac = off - ix, L = img.width, a = mod(ix, L), x0 = -Math.round(frac * S), w = W + 2;
        const first = Math.min(w, L - a);
        ctx.drawImage(img, a, 0, first, img.height, x0, y0 * S, first * S, img.height * S);
        if (first < w) ctx.drawImage(img, 0, 0, w - first, img.height, x0 + first * S, y0 * S, (w - first) * S, img.height * S);
      }
      details(offs, now() - meta.epoch);
    }

    // the living things, where their layer has carried them (PanWindow._details)
    function details(offs, tt) {
      const dot = (x, y, col, w = 1, h = 1) => { if (x >= -2 && x < W + 2 && y >= 0 && y < H) { ctx.fillStyle = col; ctx.fillRect(Math.round(x * S), Math.floor(y) * S, w * S, h * S); } };
      const mid = meta.layers.mid;
      for (const [tx, ty, r] of meta.turbines) {
        const sx = mod(tx - offs.mid, mid.L);
        if (sx >= -r && sx < W + r) for (let b = 0; b < 3; b++) { const a = tt * 1.6 + tx + b * 2 * Math.PI / 3; for (let k = 1; k < r; k++) dot(sx + Math.cos(a) * k, Math.round(ty + Math.sin(a) * k), meta.turbine); }
      }
      for (const name of ['back', 'village']) {
        const st = meta.layers[name], off = offs[name];
        for (const [bx, by, n, c1, c2] of st.banners) {
          const sx = mod(bx - off, st.L);
          if (sx >= -n && sx < W) { const hh = Math.max(2, Math.floor(n / 3));
            for (let k = 0; k < n; k++) { const wave = Math.round(Math.sin(tt * 3.2 - k * .6) * (k / n) * 1.5), notch = k > n * .7 && Math.abs(k - n) < hh;
              for (let j = 0; j < hh; j++) { if (notch && j === Math.floor(hh / 2)) continue; dot(sx + k, by + j + wave, j === hh - 1 ? c2 : c1); } } }
        }
        for (const [dx, dy] of st.dust) {
          const sx = mod(dx - off, st.L);
          if (sx >= -20 && sx < W + 20) for (let k = 0; k < 14; k++) { const ph = mod(tt * .35 + k * .137 + dx * .01, 1);
            if (ph < .7) dot(sx + Math.sin(k * 2.3 + tt * .8) * 6 * ph + (k - 7) * .6, Math.trunc(dy - ph * 10 + Math.cos(k + tt) * 1.5), '#f2c434'); }
        }
        for (const [fx, fy] of st.flags) {
          const sx = mod(fx - off, st.L);
          if (sx >= 0 && sx < W - 4) for (let k = 0; k < 3; k++) { const yy = fy + (mod(k + Math.floor(tt * 4), 3) === 0 ? 1 : 0);
            dot(sx + k, yy, meta.flag[0]); if (k < 2) dot(sx + k, yy + 1, meta.flag[1]); }
        }
        if (meta.glow > .2) for (const [lx, ly] of st.lamps) { const sx = mod(lx - off, st.L); if (sx >= 0 && sx < W && Math.sin(tt * 7 + lx) > -.7) dot(sx, ly, '#ffd67c'); }
      }
      if (meta.alt < -.05) for (const [fx, fy, ph] of meta.flies) {
        const xx = mod(fx + 6 * Math.sin(tt * .7 + ph), W), yy = Math.trunc(fy + 3 * Math.sin(tt * 1.1 + ph * 2));
        if (Math.sin(tt * 2.3 + ph * 3) > .4) dot(xx, yy, '#dcf078');
      }
    }
    return api;
  }
  window.RIVER = { River };
})();
