#!/usr/bin/env python3
"""VITHOBA W3-9: BUFFER's river road on the G9 as a gentle pan.

W3-8 drew the whole picture again for every step of the road, about five to seven times a second on the G9's 4096 x
1384 docking area, and each layer could only move in whole picture pixels (four screen pixels). The land looked as if
it hopped. Here the work is split the way a game would do it:

  STRIPS    each layer of the road (the far hills, the middle hills, the temples behind, the village, the roadside)
            is coloured, lit and dithered once, along its whole length, and again only when the light changes
            (as the sun or moon moves, a minute or two apart); the river's reflection of each layer likewise
  THE SKY   still drawn on its own thread as before (the real sun and moon, clouds, the plane), a few times a second
  EACH FRAME  every layer is placed at its exact position, to the screen pixel, and blitted: the far hills creep,
            the roadside sweeps, all smoothly at the frame rate; the small living things (flags, banners, lamps,
            the turbines, the turmeric dust, the fireflies) are drawn on top where their layer has carried them
The road's controls (play, pause, the towns, the track, LIVE, the glides) are vithoba_river_w3.RiverWindow's, unchanged.
"""
from __future__ import annotations
import math
import threading
import time

import numpy as np

import vithoba_buffer_v538 as BUF
import vithoba_village_v538 as VILLAGE
import vithoba_river_w3 as RIVER

KEY = (1, 2, 3)                      # the see-through colour of the strips (not in BUFFER's palette)
REBUILD_EVERY = 120.0                # seconds between re-lighting the strips even if the sun hardly moved
SKY_FPS = 12.0                       # the sky (clouds, the plane) on its own thread
_IDGRID = VILLAGE._IDGRID
_SHGRID = VILLAGE._SHGRID


def _bayer(rows, cols, y0=0):
    """The dither threshold for a block whose first row is y0 (the same 4 x 4 pattern BUFFER uses)."""
    ys = (np.arange(rows) + y0) % 4
    xs = np.arange(cols) % 4
    return ((BUF.BAYER[ys[:, None], xs[None, :]] - .5) * 44).astype(np.float32)[..., None]


def _dither(colr, thr, sky=False):
    """BUFFER's ordered dither into its palette (the far and middle hills take the sky's colours, as in BUFFER)."""
    q = np.clip(colr + thr, 0, 255).astype(np.uint8) >> 3
    sky_lut, land_lut = BUF._lut()
    lut = sky_lut if sky else land_lut
    return BUF.PALETTE_U8[lut[q[..., 0], q[..., 1], q[..., 2]]]


def water_band(land):
    """The rows of the river (the village layer's water), first and last."""
    w = land.layers['village'].a == VILLAGE.WATER
    rows = np.nonzero(w.any(1))[0]
    return (int(rows.min()), int(rows.max())) if len(rows) else (land.yw, land.yw - 1)


def build(land, style, alt, top, hor, t, sun_x, haze, breathe=lambda: None):
    """Every layer's strip and its reflection in the river, lit for this sky: {name: (y0, rgb rows x L x 3 uint8)} and
    {name: (y0, rgb)} for the reflections. Transparent pixels are KEY."""
    lut = VILLAGE.materials_lut(alt, top, hor, t, sun_x)
    inten, tint, sun, glow = VILLAGE.light(alt, hor)
    haze = np.asarray(haze, np.float32).reshape(1, 3)
    w0, w1 = water_band(land)
    strips, refl, colours = {}, {}, {}
    for name in VILLAGE.ORDER:
        breathe()                                            # let the screen draw between layers
        st = land.layers[name]
        ids, sh = st.a, st.sh
        styled = VILLAGE._styled(lut, _IDGRID, _SHGRID, name, style, alt, top, hor, haze, glow)
        colr = styled[sh, ids]
        h = VILLAGE.HAZE[name] * (.8 + .2 * (1 - glow))
        if h:
            colr = colr * (1 - h) + haze[None, :, :] * h
        mask = ids > 0
        if name == 'village':
            mask &= ids != VILLAGE.WATER                     # the river shows the reflections under it
        elif name in ('far', 'mid', 'back'):
            mask[w0:w1 + 1] = False                          # covered by the river in BUFFER's own picture
        colours[name] = (colr, ids > 0)
        y0 = st.top()
        rgb = _dither(colr[y0:], _bayer(colr.shape[0] - y0, colr.shape[1], y0), sky=name in ('far', 'mid'))
        rgb[~mask[y0:]] = KEY
        strips[name] = (y0, np.ascontiguousarray(rgb))
    # the river: each layer above the water mirrored into it (as BUFFER's _reflect does, the ripple held still)
    rows = np.arange(w0, w1 + 1)
    src = np.clip(land.yg - 1 - (rows - land.yw) * 1.15, 0, land.H - 1).astype(int)
    depth = (rows - land.yw) / max(1, land.H - land.yw)
    ripple = np.round(np.sin(rows * 1.7) * (.3 + depth * 1.4)).astype(int)
    water = np.array(VILLAGE.M[VILLAGE.WATER][0], np.float32) * inten * tint
    k = (.40 + .28 * depth)[:, None, None]
    for name in ('far', 'mid', 'back', 'village'):
        breathe()
        colr, m = colours[name]
        L = colr.shape[1]
        xs = (np.arange(L)[None, :] + ripple[:, None]) % L
        a = colr[src[:, None], xs]; b = colr[src[:, None], (xs + 1) % L]
        mirrored = (a + b) * .5
        r = mirrored * (1 - k) * .9 + water[None, None, :] * k
        glint = (rows % 3 == 0)[:, None] & (np.sin(np.arange(L)[None, :] * .37 + rows[:, None] * 2.1) > .86)
        r = np.where(glint[..., None], r * 1.15 + 8, r)
        rgb = _dither(r, _bayer(len(rows), L, w0))
        rgb[~m[src[:, None], xs]] = KEY
        refl[name] = (w0, np.ascontiguousarray(rgb))
    return strips, refl, lut, glow


def sky_frame(g, t, hours, rise, sset, phase):
    """The sky alone (dithered, H x W x 3 uint8) with the river's mirror of it in the water rows."""
    key = (int(t), int(hours * 3600), round(rise, 4), round(sset, 4), round(phase, 4))
    if g._sky[0] != key:
        g._sky = (key, BUF.sky_base(g, t, hours, rise, sset, phase))
    base, alt, top, hor = g._sky[1]
    img = BUF.sky_live(g, base.copy(), t, alt)
    if g.style == 'monsoon':
        grey = img.mean(-1, keepdims=True)
        img = img * .45 + grey * .55 + np.array((6, 10, 12), np.float32)
    land = g.land
    w0, w1 = water_band(land)
    rows = np.arange(w0, w1 + 1)
    src = np.clip(land.yg - 1 - (rows - land.yw) * 1.15, 0, land.H - 1).astype(int)
    depth = (rows - land.yw) / max(1, land.H - land.yw)
    inten, tint, _, _ = VILLAGE.light(alt, hor)
    water = np.array(VILLAGE.M[VILLAGE.WATER][0], np.float32) * inten * tint
    k = (.40 + .28 * depth)[:, None, None]
    sky_part = img[:w0]
    q = np.clip(img + g.thr, 0, 255).astype(np.uint8) >> 3
    sky_lut, _ = BUF._lut()
    out = BUF.PALETTE_U8[sky_lut[q[..., 0], q[..., 1], q[..., 2]]]
    r = img[src] * (1 - k) * .9 + water[None, None, :] * k
    out[w0:w1 + 1] = _dither(r, g.thr[w0:w1 + 1])
    haze = VILLAGE._soft(img[min(g.H - 1, land.horizon)], max(3, g.W // 5)).mean(0)
    del sky_part
    return out, alt, top, hor, haze


class PanWindow(RIVER.RiverWindow):
    """RiverWindow's road and controls, drawn as a smooth pan: draw_into(target, (x, y)) each frame."""

    def __init__(self, pg, size, scale, clock=time.time, threaded=True, now=None):
        self._strips = None              # (version, strips, reflections, lut, glow)
        self._built = (None, 0.0)        # (altitude, when)
        self._sky = None                 # (version, rgb)
        self._sky_surf = (None, None)
        self._windows = {}
        self._version = 0
        self._haze = (120, 120, 140)
        super().__init__(pg, size, scale, clock=clock, threaded=threaded, now=now)

    # ---- the work on the thread (or done in place when unthreaded, for tests)
    def _light(self):
        local, (rise, sset), phase = self.sun_and_moon()
        hours = local.hour + local.minute / 60 + local.second / 3600
        return hours, rise, sset, phase

    def work_once(self):
        """One round: the sky; the strips when the light has moved. Returns the seconds it took."""
        c0 = time.perf_counter()
        hours, rise, sset, phase = self._light()
        t = self.clock() - self.t0
        rgb, alt, top, hor, haze = sky_frame(self.geo, t, hours, rise, sset, phase)
        with self.lock:
            self._version += 1
            self._sky = (self._version, rgb)
            self._haze = haze
        last_alt, when = self._built
        if self._strips is None or abs(alt - last_alt) > .004 or self.clock() - when > REBUILD_EVERY:
            body, bx, by = BUF.lights(self.geo, hours, rise, sset)
            strips, refl, lut, glow = build(self.geo.land, self.geo.style, alt, top, hor, t, bx / self.geo.W, haze,
                                            breathe=(lambda: time.sleep(.01)) if self.thread is not None else (lambda: None))
            with self.lock:
                self._strips = (self._version, strips, refl, lut, glow, alt, top, hor)
            self._built = (alt, self.clock())
        self.frames += 1
        return time.perf_counter() - c0

    def _run(self):
        while not self.stop.is_set():
            if self.clock() - self.wanted > 1.0 and self.frames:
                self.stop.wait(.25); continue
            try:
                cost = self.work_once()
            except Exception:
                import logging
                logging.exception('the river (pan)')
                self.stop.wait(2.0); continue
            self.stop.wait(max(1.0 / SKY_FPS - cost, .05))

    # ---- drawing, every frame, on the screen thread
    def _surface(self, rgb):
        pg = self.pg
        h, w = rgb.shape[:2]
        return pg.image.frombuffer(rgb.tobytes(), (w, h), 'RGB')

    def _window(self, name, kind, y0, rgb, version, ix):
        """The part of a strip the screen shows, scaled up, for whole-pixel offset ix (kept until ix moves)."""
        key = (name, kind)
        hit = self._windows.get(key)
        if hit is not None and hit[0] == version and hit[1] == ix:
            return hit[2]
        pg, S = self.pg, self.scale
        W = self.geo.W + 2
        L = rgb.shape[1]
        a = ix % L
        cols = (np.arange(W) + a) % L
        part = np.ascontiguousarray(rgb[:, cols])
        small = self._surface(part)
        big = pg.transform.scale(small, (W * S, part.shape[0] * S))
        big.set_colorkey(KEY)
        self._windows[key] = (version, ix, big)
        return big

    def draw_into(self, target, origin):
        """The picture at origin on target: the sky, then each layer at its exact place, then the living details."""
        pg, S = self.pg, self.scale
        self.wanted = self.clock()
        if self.thread is None:
            if self._sky is None or self.clock() - getattr(self, '_last_work', -99) > 1.0 / SKY_FPS:
                self._last_work = self.clock()
                self.work_once()
        with self.lock:
            sky, strips = self._sky, self._strips
        ox, oy = origin
        W, H = self.geo.W, self.geo.H
        area = pg.Rect(ox, oy, W * S, H * S)
        clip = target.get_clip()
        target.set_clip(area.clip(clip) if clip else area)
        try:
            if sky is not None:
                ver, rgb = sky
                if self._sky_surf[0] != ver:
                    self._sky_surf = (ver, pg.transform.scale(self._surface(rgb), (W * S, H * S)))
                target.blit(self._sky_surf[1], (ox, oy))
            else:
                target.fill((14, 18, 42), area)
            if strips is None:
                return
            ver, layers, refl, lut, glow, alt, top, hor = strips
            d = self.drive_time()
            land = self.geo.land
            offs = {name: d * land.speeds[name] - land.shift.get(name, 0) for name in VILLAGE.ORDER}
            plan = [(n, 'land', layers[n]) for n in ('far', 'mid', 'back')] + \
                   [(n, 'river', refl[n]) for n in ('far', 'mid', 'back', 'village')] + \
                   [(n, 'land', layers[n]) for n in ('village', 'fore')]
            for name, kind, (y0, rgb) in plan:
                off = offs[name]
                ix = math.floor(off)
                frac = off - ix
                surf = self._window(name, kind, y0, rgb, ver, ix)
                target.blit(surf, (ox - int(round(frac * S)), oy + y0 * S))
            self._details(target, ox, oy, offs, lut, glow, alt)
        finally:
            target.set_clip(clip)

    def _details(self, t, ox, oy, offs, lut, glow, alt):
        """The living things, where their layer has carried them: turbine blades, banners, flags, dust, lamps,
        fireflies. Positions are worked out in picture pixels (fractions kept) and drawn S screen pixels big."""
        pg, S = self.pg, self.scale
        land = self.geo.land
        W, H = self.geo.W, self.geo.H
        tt = self.clock() - self.t0
        haze = np.asarray(self._haze, np.float32)

        def dot(x, y, col, w=1, h=1):
            if -2 <= x < W + 2 and 0 <= y < H:
                t.fill(tuple(int(max(0, min(255, c))) for c in col), (ox + int(round(x * S)), oy + int(y) * S, w * S, h * S))

        mid = land.layers['mid']
        h = VILLAGE.HAZE['mid'] * (.8 + .2 * (1 - glow))
        tcol = lut[VILLAGE.FLAT, VILLAGE.TURB] * (1 - h) + haze * h
        for (tx, ty, r) in getattr(mid, 'turbines', []):
            sx = (tx - offs['mid']) % mid.L
            if -r <= sx < W + r:
                for b in range(3):
                    a = tt * 1.6 + tx + b * 2 * math.pi / 3
                    for k in range(1, r):
                        dot(sx + math.cos(a) * k, int(round(ty + math.sin(a) * k)), tcol)
        for name in ('back', 'village'):
            st = land.layers[name]
            off = offs[name]
            for (bx_, by_, n, m) in st.banners:
                sx = (bx_ - off) % st.L
                if -n <= sx < W:
                    hh = max(2, n // 3)
                    for k in range(n):
                        wave = int(round(math.sin(tt * 3.2 - k * .6) * (k / n) * 1.5))
                        notch = k > n * .7 and abs(k - n) < hh
                        for j in range(hh):
                            if notch and j == hh // 2:
                                continue
                            dot(sx + k, by_ + j + wave, lut[VILLAGE.FACE_R if j == hh - 1 else VILLAGE.FLAT, m])
            for (dx_, dy_) in st.dust:
                sx = (dx_ - off) % st.L
                if -20 <= sx < W + 20:
                    for k in range(14):
                        ph = (tt * .35 + k * .137 + dx_ * .01) % 1.0
                        xx = sx + math.sin(k * 2.3 + tt * .8) * 6 * ph + (k - 7) * .6
                        yy = int(dy_ - ph * 10 + math.cos(k + tt) * 1.5)
                        if ph < .7:
                            dot(xx, yy, (242, 196, 52))
            for (fx, fy) in st.flags:
                sx = (fx - off) % st.L
                if 0 <= sx < W - 4:
                    for k in range(3):
                        yy = fy + (1 if (k + int(tt * 4)) % 3 == 0 else 0)
                        dot(sx + k, yy, lut[VILLAGE.FLAT, VILLAGE.FLAG])
                        if k < 2:
                            dot(sx + k, yy + 1, lut[VILLAGE.FACE_R, VILLAGE.FLAG])
            if glow > .2:
                for (lx, ly) in st.lamps:
                    sx = (lx - off) % st.L
                    if 0 <= sx < W and math.sin(tt * 7 + lx) > -.7:
                        dot(sx, ly, (255, 214, 124))
        if alt < -.05:
            for (fx, fy, ph) in land.flies:
                xx = (fx + 6 * math.sin(tt * .7 + ph)) % W; yy = int(fy + 3 * math.sin(tt * 1.1 + ph * 2))
                if math.sin(tt * 2.3 + ph * 3) > .4:
                    dot(xx, yy, (220, 240, 120))

    def get(self):
        """Compatibility: the picture as one surface (the tests and anything else that wants it whole)."""
        pg, S = self.pg, self.scale
        surf = pg.Surface((self.geo.W * S, self.geo.H * S))
        self.draw_into(surf, (0, 0))
        return surf

    def moving(self):
        return super().moving()
