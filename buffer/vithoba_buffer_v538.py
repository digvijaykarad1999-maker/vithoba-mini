#!/usr/bin/env python3
"""VITHOBA v5.38 BUFFER: the F5 page is a car window. The country of the old Maharashtrian villages slides past
(Alandi and Pandharpur in spirit: black-stone temples, wadas of lime and teak under tiled roofs, deepmalas, the
ghat, the warkaris; see vithoba_village_v538.py) while the sky stays true to the real clock: the sun sits where
it really is between today's sunrise and sunset in Pune, and after dark the moon crosses in its real phase.
NEO-PUNE (the drive) is a tab inside BUFFER and only runs while that tab is on screen.

  - The headline and the weather sit in a band under the picture now, so nothing covers the village.
  - Headlines: Indian politics, education policy and institutions, from RSS feeds (no account, no key).
    The feed list is ~/cyberdeck-ui/buffer_feeds.json if you make one (see DEFAULT_FEEDS); the last headlines
    are kept in ~/cyberdeck-ui/buffer_news.json so they show at once next time.
  - Drawing cost: the picture is drawn on its own thread at most 12 times a second, at a quarter (or, on the
    small screens, half) of the screen size, and only while BUFFER is on screen. The still part of the sky is
    worked out once a second; each frame only slides the scenery layers along and dithers.
"""
from __future__ import annotations
import email.utils
import html
import json
import math
import os
from pathlib import Path
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET

import numpy as np

import vithoba_village_v538 as VILLAGE

VERSION = '5.38'
LOOP = 60.0                       # the plane crosses once in this many seconds
FPS = 12.0
MODES = ('sunset', 'drive')
LOOK = {'style': 'silhouette', 'ghat': 'small', 'far_bank': True}   # the look you chose: A, the town across a wide river
NEWS_EVERY = 30 * 60
NEWS_MAX_BYTES = 2_000_000
HEADLINE_SECONDS = 10.0
GN = 'https://news.google.com/rss/search?q=%s&hl=en-IN&gl=IN&ceid=IN:en'
DEFAULT_FEEDS = (
    {'topic': 'POLITICS', 'url': GN % 'India+politics+Parliament'},
    {'topic': 'POLITICS', 'url': 'https://www.thehindu.com/news/national/feeder/default.rss'},
    {'topic': 'EDUCATION', 'url': GN % 'education+policy+India+NEP'},
    {'topic': 'EDUCATION', 'url': 'https://www.thehindu.com/education/feeder/default.rss'},
    {'topic': 'INSTITUTIONS', 'url': GN % 'UGC+OR+AICTE+OR+CBSE+OR+NCERT'},
    {'topic': 'INSTITUTIONS', 'url': GN % '%22MIT-WPU%22+OR+MAEER+OR+%22MIT+Pune%22'},
)
TOPIC_COLOURS = {'POLITICS': (230, 176, 54), 'EDUCATION': (95, 211, 216), 'INSTITUTIONS': (134, 194, 118)}

# ---------------------------------------------------------------- the sunset
BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0)
PALETTE = np.array([
    (8, 9, 12), (14, 18, 42), (22, 33, 84), (40, 62, 132), (39, 126, 130), (62, 168, 170),
    (96, 38, 82), (152, 70, 44), (228, 122, 34), (211, 158, 70), (230, 176, 54), (224, 200, 151),
    (244, 226, 180), (20, 112, 98), (24, 40, 36), (60, 40, 70),
    (126, 40, 58), (184, 72, 60), (248, 150, 72), (92, 58, 112), (48, 38, 82), (30, 24, 50),
    (250, 214, 120), (140, 96, 150),
    (236, 170, 110), (196, 130, 118), (112, 118, 170), (70, 92, 150),
    (84, 136, 200), (128, 176, 218), (180, 212, 224), (255, 248, 220), (210, 226, 226),
] + sorted({tuple(int(min(255, v)) for v in c) for c in [
    tuple(np.array(base) * k * np.array(tint)) for base, glow in VILLAGE.M.values()
    for k, tint in ((1.0, (1, 1, 1)), (.66, (1.04, .96, .94)), (.30, (.66, .74, 1.12)))] + [g for _, g in VILLAGE.M.values() if g]}) + [
    (255, 214, 124), (255, 190, 90), (220, 240, 120), (110, 124, 160), (84, 96, 136), (58, 64, 104), (44, 46, 76), (34, 32, 58),
    (92, 62, 112), (70, 50, 88), (52, 38, 70), (120, 84, 120), (150, 110, 130), (136, 150, 180), (96, 120, 110),
], dtype=np.float32)
PALETTE_U8 = PALETTE.astype(np.uint8)
SKY_COLOURS = 33                  # the first 33 are the sky's own
_LUT = None


def _lut():
    """Nearest palette colour for every 8-step RGB cell (32 x 32 x 32), built once: one table for the sky
    (only the sky colours, so it stays clean), one for the land (every colour)."""
    global _LUT
    if _LUT is None:
        c = (np.arange(32, dtype=np.float32) * 8 + 4)
        r, g, b = np.meshgrid(c, c, c, indexing='ij')
        q = np.stack([r, g, b], -1).reshape(-1, 3)
        tables = []
        for pal in (PALETTE[:SKY_COLOURS], PALETTE):
            out = np.empty(len(q), np.uint8)
            for i in range(0, len(q), 4096):                # in slices, so it never needs much memory
                out[i:i + 4096] = ((q[i:i + 4096, None, :] - pal[None, :, :]) ** 2).sum(-1).argmin(-1)
            tables.append(out.reshape(32, 32, 32))
        _LUT = tuple(tables)
    return _LUT


SKY_STOPS = (   # sun altitude -> (top of the sky, the horizon)
    (-0.30, (6, 8, 22), (24, 22, 58)),
    (-0.14, (14, 16, 44), (74, 40, 92)),
    (-0.04, (30, 26, 72), (170, 60, 70)),
    (0.03, (44, 44, 104), (246, 120, 60)),
    (0.12, (40, 64, 128), (248, 168, 84)),
    (0.26, (46, 88, 152), (246, 196, 118)),
    (0.55, (54, 106, 180), (176, 204, 200)),
    (1.00, (58, 118, 194), (150, 200, 214)),
)


def _mix(a, b, f):
    return tuple(a[i] + (b[i] - a[i]) * f for i in range(3))


def sky_colours(alt):
    for (a0, t0, h0), (a1, t1, h1) in zip(SKY_STOPS, SKY_STOPS[1:]):
        if alt <= a1:
            f = 0.0 if a1 == a0 else max(0.0, min(1.0, (alt - a0) / (a1 - a0)))
            return _mix(t0, t1, f), _mix(h0, h1, f)
    return SKY_STOPS[-1][1], SKY_STOPS[-1][2]


def solar(hours, rise, sset):
    """(altitude, day fraction or None) for a local clock time: altitude 0..1 by day (0 at sunrise and
    sunset, 1 at noon), down to -0.3 about two hours into the night."""
    if rise <= hours <= sset:
        day = (hours - rise) / (sset - rise)
        return math.sin(math.pi * day), day
    gap = (hours - sset) % 24 if hours > sset else (rise - hours) % 24
    gap = min(gap, (hours - sset) % 24, (rise - hours) % 24)
    return -0.3 * min(1.0, gap / 2.0), None


def night_fraction(hours, rise, sset):
    """How far through the night (0 at sunset, 1 at sunrise)."""
    length = (rise + 24 - sset) % 24 or 12
    return ((hours - sset) % 24) / length


class Geometry:
    """Everything about the picture that does not change from frame to frame, for one size: the dither
    pattern, the stars, and the village scenery (drawn once, slid along every frame)."""
    def __init__(self, W, H, seed=5, look=None):
        self.W, self.H = W, H
        look = dict(LOOK, **(look or {}))
        self.style = look['style']
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
        self.xs, self.ys = xs, ys
        self.v = ys / (H - 1)
        self.thr = (BAYER[ys.astype(int) % 4, xs.astype(int) % 4].astype(np.float32) - .5)[..., None] * 44
        self.horizon = H * .55                     # the sun rises and sets behind the far Sahyadris
        rng = np.random.default_rng(seed + 11)
        self.stars = [(int(rng.integers(0, W)), int(rng.integers(0, int(H * .5))), float(rng.uniform(0, 6.28))) for _ in range(max(12, W // 9))]
        self.land = VILLAGE.Landscape(W, H, ghat=look['ghat'], far_bank=look['far_bank'])
        self._sky = (None, None)


def _plane(p, W, H):
    """Where the plane is (or None): p is how far through its minute; it crosses right to left mid-minute."""
    if not (.12 <= p <= .72):
        return None
    f = (p - .12) / .60
    x = W + 12 - (W + 30) * f
    y = H * .20 + H * .05 * math.sin(f * math.pi) - H * .03 * f
    return x, y


PLANE = (  # (dx, dy, kind) with the nose at dx=0, flying left. b body, w wing, t tail
    [(i, 0, 'b') for i in range(0, 10)] + [(1, -1, 'b'), (2, -1, 'b')] +
    [(4, 1, 'w'), (5, 1, 'w'), (6, 1, 'w'), (5, 2, 'w'), (6, 2, 'w')] +
    [(8, -1, 't'), (9, -1, 't'), (9, -2, 't'), (9, -3, 't')]
)


def lights(g, hours, rise=6.4, sset=18.4):
    """Where the sun or the moon is in the picture: ('sun' or 'moon', x, y). It depends only on the clock,
    never on how far the car has gone: the scenery passes, the sky stays."""
    W, H = g.W, g.H
    alt, day = solar(hours, rise, sset)
    if day is not None:
        return 'sun', W * (.06 + .88 * day), g.horizon - max(alt, 0.0) * (g.horizon - H * .15)
    nf = night_fraction(hours, rise, sset)
    return 'moon', W * (.10 + .80 * nf), H * .21 + H * .19 * (2 * nf - 1) ** 2


def sky_base(g, t, hours, rise=6.4, sset=18.4, moon_phase=0.5):
    """The still part of the sky for a local clock time: the gradient, the sun or the moon where they really
    are, their glow, the clouds. Returns (image H x W x 3 float, sun altitude, top colour, horizon colour)."""
    W, H = g.W, g.H
    alt, day = solar(hours, rise, sset)
    top, hor = sky_colours(alt)
    v = g.v[..., None]
    img = np.array(top, np.float32) * (1 - v ** 1.25) + np.array(hor, np.float32) * v ** 1.25
    dusk = max(0.0, 1 - abs(alt - .02) / .20)
    band = np.exp(-((g.v - .46) / .14) ** 2)[..., None] * dusk * .55                       # the rose band
    img = img * (1 - band) + np.array((150, 60, 96), np.float32) * band
    breathe = 1 + .05 * math.sin(2 * math.pi * t / 6.0) + .02 * math.sin(2 * math.pi * t / 2.3)
    low = max(0.0, min(1.0, (.30 - alt) / .30))                 # 1 near the horizon, 0 high in the sky
    body, bx, by = lights(g, hours, rise, sset)
    if body == 'sun':                                            # the sun, where it really is
        sx, sy = bx, by
        squash = 1.0 + max(0.0, (.12 - alt)) * 2.2
        d = np.hypot(g.xs - sx, (g.ys - sy) * squash)
        R = H * (.20 + .26 * low) * breathe
        glow = np.exp(-(d / R) ** 2)[..., None] * (.55 + .45 * low)
        warm = np.array(_mix((255, 248, 222), (246, 110, 56), low), np.float32)
        img = img * (1 - glow * .8) + warm * glow * .8
        rs = H * .075
        disc = d < rs
        core = np.array(_mix((255, 250, 228), (250, 150, 72), low), np.float32)
        img[disc] = core
        if alt < .12:                                          # the cut bands across the setting or rising sun
            k = max(1, int(H / 157 * 1.5))
            for off in (.25, .5, .72):
                yb = int(sy + rs * off)
                sl = slice(max(0, yb), min(H, yb + k))
                img[sl][disc[sl]] = img[sl][disc[sl]] * .55
    else:                                                        # the moon, in its real phase
        mx, my = bx, by
        d = np.hypot(g.xs - mx, g.ys - my)
        glow = np.exp(-(d / (H * .30 * breathe)) ** 2)[..., None]
        img = img * (1 - glow * .35) + np.array((150, 150, 190), np.float32) * glow * .35
        r = H * .065; lit = math.cos(2 * math.pi * moon_phase)
        dx = (g.xs - mx) / r; dy = (g.ys - my) / r
        inside = dx ** 2 + dy ** 2 < 1
        edge = np.sqrt(np.clip(1 - dy ** 2, 0, 1))
        lit_mask = (dx > edge * lit) if moon_phase < .5 else (dx < -edge * lit)
        img[inside] = (40, 44, 70)
        img[inside & lit_mask] = (236, 226, 196)
    # clouds, lit from below by the sun
    under = np.array(_mix((246, 240, 232), (200, 70, 80), low) if alt > -.1 else (60, 44, 92), np.float32)
    for i, (cy, ln, a, spd) in enumerate(((.14, .16, .30, .9), (.24, .22, .34, .6), (.33, .13, .28, .45), (.41, .20, .24, .3))):
        cx = (W * (.18 + .23 * i) + t * spd * W / 441) % (W * 1.3) - W * .15
        y0, y1 = max(0, int(H * (cy - .08))), min(H, int(H * (cy + .08)) + 1)
        dd = ((g.xs[y0:y1] - cx) / (W * ln)) ** 2 + ((g.ys[y0:y1] - H * cy) / (H * .035)) ** 2
        c = np.exp(-dd * 2.0)[..., None] * a
        img[y0:y1] = img[y0:y1] * (1 - c) + under * c
    return img, alt, top, hor


def sky_live(g, img, t, alt):
    """The moving bits of the sky, drawn into img: twinkling stars and the plane with its contrail."""
    W, H = g.W, g.H
    night = max(0.0, min(1.0, -alt / .14))
    if night > 0:
        for x, y, ph in g.stars:
            if y < H * .5 and math.sin(t * 1.7 + ph) > -.3 and (x * 7 + y) % 10 < night * 10:
                img[y, x] = img[y, x] * (1 - night) + np.array((236, 226, 196)) * night
    pl = _plane((t % LOOP) / LOOP, W, H)
    if pl is not None:
        px, py = pl
        body = np.array((30, 24, 44), np.float32) if alt < .05 else np.array((40, 36, 58), np.float32)
        trail = np.array(_mix((236, 214, 190), (160, 110, 150), max(0.0, min(1.0, (.1 - alt) / .3))), np.float32)
        for k in range(12, int(W * .16)):
            xx = int(px + k); yy = int(round(py + (k - 12) * .015 * H / 60))
            if 0 <= xx < W and 0 <= yy < H and ((xx + yy) % 2 == 0 or k < 24):
                fade = max(0.0, 1 - k / (W * .16))
                img[yy, xx] = img[yy, xx] * (1 - .6 * fade) + trail * .6 * fade
        for dx, dy, kind in PLANE:
            xx, yy = int(px) + dx, int(py) + dy
            if 0 <= xx < W and 0 <= yy < H:
                img[yy, xx] = body
        blink = (t % 1.0) < .18
        strobe = (t % 1.3) < .09
        for (dx, dy, col, on) in ((5, 2, (240, 60, 60), blink), (9, -3, (250, 250, 250), strobe)):
            xx, yy = int(px) + dx, int(py) + dy
            if on and 0 <= xx < W and 0 <= yy < H:
                img[yy, xx] = col
    return img


def frame(g, t, hours, rise=6.4, sset=18.4, moon_phase=0.5):
    """One frame (numpy uint8, H x W x 3) for a local clock time `hours`: the sky as it really is now, and the
    village sliding past as from a car window. t is seconds of animation (the drive, clouds, plane, flags).
    The still sky is worked out at most once a second and kept; everything else is drawn every frame."""
    key = (int(t), int(hours * 3600), round(rise, 4), round(sset, 4), round(moon_phase, 4))
    if g._sky[0] != key:
        g._sky = (key, sky_base(g, t, hours, rise, sset, moon_phase))
    base, alt, top, hor = g._sky[1]
    img = sky_live(g, base.copy(), t, alt)
    if g.style == 'monsoon':                         # a soft grey monsoon sky over the same sun and moon
        grey = img.mean(-1, keepdims=True)
        img = img * .45 + grey * .55 + np.array((6, 10, 12), np.float32)
    body, bx, by = lights(g, hours, rise, sset)
    img, land = VILLAGE.scene(g.land, t, alt, top, hor, img, sun_x=bx / g.W, style=g.style)
    q = np.clip(img + g.thr, 0, 255).astype(np.uint8) >> 3
    sky_lut, land_lut = _lut()
    idx = np.where(land, land_lut[q[..., 0], q[..., 1], q[..., 2]], sky_lut[q[..., 0], q[..., 1], q[..., 2]])
    return PALETTE_U8[idx]


class SunsetWindow:
    """The sky, drawn on its own thread at most FPS times a second and only while it is wanted
    (get() called in the last second). get() returns a pygame surface scaled up by `scale`.
    now() gives the local datetime (the real clock unless a test passes its own)."""
    MAX_COST = 3.0

    def __init__(self, pg, size, scale, clock=time.time, threaded=True, now=None):
        import datetime as dt
        self.pg, self.size, self.scale, self.clock = pg, size, scale, clock
        self.now = now or dt.datetime.now
        self.day = None; self.times = (6.4, 18.4); self.phase = .5
        self.geo = Geometry(*size)
        self.lock = threading.Lock(); self.stop = threading.Event()
        self.wanted = 0.0; self._fresh = None; self.surface = None; self.cost = 0.0; self.frames = 0; self.still = False
        self.t0 = clock()
        self.thread = None
        if threaded:
            self.thread = threading.Thread(target=self._run, name='vithoba-buffer', daemon=True)
            self.thread.start()

    def sun_and_moon(self):
        """Today's sunrise and sunset (local hours) and the moon's phase, worked out once a day."""
        local = self.now()
        if self.day != local.date():
            self.day = local.date()
            try:
                import vithoba_stone_v534 as STONE
                import vithoba_ornament_v534 as N
                import datetime as dt
                self.times = STONE.sun_times(self.day)
                self.phase = N.moon_phase(local.astimezone(dt.timezone.utc) if local.tzinfo else dt.datetime.now(dt.timezone.utc))
            except Exception:
                pass
        return local, self.times, self.phase

    def render_once(self):
        t = self.clock() - self.t0
        local, (rise, sset), phase = self.sun_and_moon()
        hours = local.hour + local.minute / 60 + local.second / 3600
        c0 = time.perf_counter()
        arr = frame(self.geo, t, hours, rise, sset, phase)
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
            self.stop.wait(max(1.0 / FPS - cost, 2 * cost, 0.02))

    def get(self):
        pg = self.pg
        self.wanted = self.clock()
        if self.thread is None and (self.surface is None or self.clock() - getattr(self, '_drawn', 0) >= 1.0 / FPS):
            try:
                self.render_once(); self._drawn = self.clock()
            except Exception:
                pass
        with self.lock:
            fresh, self._fresh = self._fresh, None
        if fresh is not None:
            data, size = fresh
            try:
                small = pg.image.frombuffer(data, size, 'RGB')
                self.surface = pg.transform.scale(small, (size[0] * self.scale, size[1] * self.scale))
            except Exception:
                pass
        if self.surface is None:
            self.surface = pg.Surface((self.size[0] * self.scale, self.size[1] * self.scale)); self.surface.fill((14, 16, 40))
        return self.surface

    def close(self):
        self.stop.set()
        if self.thread is not None:
            self.thread.join(timeout=2)


# ---------------------------------------------------------------- the headlines
def _text(el, name):
    x = el.find(name)
    return (x.text or '').strip() if x is not None and x.text else ''


def parse_rss(data, topic, now=None):
    """Headlines from one RSS document: [{'topic','title','source','when'}]. Titles only, cleaned."""
    now = time.time() if now is None else now
    if isinstance(data, bytes):
        data = data[:NEWS_MAX_BYTES]
    if b'<!ENTITY' in (data if isinstance(data, bytes) else data.encode('utf-8', 'ignore'))[:4000]:
        return []                                              # no entity declarations, ever
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return []
    channel = root.find('channel')
    feed_name = _text(channel, 'title') if channel is not None else ''
    out = []
    for item in root.iter('item'):
        title = html.unescape(re.sub(r'<[^>]+>', '', _text(item, 'title')))
        title = re.sub(r'\s+', ' ', title).strip()
        if not title:
            continue
        source = _text(item, 'source')
        if not source:
            source = re.sub(r'\s*[-|:]\s*(Google News|RSS|Feed).*$', '', feed_name).strip() or 'RSS'
        if source and title.endswith(' - ' + source):
            title = title[:-len(' - ' + source)].rstrip()
        when = 0.0
        pub = _text(item, 'pubDate')
        if pub:
            try:
                when = email.utils.parsedate_to_datetime(pub).timestamp()
            except (TypeError, ValueError, IndexError, OverflowError):
                when = 0.0
        if when > now + 3600:
            when = now
        out.append({'topic': topic, 'title': title[:220], 'source': source[:60], 'when': when})
    return out


def merge_headlines(lists, per_topic=8, limit=24):
    """Newest first within each topic, no repeats, topics taken in turn."""
    seen = set(); by_topic = {}
    for items in lists:
        for h in items:
            key = re.sub(r'\W+', '', h['title'].lower())[:80]
            if key in seen:
                continue
            seen.add(key)
            by_topic.setdefault(h['topic'], []).append(h)
    for k in by_topic:
        by_topic[k] = sorted(by_topic[k], key=lambda h: -h['when'])[:per_topic]
    order = [k for k in ('POLITICS', 'EDUCATION', 'INSTITUTIONS') if k in by_topic] + sorted(k for k in by_topic if k not in TOPIC_COLOURS)
    out = []
    for i in range(per_topic):
        for k in order:
            if i < len(by_topic[k]):
                out.append(by_topic[k][i])
    return out[:limit]


def age_text(when, now=None):
    if not when:
        return ''
    s = (time.time() if now is None else now) - when
    if s < 90: return 'just now'
    if s < 3600: return '%d min ago' % (s // 60)
    if s < 86400: return '%d h ago' % (s // 3600)
    return '%d d ago' % (s // 86400)


def _fetch(url, timeout=12):
    req = urllib.request.Request(url, headers={'User-Agent': 'Vithoba/%s (Raspberry Pi dashboard; headlines only)' % VERSION,
                                               'Accept': 'application/rss+xml, application/xml, text/xml'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(NEWS_MAX_BYTES + 1)


class NewsFeed:
    """Headlines, fetched on a thread every NEWS_EVERY seconds once start() has been called."""
    def __init__(self, home, fetch=_fetch, clock=time.time):
        self.home = Path(home); self.fetch = fetch; self.clock = clock
        self.lock = threading.Lock(); self.stop = threading.Event(); self.thread = None
        self.items = []; self.updated = 0.0; self.note = 'HEADLINES NOT FETCHED YET'; self.failed = 0
        cache = self.home / 'buffer_news.json'
        try:
            data = json.loads(cache.read_text())
            if isinstance(data, dict) and isinstance(data.get('items'), list):
                self.items = [h for h in data['items'] if isinstance(h, dict) and h.get('title')][:24]
                self.updated = float(data.get('updated', 0))
                if self.items:
                    self.note = 'KEPT FROM LAST TIME'
        except (OSError, ValueError, TypeError):
            pass

    def feeds(self):
        path = self.home / 'buffer_feeds.json'
        try:
            data = json.loads(path.read_text())
            feeds = [f for f in data if isinstance(f, dict) and str(f.get('url', '')).startswith('https://') and f.get('topic')]
            if feeds:
                return [{'topic': str(f['topic']).upper()[:16], 'url': f['url']} for f in feeds][:12]
        except (OSError, ValueError, TypeError):
            pass
        return list(DEFAULT_FEEDS)

    def refresh(self):
        lists = []; ok = 0
        for f in self.feeds():
            try:
                data = self.fetch(f['url'])
                if len(data) > NEWS_MAX_BYTES:
                    continue
                items = parse_rss(data, f['topic'], self.clock())
                if items:
                    ok += 1; lists.append(items)
            except Exception:
                continue
        now = self.clock()
        with self.lock:
            if ok:
                self.items = merge_headlines(lists); self.updated = now; self.failed = 0
                self.note = '%d HEADLINES · %d OF %d FEEDS' % (len(self.items), ok, len(self.feeds()))
                try:
                    tmp = self.home / '.buffer_news.json.tmp'
                    tmp.write_text(json.dumps({'updated': now, 'items': self.items}))
                    os.replace(tmp, self.home / 'buffer_news.json')
                except OSError:
                    pass
            else:
                self.failed += 1
                self.note = 'HEADLINES OFFLINE' + (' · SHOWING %s' % age_text(self.updated, now).upper() if self.items else '')
        return ok

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, name='vithoba-news', daemon=True)
            self.thread.start()

    def _run(self):
        self.stop.wait(2.0)
        while not self.stop.is_set():
            self.refresh()
            wait = NEWS_EVERY if not self.failed else min(NEWS_EVERY, 120 * self.failed)
            self.stop.wait(wait)

    def snapshot(self):
        with self.lock:
            return list(self.items), self.note, self.updated

    def close(self):
        self.stop.set()


# ---------------------------------------------------------------- the page
def aqi_band(aqi):
    if aqi is None: return 'NO READING', (163, 154, 130)
    a = float(aqi)
    for top, name, col in ((50, 'GOOD', (134, 194, 118)), (100, 'MODERATE', (230, 176, 54)), (150, 'POOR FOR SENSITIVE', (228, 122, 34)),
                           (200, 'UNHEALTHY', (200, 70, 60)), (300, 'VERY UNHEALTHY', (170, 70, 150))):
        if a <= top:
            return name, col
    return 'HAZARDOUS', (150, 40, 60)


class Buffer:
    """F5: the mode (sunset or drive), the sunset window, the headlines, and the overlay."""
    HEAD = (241, 227, 194); SUB = (207, 196, 168); DIM = (163, 154, 130); AMBER = (230, 176, 54)
    CYAN = (95, 211, 216); GOLD = (211, 158, 70)

    def __init__(self, pg, home, weather=None, threaded=True, clock=time.time, fetch=_fetch):
        self.pg, self.home, self.weather, self.threaded, self.clock = pg, Path(home), weather, threaded, clock
        self.mode = 'sunset'
        self.windows = {}
        self.news = NewsFeed(self.home, fetch=fetch, clock=clock)
        self.news_started = False
        self.index = 0; self.shown_at = clock()
        self.hits = []

    # ---- mode
    def set_mode(self, mode):
        if mode in MODES:
            self.mode = mode
        return self.mode

    def toggle(self):
        return self.set_mode('drive' if self.mode == 'sunset' else 'sunset')

    def driving(self):
        return self.mode == 'drive'

    # ---- headlines
    def headline(self, step):
        items, _, _ = self.news.snapshot()
        if items:
            self.index = (self.index + step) % len(items); self.shown_at = self.clock()
        return self.index

    def current(self):
        items, note, updated = self.news.snapshot()
        if not items:
            return None, 0, 0, note
        if self.clock() - self.shown_at >= HEADLINE_SECONDS:
            self.index = (self.index + 1) % len(items); self.shown_at = self.clock()
        self.index %= len(items)
        return items[self.index], self.index, len(items), note

    def window(self, size, scale):
        key = (size, scale)
        w = self.windows.get(key)
        if w is None:
            for old in self.windows.values():
                old.close()
            self.windows = {key: SunsetWindow(self.pg, size, scale, threaded=self.threaded)}
            w = self.windows[key]
        return w

    def moon_line(self):
        """'MOON 81% LIT, WANING' from the sky window's phase (today's, worked out from the date)."""
        w = next(iter(self.windows.values()), None)
        if w is None or w.day is None:
            return ''
        lit = (1 - math.cos(2 * math.pi * w.phase)) / 2
        return 'MOON %d%% LIT, %s' % (round(lit * 100), 'WAXING' if w.phase < .5 else 'WANING')

    def sky_line(self):
        w = next(iter(self.windows.values()), None)
        if w is None:
            return ''
        rise, sset = w.times
        clock = lambda h: '%02d:%02d' % (int(round(h * 60)) // 60 % 24, int(round(h * 60)) % 60)
        return 'SUN %s › %s' % (clock(rise), clock(sset))

    def passing(self):
        """The town going by in the window now, with its note ('ALANDI · on the Indrayani · ...'), or the road
        to the next one. Empty before the window exists."""
        w = next(iter(self.windows.values()), None)
        if w is None:
            return ''
        kind, _, _, nxt = w.geo.land.place(w.clock() - w.t0)
        if kind == 'country':
            return 'on the road to ' + VILLAGE.TOWN_NOTES.get(nxt, ('the next town',))[0].title().replace('The ', 'the ')
        name, note = VILLAGE.TOWN_NOTES[kind]
        return 'passing %s · %s' % (name, note)

    def report(self):
        try:
            return self.weather() if self.weather is not None else None
        except Exception:
            return None

    # ---- drawing: `text(target, x, y, value, size, colour, width, role)` returns the drawn width
    @staticmethod
    def split(rect, big=True):
        """The area BUFFER is given, split into the picture (top) and the reading band under it, so nothing
        sits over the village: (picture rect, band rect)."""
        x, y, w, h = rect
        band = 112 if big else 76
        gap = 8 if big else 4
        return (x, y, w, h - band - gap), (x, y + h - band, w, band)

    def draw(self, target, rect, text, big=True):
        """The window (the village going by under the real sky) and, below it, the headline and the weather."""
        pg = self.pg
        if not self.news_started:
            self.news_started = True
            if self.threaded:
                self.news.start()
        pic, band = self.split(rect, big)
        x, y, w, h = pic
        scale = 4 if big else 2
        size = (w // scale, -(-h // scale))
        surf = self.window(size, scale).get()
        clip = target.get_clip()
        target.set_clip(clip.clip(pg.Rect(pic)) if clip else pg.Rect(pic))
        try:
            target.blit(surf, (x, y))
            self._title(target, pic, text, big)
        finally:
            target.set_clip(clip)
        self._band(target, band, text, big)

    def _plate(self, target, box, alpha=170):
        pg = self.pg
        s = pg.Surface((box[2], box[3]), pg.SRCALPHA)
        s.fill((8, 9, 14, alpha))
        target.blit(s, (box[0], box[1]))
        pg.draw.line(target, self.GOLD, (box[0], box[1]), (box[0] + box[2] - 1, box[1]), 1)

    def _title(self, target, rect, text, big):
        """Only the name and one line, top left, small: the sky and the village stay clear."""
        x, y, w, h = rect
        k = 1.0 if big else .56
        S = lambda n: max(7, int(round(n * k)))
        pad = int(26 * k) if big else 10
        text(target, x + pad, y + int(18 * k), 'BUFFER', S(36), self.AMBER, int(400 * k), 'display')
        text(target, x + pad, y + int(18 * k) + S(36) + int(6 * k), self.passing() or 'the road past the old villages, under the sky as it is now',
             S(14), self.SUB, int(w * .62), 'mono')

    def _band(self, target, rect, text, big):
        """Under the picture: the headline on the left, Pune's weather and air on the right."""
        pg = self.pg
        x, y, w, h = rect
        k = 1.0 if big else .56
        S = lambda n: max(7, int(round(n * k)))
        self._plate(target, rect, 235)
        pad = 18 if big else 8
        ww = int(w * (.28 if big else .30))                  # the weather column
        hx, hw = x + pad, w - ww - 3 * pad
        wx = x + w - ww - pad
        pg.draw.line(target, (60, 56, 50), (wx - pad, y + 8), (wx - pad, y + h - 8), 1)
        # the headline
        item, i, n, note = self.current()
        self.hits = []
        ty = y + (12 if big else 6)
        if item is None:
            text(target, hx, ty, 'HEADLINES', S(14), self.DIM, hw, 'label')
            text(target, hx, ty + S(22), note.capitalize() if note else 'Fetching the first headlines...', S(15), self.SUB, hw, 'mono')
        else:
            col = TOPIC_COLOURS.get(item['topic'], self.CYAN)
            tw = text(target, hx, ty, item['topic'], S(14), col, int(hw * .4), 'label')
            meta = '  ·  '.join(v for v in (item.get('source', ''), age_text(item.get('when', 0), self.clock())) if v)
            text(target, hx + tw + (14 if big else 8), ty + S(1), meta, S(12), self.DIM, int(hw * .5), 'mono')
            count = '%s  ·  %d / %d  ‹ ›' % ((note or '').upper(), i + 1, n) if note and big else '%d / %d  ‹ ›' % (i + 1, n)
            text(target, hx + hw, ty, count, S(12), self.DIM, int(hw * .45), 'micro-right')
            lines = wrap_words(item['title'], lambda v: text(None, 0, 0, v, S(24), None, None, 'measure'), hw)[:2]
            for j, ln in enumerate(lines):
                text(target, hx, ty + S(20) + j * (S(24) + (6 if big else 3)), ln, S(24), self.HEAD, hw, 'display')
        # the weather and the air
        rep = self.report()
        if rep is not None and getattr(rep, 'source', 'OFFLINE') != 'OFFLINE':
            text(target, wx, ty, 'PUNE', S(13), self.DIM, ww, 'label')
            tw = text(target, wx, ty + S(16), '%.1f°' % rep.temp, S(40), self.HEAD, int(ww * .45), 'display')
            cx = wx + max(tw, int(ww * .36)) + (12 if big else 6)
            text(target, cx, ty + S(18), str(rep.condition).upper(), S(14), self.CYAN, wx + ww - cx, 'label')
            text(target, cx, ty + S(18) + S(20), 'FEELS %d · HUM %d%%' % (round(rep.feels), round(rep.humidity)), S(12), self.SUB, wx + ww - cx, 'mono')
            name, colr = aqi_band(rep.aqi)
            ay = y + h - (S(16) + (12 if big else 6))
            aw = text(target, wx, ay, ('AQI %d' % rep.aqi) if rep.aqi is not None else 'AQI --', S(15), colr, int(ww * .3), 'label')
            pm = ('PM2.5 %d' % round(rep.pm25)) if getattr(rep, 'pm25', None) is not None else ''
            try:
                from vithoba_weather_v529 import compass
                wind = 'WIND %d %s' % (round(rep.wind), compass(rep.wind_dir))
            except Exception:
                wind = ''
            text(target, wx + aw + (10 if big else 5), ay + S(2), ' · '.join(v for v in (name, pm, wind) if v), S(12), self.SUB, ww - aw - 10, 'mono')
        else:
            text(target, wx, ty, 'PUNE · WEATHER OFFLINE', S(14), self.DIM, ww, 'label')
            text(target, wx, ty + S(22), 'readings come back when the internet does', S(12), self.SUB, ww, 'mono')

    def close(self):
        for w in self.windows.values():
            w.close()
        self.news.close()


def wrap_words(value, measure, width):
    words = str(value).split(); lines = []; line = ''
    for word in words:
        test = (line + ' ' + word).strip()
        if measure(test) <= width or not line:
            line = test
        else:
            lines.append(line); line = word
    if line:
        lines.append(line)
    if len(lines) > 2:
        last = lines[1]
        while last and measure(last + '...') > width:
            last = last[:-1]
        lines = [lines[0], last.rstrip() + '...']
    return lines


if __name__ == '__main__':
    import sys
    g = Geometry(441, 140)
    t0 = time.perf_counter(); n = 24
    for i in range(n):
        frame(g, i / FPS, 17.5)
    print('%.1f ms per 441 x 140 frame' % ((time.perf_counter() - t0) / n * 1000))
    if '--save' in sys.argv:
        from PIL import Image
        for hh in (7, 12, 17.5, 18.5, 22):
            Image.fromarray(frame(g, hh * 40, hh)).resize((1764, 560), Image.NEAREST).save('buffer_%04.1f.png' % hh)
