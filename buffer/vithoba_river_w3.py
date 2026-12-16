#!/usr/bin/env python3
"""VITHOBA W3-7: BUFFER's river road on the G9, with the villages under your hand.

The sun, the moon and the sky's colours always follow the real clock (as on the Pis). Only the road moves, and it
works like a player:
  PLAY / PAUSE   the drive goes on, or stops where it is
  ‹‹  ››         the town before, the town after (the road glides there)
  the track      the whole road with its seven towns marked: click anywhere on it to glide there, or drag the knob
  LIVE           back to where the road is on the shared clock (as the Pis show it), playing
The wheel over the river glides a little back or on. Every move is a glide, never a jump, drawn at 30 frames a
second while it moves (BUFFER's usual 12 when it is still).
The Pis' BUFFER module is used as it is; this one only gives the land its own time.
"""
from __future__ import annotations
import time

import numpy as np

import vithoba_buffer_v538 as BUF
import vithoba_village_v538 as VILLAGE

MOVING_FPS = 30.0


def frame(g, t, drive, hours, rise=6.4, sset=18.4, moon_phase=0.5):
    """BUFFER's frame, with the land at its own time `drive` and the sky, clouds and plane at t."""
    key = (int(t), int(hours * 3600), round(rise, 4), round(sset, 4), round(moon_phase, 4))
    if g._sky[0] != key:
        g._sky = (key, BUF.sky_base(g, t, hours, rise, sset, moon_phase))
    base, alt, top, hor = g._sky[1]
    img = BUF.sky_live(g, base.copy(), t, alt)
    if g.style == 'monsoon':
        grey = img.mean(-1, keepdims=True)
        img = img * .45 + grey * .55 + np.array((6, 10, 12), np.float32)
    body, bx, by = BUF.lights(g, hours, rise, sset)
    img, land = VILLAGE.scene(g.land, drive, alt, top, hor, img, sun_x=bx / g.W, style=g.style)
    q = np.clip(img + g.thr, 0, 255).astype(np.uint8) >> 3
    sky_lut, land_lut = BUF._lut()
    idx = np.where(land, land_lut[q[..., 0], q[..., 1], q[..., 2]], sky_lut[q[..., 0], q[..., 1], q[..., 2]])
    return BUF.PALETTE_U8[idx]


def _ease(f):
    f = max(0.0, min(1.0, f))
    return f * f * (3 - 2 * f)


class RiverWindow(BUF.SunsetWindow):
    """SunsetWindow whose road plays, pauses, glides to a town or a point, and returns to live; the sky stays live."""

    def __init__(self, *a, **kw):
        self.anchor = (0.0, None)  # (drive time, clock time it was set) while off the live road
        self.playing = True
        self.glide = None          # (offset to fade out, started, seconds)
        self.scrubbing = False
        super().__init__(*a, **kw)

    # ---- where the road is
    def _raw(self, now):
        d, at = self.anchor
        if at is None:                                   # live: the shared clock's place
            return now - self.t0
        return d + ((now - at) if self.playing else 0.0)

    def drive_time(self, now=None):
        """Where the road is drawn: the true place plus whatever is left of a glide."""
        now = self.clock() if now is None else now
        d = self._raw(now)
        if self.glide is not None:
            off, start, dur = self.glide
            f = (now - start) / dur
            if f >= 1:
                self.glide = None
            else:
                d += off * (1 - _ease(f))
        return d

    def target_time(self):
        """Where the road is going (what the bar names while a glide is still under way)."""
        return self._raw(self.clock())

    def live(self):
        return self.anchor[1] is None

    def moving(self):
        return self.glide is not None or self.scrubbing

    def loop_seconds(self):
        land = self.geo.land
        return land.L / land.speeds['village']

    def towns(self):
        """[(kind, centre drive time)] for the seven towns, in order along the road."""
        land = self.geo.land
        v = land.speeds['village']
        return [(kind, ((x0 + x1) / 2 - land.W / 2) / v) for kind, x0, x1, _ in land.plan if kind != 'country']

    def fraction(self, d=None):
        """Where on the whole road (0..1) a drive time is."""
        land = self.geo.land
        d = self.drive_time() if d is None else d
        return ((d * land.speeds['village'] + land.W / 2) % land.L) / land.L

    def where(self, d=None):
        """(kind or 'country', index of the town there or next, next town's kind)."""
        land = self.geo.land
        d = self.target_time() if d is None else d
        kind, x0, x1, nxt = land.place(d)
        names = [k for k, _ in self.towns()]
        here = kind if kind != 'country' else nxt
        return kind, (names.index(here) if here in names else 0), nxt

    # ---- the controls
    def _set(self, d, glide=True):
        now = self.clock()
        shown = self.drive_time(now)
        self.anchor = (d, now)
        if glide:
            off = shown - d
            if abs(off) > .01:
                self.glide = (off, now, min(1.6, .45 + abs(off) / 140.0))
        else:
            self.glide = None

    def play(self):
        if not self.playing:
            now = self.clock()
            self.anchor = (self._raw(now), now) if not self.live() else self.anchor
            self.playing = True

    def pause(self):
        if self.playing:
            now = self.clock()
            self.anchor = (self._raw(now), now)
            self.playing = False

    def toggle(self):
        self.pause() if self.playing else self.play()

    def go_live(self):
        now = self.clock()
        shown = self.drive_time(now)
        self.anchor = (0.0, None); self.playing = True
        loop = self.loop_seconds()
        off = (shown - self._raw(now) + loop / 2) % loop - loop / 2      # the short way round the loop
        if abs(off) > .01:
            self.glide = (off, now, min(1.6, .45 + abs(off) / 140.0))

    def nudge(self, seconds):
        """The wheel: a little back (negative) or on, gliding; it adds up while you turn it."""
        self._set(self.target_time() + seconds)

    def go_to(self, index):
        towns = self.towns()
        if not towns:
            return
        kind, centre = towns[index % len(towns)]
        loop = self.loop_seconds()
        d = self.target_time()
        k = round((d - centre) / loop)                       # the nearest pass of that town: the short way
        self._set(centre + k * loop)

    def step_town(self, step):
        kind, i, nxt = self.where()
        towns = self.towns()
        d = self.target_time()
        loop = self.loop_seconds()
        here = towns[i][1]
        rel = (d - here + loop / 2) % loop - loop / 2         # how far past that town's centre the road is
        in_town = kind != 'country'
        if step > 0:
            self.go_to(i + 1 if in_town else i)                 # from open country, the town ahead
        else:
            self.go_to(i if (in_town and rel > 2) else i - 1)   # well into a town: its centre; else the one before

    def seek(self, fraction, glide=True):
        """The track: a point along the whole road (0..1), the short way from here."""
        land = self.geo.land
        v = land.speeds['village']
        loop = self.loop_seconds()
        target = (fraction * land.L - land.W / 2) / v
        d = self.target_time()
        k = round((d - target) / loop)
        self._set(target + k * loop, glide)

    def drag(self, dx_screen, scale):
        """A sideways drag on the river itself: the land follows the hand, no glide."""
        v = self.geo.land.speeds['village']
        self._set(self.target_time() - dx_screen / max(1, scale) / v, glide=False)

    def _kick(self):
        self._drawn = 0.0

    # ---- drawing: faster while the road glides
    def fps(self):
        return MOVING_FPS if self.moving() else BUF.FPS

    def render_once(self):
        t = self.clock() - self.t0
        local, (rise, sset), phase = self.sun_and_moon()
        hours = local.hour + local.minute / 60 + local.second / 3600
        c0 = time.perf_counter()
        arr = frame(self.geo, t, self.drive_time(), hours, rise, sset, phase)
        cost = time.perf_counter() - c0
        with self.lock:
            self._fresh = (arr.tobytes(), (self.geo.W, self.geo.H)); self.cost = cost; self.frames += 1
            if cost > self.MAX_COST and self.frames > 1:
                self.still = True
        return cost

    def _run(self):
        while not self.stop.is_set():
            if self.still:
                return
            if self.clock() - self.wanted > 1.0 and self.frames:
                self.stop.wait(0.25); continue
            try:
                cost = self.render_once()
            except Exception:
                self.still = True; return
            self.stop.wait(max(1.0 / self.fps() - cost, 1.5 * cost, 0.01))

    def get(self):
        if self.thread is None and self.moving():
            self._drawn = 0.0                       # unthreaded (tests): draw every call while moving
        return super().get()
