"""BUFFER on the Mac mini: the original river road (the G9's W3-27 build of the Pi's v5.38 engine), served to the deck.

The engine and the scenery in buffer/ are the original files, unchanged. This module only does what pygame did on the
G9 (vithoba_pan_w3.PanWindow): it asks the engine for
  the sky       the real sun and moon, the clouds, the plane, and the river's mirror of them (a picture a few times a second)
  the strips    each layer of the road (far hills, middle hills, the temples behind, the village, the roadside) and its
                reflection, lit and dithered along its whole length, rebuilt only when the light changes
and hands them to the page as small indexed PNGs (BUFFER's own 228-colour palette). The page places each strip at
its exact position every frame and draws the living details (flags, banners, lamps, dust, turbines, fireflies),
exactly as PanWindow did on the G9. It needs numpy; without it BUFFER says so and everything else works.
"""
from __future__ import annotations

import datetime as dt
import math
import struct
import sys
import threading
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'buffer'))
try:
    import numpy as np
    import vithoba_village_w3 as _TOWNS          # the twelve-stop road (adds its towns on import)
    import vithoba_buffer_v538 as BUF
    import vithoba_village_v538 as VILLAGE
    import vithoba_pan_w3 as PAN
    PROBLEM = None
except Exception as e:                            # numpy missing, most likely
    np = None
    PROBLEM = '%s: %s' % (type(e).__name__, e)

HOME = (18.56, 73.79)                             # Baner, Pune
EPOCH = 1_700_000_000.0                           # the shared clock: every deck shows the same place at the same time
REBUILD_EVERY = 120.0
KEY_INDEX = 228                                   # the see-through colour of the strips, after BUFFER's 228


# ---------------------------------------------------------------- the sun and the moon, for the engine's arguments
def sun_times(day, lat=HOME[0], lon=HOME[1], tz=None):
    """Sunrise and sunset on `day`, in local clock hours (NOAA's formulas; to a minute or so)."""
    if tz is None:
        tz = -time.altzone / 3600 if time.daylight and time.localtime().tm_isdst else -time.timezone / 3600
    n = day.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g) \
        - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g)
    la = math.radians(lat)
    cos_ha = math.cos(math.radians(90.833)) / (math.cos(la) * math.cos(decl)) - math.tan(la) * math.tan(decl)
    ha = math.degrees(math.acos(max(-1.0, min(1.0, cos_ha))))
    noon = 720 - 4 * lon - eqt                      # minutes after midnight UTC
    return ((noon - 4 * ha) / 60 + tz) % 24, ((noon + 4 * ha) / 60 + tz) % 24


def moon_phase(when=None):
    """0 new, .5 full (the engine's convention), from the mean synodic month."""
    when = time.time() if when is None else when
    known_new = 947182440.0                         # 6 Jan 2000 18:14 UTC
    return ((when - known_new) / 86400.0 / 29.530588853) % 1.0


# ---------------------------------------------------------------- small indexed PNGs, with no imaging library
def png_indexed(idx, palette, key=None):
    """idx: H x W uint8 indices into palette (N x 3 uint8). key: an index drawn see-through."""
    h, w = idx.shape
    raw = np.zeros((h, w + 1), np.uint8)
    raw[:, 1:] = idx
    pal = bytes(np.asarray(palette, np.uint8).reshape(-1))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    out = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 3, 0, 0, 0)) + chunk(b'PLTE', pal)
    if key is not None:
        out += chunk(b'tRNS', b'\xff' * key + b'\x00')
    return out + chunk(b'IDAT', zlib.compress(raw.tobytes(), 6)) + chunk(b'IEND', b'')


_PAL = None
def _palette():
    """BUFFER's palette plus the strips' see-through colour, and a lookup from colour to index."""
    global _PAL
    if _PAL is None:
        pal = np.vstack([BUF.PALETTE_U8, np.array([PAN.KEY], np.uint8)])
        codes = (pal[:, 0].astype(np.int64) << 16) | (pal[:, 1].astype(np.int64) << 8) | pal[:, 2]
        order = np.argsort(codes, kind='stable')
        _PAL = (pal, codes[order], order)
    return _PAL


def to_index(rgb):
    pal, sorted_codes, order = _palette()
    c = (rgb[..., 0].astype(np.int64) << 16) | (rgb[..., 1].astype(np.int64) << 8) | rgb[..., 2]
    pos = np.clip(np.searchsorted(sorted_codes, c), 0, len(sorted_codes) - 1)
    return order[pos].astype(np.uint8)


def _hex(c):
    return '#%02x%02x%02x' % tuple(int(max(0, min(255, v))) for v in c)


# ---------------------------------------------------------------- one size of the picture
class Picture:
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.g = BUF.Geometry(W, H)
        self.lock = threading.Lock()
        self.version = 0
        self.built = (None, 0.0)                    # (altitude, when)
        self.strips = {}                            # (layer, kind) -> png bytes
        self.meta = None
        self.day = None
        self.times = (6.4, 18.4)
        self.used = time.time()

    def light(self, now):
        local = dt.datetime.fromtimestamp(now)
        if self.day != local.date():
            self.day = local.date()
            self.times = sun_times(self.day)
        hours = local.hour + local.minute / 60 + local.second / 3600
        return hours, self.times[0], self.times[1], moon_phase(now)

    def sky(self, now=None):
        now = time.time() if now is None else now
        with self.lock:
            self.used = now
            hours, rise, sset, phase = self.light(now)
            rgb, alt, top, hor, haze = PAN.sky_frame(self.g, now - EPOCH, hours, rise, sset, phase)
            self._refresh(now, hours, rise, sset, alt, top, hor, haze)
            pal = _palette()[0]
            return png_indexed(to_index(rgb), pal)

    def _refresh(self, now, hours, rise, sset, alt, top, hor, haze):
        last_alt, when = self.built
        if self.meta is not None and last_alt is not None and abs(alt - last_alt) <= .004 and now - when <= REBUILD_EVERY:
            return
        t = now - EPOCH
        body, bx, by = BUF.lights(self.g, hours, rise, sset)
        strips, refl, lut, glow = PAN.build(self.g.land, self.g.style, alt, top, hor, t, bx / self.g.W, haze)
        pal = _palette()[0]
        out = {}
        for kind, group in (('land', strips), ('river', refl)):
            for name, (y0, rgb) in group.items():
                out[(name, kind)] = (y0, png_indexed(to_index(rgb), pal, KEY_INDEX))
        self.version += 1
        self.strips = out
        self.built = (alt, now)
        self.meta = self._meta(lut, glow, alt, haze, rise, sset)

    def _meta(self, lut, glow, alt, haze, rise, sset):
        land = self.g.land
        haze = np.asarray(haze, np.float32)
        h = VILLAGE.HAZE['mid'] * (.8 + .2 * (1 - glow))
        mid = land.layers['mid']
        layers = {}
        for name in VILLAGE.ORDER:
            st = land.layers[name]
            d = {'L': int(st.L if hasattr(st, 'L') else land.L), 'speed': float(land.speeds[name]), 'shift': float(land.shift.get(name, 0))}
            if name in ('back', 'village'):
                d['banners'] = [[int(x), int(y), int(n), _hex(lut[VILLAGE.FLAT, m]), _hex(lut[VILLAGE.FACE_R, m])] for (x, y, n, m) in st.banners]
                d['flags'] = [[int(x), int(y)] for (x, y) in st.flags]
                d['dust'] = [[int(x), int(y)] for (x, y) in st.dust]
                d['lamps'] = [[int(x), int(y)] for (x, y) in st.lamps]
            layers[name] = d
        towns = [{'kind': k, 'name': VILLAGE.TOWN_NOTES.get(k, (k.upper(), ''))[0], 'note': VILLAGE.TOWN_NOTES.get(k, ('', ''))[1],
                  'centre': ((x0 + x1) / 2 - land.W / 2) / land.speeds['village'],
                  'x0': x0, 'x1': x1} for k, x0, x1, _ in land.plan if k != 'country']
        return {
            'version': self.version, 'W': self.W, 'H': self.H, 'epoch': EPOCH, 'roadL': int(land.L),
            'loop': land.L / land.speeds['village'], 'Wl': land.W,
            'layers': layers,
            'strips': {'%s.%s' % k: v[0] for k, v in self.strips.items()},
            'turbines': [[float(x), float(y), int(r)] for (x, y, r) in getattr(mid, 'turbines', [])],
            'turbine': _hex(lut[VILLAGE.FLAT, VILLAGE.TURB] * (1 - h) + haze * h),
            'flag': [_hex(lut[VILLAGE.FLAT, VILLAGE.FLAG]), _hex(lut[VILLAGE.FACE_R, VILLAGE.FLAG])],
            'flies': [[float(x), float(y), float(p)] for (x, y, p) in land.flies],
            'glow': float(glow), 'alt': float(alt), 'towns': towns,
            'sun': [round(rise, 4), round(sset, 4)], 'moon': round(moon_phase(), 4),
        }


class River:
    """The pictures the deck has asked for (at most two sizes kept)."""
    def __init__(self):
        self.lock = threading.Lock()
        self.pictures = {}

    @staticmethod
    def ok():
        return PROBLEM is None

    def picture(self, w, h):
        w, h = int(w), int(h)
        if not (160 <= w <= 1600 and 80 <= h <= 700):
            raise ValueError('that size is out of range')
        with self.lock:
            p = self.pictures.get((w, h))
            if p is None:
                if len(self.pictures) >= 2:
                    del self.pictures[min(self.pictures, key=lambda k: self.pictures[k].used)]
                p = self.pictures[(w, h)] = Picture(w, h)
            return p

    def meta(self, w, h):
        p = self.picture(w, h)
        p.sky()                                     # lights the strips for now, if the light has moved since
        with p.lock:
            m = dict(p.meta)
        m['now'] = time.time()
        return m

    def strip(self, w, h, name, kind):
        p = self.picture(w, h)
        if p.meta is None:
            p.sky()
        with p.lock:
            hit = p.strips.get((name, kind))
        return hit[1] if hit else None
