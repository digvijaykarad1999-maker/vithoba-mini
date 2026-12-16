#!/usr/bin/env python3
"""VITHOBA v5.38 BUFFER scenery: the view from a car window along a river, past small old Maharashtrian towns.

What goes by, right to left, each layer at its own speed as from a moving car:
  far      the Sahyadris and a flat-topped fort, deep in the haze (slowest)
  mid      the near hills: tree clumps, a field patch, a far farmhouse, a turbine, a distant spire
  back     the town behind the river front: a crowd of small tiled roofs, trees, a second spire
  village  the river front (Alandi or Pandharpur in spirit): black-stone ghats stepping down to the water,
           chhatris, a Hemadpanti temple with its stepped shikhara, kalash and flag, a deepmala, small wadas in
           lime, indigo and ochre washes with teak balconies and tiled roofs, warkaris, women with brass pots,
           boats tied at the steps; between towns, fields with bunds, haystacks, a banyan on its ota, palms,
           a roadside shrine, a bullock cart; the river runs along most of the way and mirrors all of it
  fore     the low stone parapet of the road with its milestones and grass (fastest)

The sky does not move with them: the sun and the moon stay where they really are for the time of day.
Everything is lit by that sky: one light colour and strength for the moment (warm and low at dusk, blue and
faint at night), walls facing the sun brighter than walls facing away (so the shading turns over between
morning and evening), the far layers dissolving into the colour of the sky at the horizon behind them, and
the river reflecting the whole picture with a slow ripple. After dusk the lamps, windows and deepmalas burn
and their light streaks across the water.

Everything is drawn once as layers of material numbers and shade codes; each frame looks up colours for the
light of the moment, slides each layer along and composites; the caller dithers into Vithoba's palette.
"""
from __future__ import annotations
import math

import numpy as np

# ---------------------------------------------------------------- materials: id -> (base colour, colour when lit at night)
M = {}


def _m(i, base, glow=None):
    M[i] = (base, glow)
    return i


FAR, FAR2, FORT, MID, MIDTREE, MIDFIELD, MIDROOF, MIDWALL, TURB, SHIKH_FAR = (
    _m(1, (110, 126, 160)), _m(2, (128, 142, 172)), _m(3, (92, 104, 140)), _m(4, (84, 116, 96)), _m(5, (60, 96, 74)),
    _m(6, (150, 150, 92)), _m(7, (170, 100, 72)), _m(8, (214, 206, 188)), _m(9, (210, 214, 218)), _m(10, (92, 96, 110)))
BASALT, BASALT_HI, BASALT_DK = _m(11, (66, 66, 74)), _m(12, (104, 104, 112)), _m(13, (42, 42, 50))
TEAK, TEAK_DK, TILE, TILE_DK = _m(14, (128, 84, 50)), _m(15, (84, 54, 34)), _m(16, (178, 92, 60)), _m(17, (136, 66, 46))
LIME, LIME_SH, INDIGO, OCHRE, PINK = _m(18, (230, 220, 198)), _m(19, (192, 180, 158)), _m(20, (128, 150, 186)), _m(21, (212, 164, 98)), _m(22, (218, 176, 164))
WINDOW, LAMP, NIRANJAN = _m(23, (40, 36, 40), (250, 188, 96)), _m(24, (210, 160, 80), (255, 212, 124)), _m(25, (196, 150, 72), (255, 196, 100))
FLAG, KALASH, SAFFRON, WHITE, BRASS = _m(26, (234, 122, 34)), _m(27, (226, 176, 60)), _m(28, (230, 128, 44)), _m(29, (236, 232, 222)), _m(30, (222, 172, 72))
LEAF, LEAF_DK, TRUNK, TULSI, PALM = _m(31, (76, 116, 62)), _m(32, (50, 86, 52)), _m(33, (92, 66, 46)), _m(34, (100, 146, 72)), _m(35, (78, 110, 58))
EARTH, EARTH_DK, FIELD, FIELD_DK, GRASS = _m(36, (152, 108, 72)), _m(37, (120, 82, 58)), _m(38, (134, 152, 74)), _m(39, (108, 128, 62)), _m(40, (112, 142, 66))
WATER, STEP, STONE, THATCH, COW = _m(41, (64, 104, 128)), _m(42, (104, 102, 104)), _m(43, (156, 148, 132)), _m(44, (172, 144, 96)), _m(45, (230, 224, 210))
SKIN, SARI, SARI2, CART, POLE = _m(46, (150, 98, 68)), _m(47, (46, 126, 96)), _m(48, (176, 46, 76)), _m(49, (122, 82, 48)), _m(50, (76, 62, 52))
ROAD, PARAPET, PARAPET_HI, MILE, MILE_TOP = _m(51, (70, 66, 66)), _m(52, (78, 76, 80)), _m(53, (116, 114, 116)), _m(54, (226, 222, 210)), _m(55, (224, 132, 52))
SOLAR = _m(56, (40, 56, 96))
KUMKUM, AJAN_GOLD, BHAGWA = _m(57, (178, 40, 44)), _m(58, (208, 176, 64)), _m(59, (240, 110, 24))
IDS = 64

# each town's name on the screen, and the one thing that is its own
TOWN_NOTES = {
    'alandi': ('ALANDI', 'on the Indrayani · the golden ajan tree by the samadhi'),
    'gadhi': ('THE WALLED VILLAGE', 'the spiked gate · the bhagwa over the fort'),
    'pandharpur': ('PANDHARPUR', 'the Chandrabhaga · Pundalik in the river · the palkhi'),
    'koli': ('THE FISHING HAMLET', 'lantern boats on the water'),
    'menavali': ('MENAVALI', 'the great bell · the temple at the water'),
    'jejuri': ('JEJURI', 'the golden hill · bhandara in the air'),
    'tuljapur': ('TULJAPUR', 'Bhavani in the valley · kumkum on the gate'),
}

# shade codes: how a pixel's surface faces the light
FLAT, FACE_L, FACE_R, RECESS, RIM = 0, 1, 2, 3, 4

# scroll speeds (pixels per second at the picture's own size); the river mirrors whatever is above it
SPEEDS = {'far': 1.0, 'mid': 3.0, 'back': 7.5, 'village': 11.0, 'fore': 24.0}
ORDER = ('far', 'mid', 'back', 'village', 'fore')
HAZE = {'far': .50, 'mid': .26, 'back': .16, 'village': .05, 'fore': 0.0}   # how far each sinks into the sky's colour


class Strip:
    """One layer: a long loop of material numbers (a) and shade codes (sh), H rows by L columns."""
    def __init__(self, H, L):
        self.H, self.L = H, L
        self.a = np.zeros((H, L), np.uint8)
        self.sh = np.zeros((H, L), np.uint8)
        self.flags, self.lamps = [], []
        self.banners, self.dust = [], []          # big swallow-tailed flags (x, y, length, colour id); bhandara clouds (x, y)

    def top(self):
        """The first row anything is drawn in (worked out once the layer is finished)."""
        if getattr(self, '_top', None) is None:
            rows = np.nonzero(self.a.any(1))[0]
            self._top = int(rows[0]) if len(rows) else self.H
        return self._top

    def px(self, x, y, m, sh=FLAT):
        y = int(round(y))
        if 0 <= y < self.H:
            x = int(round(x)) % self.L
            self.a[y, x] = m; self.sh[y, x] = sh

    def rect(self, x0, y0, x1, y1, m, sh=FLAT, tex=None):
        """Filled, x0/y0 inclusive, x1/y1 exclusive, wrapping round the loop. tex=(rng, other id, share) sprinkles
        a second material through it (weathered stone, damp lime)."""
        y0, y1 = max(0, int(round(y0))), min(self.H, int(round(y1)))
        x0, x1 = int(round(x0)), int(round(x1))
        if y1 <= y0 or x1 <= x0:
            return
        xs = np.arange(x0, x1) % self.L
        self.a[y0:y1, xs] = m; self.sh[y0:y1, xs] = sh
        if tex is not None:
            rng, other, share = tex
            hit = rng.random((y1 - y0, len(xs))) < share
            blk = self.a[y0:y1, xs]; blk[hit] = other; self.a[y0:y1, xs] = blk

    def faced(self, x0, y0, x1, y1, m, tex=None, edge=None):
        """A wall or block: its left quarter faces left, its right quarter faces right (the light picks which
        is brighter), and its top row is a rim that catches a low sun (edge=False for none)."""
        x0, x1 = int(round(x0)), int(round(x1))
        y0i, y1i = max(0, int(round(y0))), min(self.H, int(round(y1)))
        self.rect(x0, y0, x1, y1, m, FLAT, tex)
        if y1i <= y0i or x1 <= x0:
            return
        q = max(1, (x1 - x0) // 4)
        self.sh[y0i:y1i, np.arange(x0, x0 + q) % self.L] = FACE_L
        self.sh[y0i:y1i, np.arange(x1 - q, x1) % self.L] = FACE_R
        if edge is not False:
            self.rect(x0, y0, x1, y0 + 1, edge or m, RIM)

    def roof(self, xl, xr, ybase, h, m=TILE, dark=TILE_DK, overhang=2):
        """A hipped tiled roof: the left slope faces left, the right slope right, courses of tiles,
        a shadow under the eaves."""
        xl -= overhang; xr += overhang
        for k in range(int(h)):
            a = xl + k * 1.6; b = xr - k * 1.6
            if b - a < 1:
                break
            mid = (a + b) / 2.0
            row = dark if k % 2 == 1 else m
            self.rect(a, ybase - k, mid, ybase - k + 1, row, FACE_L)
            self.rect(mid, ybase - k, b, ybase - k + 1, row, FACE_R)
        self.rect(xl + 1, ybase + 1, xr - 1, ybase + 2, BASALT_DK, RECESS)          # the shadow under the eaves

    def tri(self, xl, xr, ybase, apex_x, apex_y, m):
        for y in range(int(apex_y), int(ybase) + 1):
            f = (y - apex_y) / max(1, ybase - apex_y)
            a = apex_x + (xl - apex_x) * f; b = apex_x + (xr - apex_x) * f
            self.rect(a, y, apex_x, y + 1, m, FACE_L); self.rect(apex_x, y, b + 1, y + 1, m, FACE_R)


def _periodic(L, x, terms, seed):
    """A smooth line that loops seamlessly over L: sines with whole numbers of periods."""
    y = np.zeros_like(x, dtype=np.float32)
    for k, (cycles, amp) in enumerate(terms):
        y += amp * np.sin(2 * math.pi * cycles * x / L + seed * (k + 1) * 1.7)
    return y


class Landscape:
    """The five layers for one picture size, drawn once."""
    def __init__(self, W, H, seed=7, ghat='small', far_bank=True):
        """ghat: 'small' (one main flight and little ones), 'grand' (steps the whole length of the front) or
        'bank' (no steps, a quiet bank with reeds). far_bank: the town is across a wide river, smaller and
        further off, with more sky over it."""
        self.W, self.H = W, H
        self.ghat_style, self.far_bank = ghat, far_bank
        s = max(H / 140.0, .34)                       # tiny pictures (tests) still get whole pixels
        self.s = s
        if far_bank:
            self.yg, self.yw = int(round(H * .655)), int(round(H * .70))
        else:
            self.yg, self.yw = int(round(H * .70)), int(round(H * .775))
        self.yf = int(round(H * .92))                  # the road's parapet
        self.horizon = int(round(H * .55))
        self.layers = {}
        self.layers['far'] = self._far(W * 4, seed)
        self.layers['mid'] = self._mid(W * 5, seed)
        if far_bank:
            self.s = s * .62
        self.plan, self.L = self._plan(seed)
        v = SPEEDS['village'] * (.65 if far_bank else 1)
        ratio = SPEEDS['back'] * (.6 if far_bank else 1) / v
        self.Lb = int(self.L * ratio)                  # the back layer comes round in the same time as the front
        self.layers['back'] = self._back(self.plan, seed)
        self.layers['village'] = self._village(self.plan, seed)
        self.s = s
        self.layers['fore'] = self._fore(W * 3, seed)
        self.speeds = dict(SPEEDS, village=v, back=v * self.Lb / self.L)
        self.shift = {'back': W / 2 * (1 - self.Lb / self.L)}   # so each back town sits behind its own front at mid-screen
        rng = np.random.default_rng(seed + 3)
        self.flies = [(float(rng.uniform(0, W)), float(rng.uniform(self.yg - 8 * s, self.yg + 2 * s)), float(rng.uniform(0, 6.3))) for _ in range(16)]

    def place(self, t):
        """What is passing the middle of the window at animation time t: (kind, x0, x1) of the town there, or
        ('country', ...) with the next town's kind as the fourth item."""
        x = (t * self.speeds['village'] + self.W / 2) % self.L
        for i, (kind, x0, x1, _) in enumerate(self.plan):
            if x0 <= x < x1:
                nxt = next((p[0] for p in self.plan[i + 1:] + self.plan if p[0] != 'country'), None)
                return kind, x0, x1, nxt
        return 'country', 0, 0, self.plan[0][0]

    def P(self, v):
        return max(1, int(round(v * self.s)))

    # ---- the route: six towns on the river, open country between each
    TOWNS = (('alandi', 470), ('gadhi', 430), ('pandharpur', 560), ('koli', 360), ('menavali', 440), ('jejuri', 460), ('tuljapur', 480))

    def _plan(self, seed):
        rng = np.random.default_rng(seed + 5)
        P = self.P
        plan = []; x = P(30)
        for kind, width in self.TOWNS:
            plan.append((kind, x, x + P(width), True)); x += P(width)
            w = int(P(220) + rng.random() * P(160))
            plan.append(('country', x, x + w, self.far_bank or rng.random() < .65)); x += w
        return plan, x + P(10)

    # ---- the far Sahyadris and the fort
    def _far(self, L, seed):
        st = Strip(self.H, L); P = self.P; H = self.H
        x = np.arange(L, dtype=np.float32)
        top = H * .47 + _periodic(L, x, ((3, H * .04), (7, H * .022), (17, H * .01)), seed)
        for fx in (L * .22, L * .71):                  # a flat-topped plateau with a rampart
            fw = P(14); d = np.abs(x - fx)
            plateau = np.where(d < fw, H * .405, np.where(d < fw * 2.4, H * .405 + (d - fw) / (fw * 1.4) * H * .09, H))
            top = np.minimum(top, plateau)
        for i in range(L):
            t = int(top[i]); st.a[t:, i] = FAR; st.a[t:t + P(2), i] = FAR2
        for fx in (L * .22, L * .71):
            for dx in range(-12, 13, 4):
                st.rect(fx + dx * self.s, H * .405 - P(2), fx + dx * self.s + P(2), H * .405, FORT)
        return st

    # ---- the near hills
    def _mid(self, L, seed):
        st = Strip(self.H, L); P = self.P; H = self.H
        rng = np.random.default_rng(seed + 11)
        x = np.arange(L, dtype=np.float32)
        top = H * .60 + _periodic(L, x, ((4, H * .03), (9, H * .016), (23, H * .006)), seed + 1)
        for i in range(L):
            st.a[int(top[i]):, i] = MID
        for k in range(int(L / P(55))):                # field patches on the slope
            fx = int(rng.integers(0, L)); fw = int(P(14) + rng.random() * P(26))
            fy = int(top[fx % L] + P(3) + rng.random() * P(5))
            st.rect(fx, fy, fx + fw, fy + P(2), MIDFIELD)
        for xx in range(0, L, P(7)):                    # tree clumps along the crest
            if rng.random() < .5:
                y = int(top[xx]); r = int(P(2) + rng.random() * P(2))
                for dy in range(-r, 1):
                    half = int(math.sqrt(max(0, r * r - dy * dy)) * 1.4)
                    st.rect(xx - half, y + dy, xx + half + 1, y + dy + 1, MIDTREE)
        for k in range(int(L / P(110))):               # a far farmhouse
            hx = int(rng.integers(0, L)); y = int(top[hx % L] + P(5) + rng.random() * P(5)); hw = P(5)
            st.rect(hx, y - P(2), hx + hw, y, MIDWALL); st.rect(hx - 1, y - P(3), hx + hw + 1, y - P(2), MIDROOF)
        st.turbines = []
        for k in range(3):
            tx = int(L * (k + .4) / 3); y = int(top[tx]); h = P(14)
            st.rect(tx, y - h, tx + 1, y, TURB); st.turbines.append((tx, y - h, P(6)))
        for k in range(2):                              # a distant temple spire
            sx = int(L * (k + .75) / 2); y = int(top[sx])
            st.tri(sx - P(3), sx + P(3), y, sx, y - P(10), SHIKH_FAR); st.px(sx + 1, y - P(10), FLAG)
        return st

    # ---- the town behind each river front (the back layer moves slower, so its x is scaled to stay behind)
    def _back(self, plan, seed):
        st = Strip(self.H, self.Lb); P = self.P
        rng = np.random.default_rng(seed + 17)
        g = self.yg - P(4)
        bx = lambda x: int(x * self.Lb / self.L)
        for kind, x0, x1, river in plan:
            a, b = bx(x0), bx(x1)
            if kind == 'country':
                x = a + P(10)
                while x < b - P(20):                   # trees and the odd farmhouse far across the fields
                    r = rng.random()
                    if r < .55:
                        self._tree(st, x, g + P(2), rng, small=True)
                    elif r < .7:
                        self._house(st, x, g + P(2), rng)
                    x += int(P(14) + rng.random() * P(30))
                continue
            getattr(self, '_back_' + kind)(st, a, b, g, rng)
        return st

    def _roofs(self, st, a, b, g, rng, climb=7, trees=.14, thatch=False):
        """A crowd of small houses, climbing a little towards the middle."""
        P = self.P; x = a
        while x < b - P(12):
            mid = 1 - abs((x - a) / max(1, b - a) - .5) * 2
            if rng.random() < trees:
                self._tree(st, x, g, rng, small=True); x += P(9); continue
            lift = int(mid * P(climb) + rng.random() * P(3))
            w = self._hut(st, x, g - lift, rng) if thatch else self._house(st, x, g - lift, rng)
            x += w - int(rng.random() * P(3))

    def _back_alandi(self, st, a, b, g, rng):
        self._roofs(st, a, b, g, rng)
        self._spire(st, (a + b) // 2 + self.P(50), g - self.P(8), self.P(5), self.P(22))

    def _back_pandharpur(self, st, a, b, g, rng):
        self._roofs(st, a, b, g, rng, climb=12, trees=.08)
        for f in (.38, .66):
            self._spire(st, int(a + (b - a) * f), g - self.P(10), self.P(5), self.P(20 if f < .5 else 26))

    def _back_gadhi(self, st, a, b, g, rng):
        """A hill behind the village with a small fort on top: walls, round bastions, a flag."""
        P = self.P; c = (a + b) // 2 + P(30); hw = P(110); top = g - P(34)
        for x in range(c - hw, c + hw):
            f = abs(x - c) / hw
            y = top + int((f ** 1.6) * (g - top))
            st.rect(x, y, x + 1, g + P(2), MID if x < c else MIDTREE, FACE_L if x < c else FACE_R)
        st.faced(c - P(26), top - P(9), c + P(26), top + P(1), BASALT, (rng, BASALT_DK, .2), BASALT_HI)
        for k in range(-26, 27, 4):
            st.rect(c + P(k), top - P(11), c + P(k) + P(2), top - P(9), BASALT)
        for bxx in (c - P(28), c + P(22)):
            st.faced(bxx, top - P(13), bxx + P(7), top + P(1), BASALT_DK, edge=BASALT_HI)
        st.rect(c, top - P(30), c + 1, top - P(11), POLE); st.banners.append((c + 1, top - P(30), P(14), BHAGWA))
        self._roofs(st, a, c - P(60), g, rng, climb=3)

    def _back_koli(self, st, a, b, g, rng):
        P = self.P; x = a
        while x < b - P(10):
            if rng.random() < .5:
                self._c_palm(st, x, g + P(2), rng)
            else:
                self._tree(st, x, g + P(2), rng, small=True)
            x += int(P(12) + rng.random() * P(20))

    def _back_menavali(self, st, a, b, g, rng):
        P = self.P
        self._roofs(st, a, a + (b - a) // 2, g, rng, climb=4, trees=.35)
        x = a + (b - a) // 2
        while x < b - P(10):
            self._tree(st, x, g + P(1), rng, small=False); x += int(P(16) + rng.random() * P(16))

    def _back_jejuri(self, st, a, b, g, rng):
        """The hill temple: a hill rising behind the village, a stair of turmeric-yellow steps lined with lamp
        pillars climbing it, the temple and its walls on top."""
        P = self.P; c = (a + b) // 2; hw = P(150); top = g - P(46)
        for x in range(c - hw, c + hw):
            f = abs(x - c) / hw
            y = top + int((f ** 1.3) * (g - top))
            st.rect(x, y, x + 1, g + P(2), MID if x < c else MIDTREE, FACE_L if x < c else FACE_R)
        # the stair: zigzag up the left face
        x, y = c - hw + P(30), g
        k = 0
        while y > top + P(4):
            nx = x + P(10); ny = y - P(5)
            for i in range(nx - x):
                yy = y - int(i * (y - ny) / max(1, nx - x))
                st.rect(x + i, yy, x + i + 1, yy + P(1.5), OCHRE, RIM)
            if k % 2 == 0:
                st.rect(nx, ny - P(5), nx + P(1.5), ny, BASALT, FACE_L); st.lamps.append((nx, ny - P(5) - 1))
            x, y = nx, ny; k += 1
        st.faced(c - P(22), top - P(8), c + P(22), top + P(1), BASALT, (rng, BASALT_DK, .2), BASALT_HI)  # the walls
        for k2 in range(-22, 23, 4):
            st.rect(c + P(k2), top - P(10), c + P(k2) + P(2), top - P(8), BASALT)
        self._spire(st, c + P(4), top - P(8), P(7), P(20))
        st.dust += [(c - P(8), top - P(12)), (c + P(14), top - P(10)), (c + P(2), top - P(26))]
        self._deepmala(st, c - P(14), top - P(8), rng)
        self._roofs(st, a, c - hw + P(10), g, rng, climb=2)
        self._roofs(st, c + hw - P(30), b, g, rng, climb=2)

    # ---- the river front and the country
    def _village(self, plan, seed):
        L = self.L; st = Strip(self.H, L); P = self.P
        rng = np.random.default_rng(seed + 21)
        g, yw, yf = self.yg, self.yw, self.yf
        st.water = np.zeros(L, bool)
        st.rect(0, g, L, yw, GRASS, FLAT, (rng, EARTH, .25)); st.rect(0, yw, L, yf, WATER); st.water[:] = True
        for kind, x0, x1, river in plan:
            if river:
                st.rect(x0, g, x1, yw, GRASS, FLAT, (rng, EARTH, .25)); st.rect(x0, yw, x1, yf, WATER); st.water[x0:x1] = True
                st.rect(x0, yw - 1, x1, yw, EARTH_DK, RECESS)
            else:
                mid = (g + yf) // 2
                bx = x0
                while bx < x1:                          # plots: jowar, young shoots, ploughed earth; bunds between
                    bw = min(x1 - bx, int(P(50) + rng.random() * P(60)))
                    for (ya, yb) in ((g, mid), (mid + 1, yf)):
                        crop = [(FIELD, FIELD_DK), (GRASS, FIELD), (EARTH, EARTH_DK), (FIELD_DK, LEAF_DK)][int(rng.integers(0, 4))]
                        st.rect(bx, ya, bx + bw, yb, crop[0])
                        for y in range(ya + 1, yb, 2 if ya == g else 3):
                            st.rect(bx, y, bx + bw, y + 1, crop[1], RECESS if crop[0] == EARTH else FLAT)
                    st.rect(bx, g, bx + 1, yf, EARTH_DK); st.rect(bx, mid, bx + bw, mid + 1, EARTH_DK, RIM)
                    bx += bw
                st.rect(x0, yf - P(4), x1, yf - P(2), EARTH, FLAT, (rng, EARTH_DK, .2))
            if kind == 'country':
                self._country(st, x0, x1, river, rng)
            else:
                getattr(self, '_town_' + kind)(st, x0, x1, rng)
        return st

    def _embankment(self, st, a, b, rng):
        P = self.P; yw = self.yw
        st.rect(a, yw - P(3), b, yw, BASALT, FLAT, (rng, BASALT_DK, .25))
        st.rect(a, yw - P(3), b, yw - P(3) + 1, BASALT_HI, RIM)

    def _people(self, st, a, b, rng, every=24):
        P = self.P; g, yw = self.yg, self.yw
        for k in range(int((b - a) / P(every))):
            px_ = int(rng.integers(a + P(6), max(a + P(7), b - P(6)))); py = g + int(rng.integers(P(3), max(P(3) + 1, yw - g)))
            r = rng.random()
            col = WHITE if r < .55 else (SAFFRON if r < .75 else SARI2)
            st.rect(px_, py - P(3), px_ + P(1.5), py, col, FACE_L); st.px(px_, py - P(3) - 1, SKIN)

    def _row(self, st, x, x1, g, items, rng):
        P = self.P
        for item in items:
            if x > x1 - P(30):
                break
            w = getattr(self, '_' + item)(st, x, g, rng)
            x += w + int(P(2) + rng.random() * P(4))
        return x

    def _town_alandi(self, st, x0, x1, rng):
        """Alandi on the Indrayani: one broad ghat before the temple, chhatris at its ends, the temple with its
        deepmala and the old peepal beside it, wadas either side."""
        P = self.P; g, yw = self.yg, self.yw
        gx0, gx1 = x0 + P(24), x1 - P(24)
        self._embankment(st, gx0 - P(10), gx1 + P(10), rng)
        a = gx0 + int((gx1 - gx0) * .30); b = gx0 + int((gx1 - gx0) * .72)
        self._steps(st, a, b, rng)
        for cx in (a - P(12), b + P(2)):
            self._chhatri(st, cx, g, rng)
        for f in (.08, .86):
            c = int(gx0 + (gx1 - gx0) * f); self._steps(st, c, c + P(18), rng)
        self._people(st, a, b, rng)
        x = self._row(st, gx0 + P(20), gx1, g, ['wada', 'wada', 'women'], rng)
        x = self._row(st, max(x, a + P(6)), gx1, g, ['temple', 'deepmala'], rng)
        self._ajan(st, x + P(4), g, rng); x += P(30)
        self._row(st, x, gx1, g, ['wada', 'warkari', 'tulsi', 'wada'], rng)
        for k in range(2):
            self._boat(st, int(gx0 + (k + .3) * (gx1 - gx0) / 2 + rng.random() * P(30)), yw + P(7), rng)

    def _town_pandharpur(self, st, x0, x1, rng):
        """Pandharpur on the Chandrabhaga: steps the whole length of the front, chhatris all along, the great
        gate tower before the temple, deepmalas, crowds of warkaris with their flags."""
        P = self.P; g, yw = self.yg, self.yw
        gx0, gx1 = x0 + P(20), x1 - P(20)
        self._embankment(st, gx0 - P(6), gx1 + P(6), rng)
        self._steps(st, gx0, gx1, rng)
        for cx in range(gx0 + P(4), gx1 - P(12), P(80)):
            self._chhatri(st, cx, g, rng)
        self._people(st, gx0, gx1, rng, every=12)
        x = self._row(st, gx0 + P(16), gx1, g, ['wada', 'warkari', 'wada', 'mahadwar', 'temple', 'deepmala', 'deepmala', 'warkari', 'warkari', 'wada', 'women', 'wada'], rng)
        for k in range(2):
            self._boat(st, int(gx0 + (k + .15) * (gx1 - gx0) / 3 + rng.random() * P(20)), yw + P(7), rng)
        self._pundalik(st, gx0 + int((gx1 - gx0) * .74), yw + P(9), rng)
        self._palkhi(st, gx0 + int((gx1 - gx0) * .52), g + P(4), rng)

    def _town_gadhi(self, st, x0, x1, rng):
        """A walled village: roofs peeping over a black-stone kot with round bastions, an arched gate with
        teak doors, a Maruti beside it in orange, washing steps down from the gate."""
        P = self.P; g, yw = self.yg, self.yw
        a, b = x0 + P(30), x1 - P(30)
        x = a + P(4)
        while x < b - P(16):                           # the houses behind the wall
            w = self._house(st, x, g - P(7), rng) if rng.random() < .8 else self._tree(st, x, g - P(6), rng, small=True)
            x += w + int(rng.random() * P(3))
        wh = P(12)
        st.faced(a, g - wh, b, g, BASALT, (rng, BASALT_DK, .22), BASALT_HI)            # the kot
        for k in range(a, b, P(4)):
            st.rect(k, g - wh - P(2), k + P(2), g - wh, BASALT, RIM)
        for c in range(a, b, P(70)):                   # round bastions
            for dy in range(P(18)):
                half = P(7) - (P(2) if dy > P(15) else 0)
                st.rect(c - half, g - dy - 1, c, g - dy, BASALT_DK, FACE_L); st.rect(c, g - dy - 1, c + half, g - dy, BASALT_DK, FACE_R)
            st.rect(c - P(7), g - P(18), c + P(7), g - P(17), BASALT_HI, RIM)
            st.lamps.append((c, g - P(19)))
        mx = (a + b) // 2                              # the gate
        st.faced(mx - P(9), g - P(20), mx + P(9), g, BASALT, (rng, BASALT_DK, .2), BASALT_HI)
        for dy in range(P(12)):
            half = int(P(5) * math.sqrt(max(0, 1 - max(0, dy - P(7)) ** 2 / max(1, P(5)) ** 2)))
            st.rect(mx - half, g - dy - 1, mx + half, g - dy, TEAK_DK, RECESS)
        st.rect(mx, g - P(10), mx + 1, g, TEAK)
        for sy in range(g - P(10), g - P(1), max(2, P(3))):           # the iron spikes against elephants
            for sxx in (mx - P(3), mx - P(1), mx + P(2), mx + P(4)):
                st.px(sxx, sy, BRASS, RIM)
        st.lamps.append((mx, g - P(14)))
        sx = mx + P(12)                                # the Maruti by the gate
        st.faced(sx, g - P(7), sx + P(7), g, LIME, edge=False)
        st.rect(sx + P(2), g - P(5), sx + P(5), g - P(1), SAFFRON, RECESS)
        st.rect(sx + P(3), g - P(16), sx + P(3) + 1, g - P(7), POLE); st.flags.append((sx + P(3) + 1, g - P(16)))
        self._embankment(st, a - P(10), b + P(10), rng)
        self._steps(st, mx - P(12), mx + P(12), rng)
        self._people(st, mx - P(12), mx + P(12), rng, every=8)
        self._boat(st, b - P(40), yw + P(7), rng)

    def _town_koli(self, st, x0, x1, rng):
        """A fishing hamlet: low thatched huts on an earthen bank, boats pulled up, nets drying on poles, palms,
        a little shrine; no ghat."""
        P = self.P; g, yw = self.yg, self.yw
        st.rect(x0 + P(10), g, x1 - P(10), yw, EARTH, FLAT, (rng, GRASS, .25))
        x = x0 + P(20)
        items = ['hut', 'hut', 'nets', 'hut', 'c_palm_', 'hut', 'nets', 'hut', 'c_shrine_', 'hut', 'hut', 'nets', 'hut']
        for k in range(3):                             # more lantern boats out on the river
            bx_ = int(x0 + (k + .3) * (x1 - x0) / 3 + rng.random() * P(20))
            self._boat(st, bx_, self.yf - P(5), rng); st.lamps.append((bx_ + P(14), self.yf - P(14)))
        for it in items:
            if x > x1 - P(30):
                break
            if it == 'c_palm_':
                w = self._c_palm(st, x, g, rng)
            elif it == 'c_shrine_':
                w = self._c_shrine(st, x, g, rng)
            else:
                w = getattr(self, '_' + it)(st, x, g, rng)
            x += w + int(P(4) + rng.random() * P(8))
        for k in range(4):                             # boats: two pulled up, two on the water
            bx_ = int(x0 + (k + .5) * (x1 - x0) / 4)
            by = yw - P(1) if k % 2 == 0 else yw + P(8)
            self._boat(st, bx_, by, rng)
            st.lamps.append((bx_ + P(14), by - P(10)))                 # a lantern on the mast
        for k in range(int((x1 - x0) / P(5))):         # reeds at the water's edge
            rx = int(rng.integers(x0 + P(10), x1 - P(10))); rh = int(P(2) + rng.random() * P(4))
            st.rect(rx, yw - rh, rx + 1, yw + P(1), GRASS, FACE_L)

    def _town_menavali(self, st, x0, x1, rng):
        """Menavali near Wai: a long ghat with a small temple standing at the water's edge, a great bell in its
        frame, the tall wada of the old minister behind, a banyan."""
        P = self.P; g, yw = self.yg, self.yw
        gx0, gx1 = x0 + P(24), x1 - P(24)
        self._embankment(st, gx0 - P(10), gx1 + P(10), rng)
        a = gx0 + int((gx1 - gx0) * .18); b = gx0 + int((gx1 - gx0) * .82)
        self._steps(st, a, b, rng)
        self._people(st, a, b, rng, every=30)
        x = self._row(st, gx0 + P(10), gx1, g, ['big_wada'], rng)
        x = self._row(st, x + P(4), gx1, g, ['bell', 'wada'], rng)
        self._c_banyan(st, x + P(6), g, rng); x += P(44)
        self._row(st, x, gx1, g, ['wada', 'tulsi'], rng)
        self._temple(st, (a + b) // 2 - P(10), yw - P(1), rng, small=True)          # the temple on the water
        self._boat(st, b - P(20), yw + P(8), rng)

    def _town_jejuri(self, st, x0, x1, rng):
        """The village at the foot of the hill temple: small houses, a gateway to the stair, turmeric-yellow
        ground before it, a plain bank with a few steps."""
        P = self.P; g, yw = self.yg, self.yw
        gx0, gx1 = x0 + P(24), x1 - P(24)
        self._embankment(st, gx0 - P(10), gx1 + P(10), rng)
        x = self._row(st, gx0 + P(10), gx1, g, ['wada', 'wada', 'women', 'wada'], rng)
        mx = x + P(10)                                 # the gateway to the hill
        st.rect(mx - P(14), g - P(1), mx + P(22), g, OCHRE, RIM)
        st.faced(mx, g - P(16), mx + P(4), g, BASALT, edge=BASALT_HI); st.faced(mx + P(12), g - P(16), mx + P(16), g, BASALT, edge=BASALT_HI)
        st.faced(mx - P(1), g - P(19), mx + P(17), g - P(15), BASALT_DK, edge=BASALT_HI)
        st.rect(mx + P(7), g - P(24), mx + P(9), g - P(19), KALASH, RIM)
        st.lamps += [(mx + P(2), g - P(17)), (mx + P(14), g - P(17))]
        self._row(st, mx + P(24), gx1, g, ['warkari', 'wada', 'deepmala', 'wada', 'tulsi'], rng)
        c = (gx0 + gx1) // 2
        self._steps(st, c - P(20), c + P(20), rng)
        self._people(st, c - P(20), c + P(20), rng, every=12)
        self._boat(st, gx0 + P(30), yw + P(7), rng)

    def _town_tuljapur(self, st, x0, x1, rng):
        """Tuljapur: the steps go DOWN from the town to Bhavani's temple in the hollow between the hills; the front
        has the kumkum-red great gate, twin deepmalas, red flags, devotees in red, a few houses."""
        P = self.P; g, yw = self.yg, self.yw
        gx0, gx1 = x0 + P(24), x1 - P(24)
        self._embankment(st, gx0 - P(10), gx1 + P(10), rng)
        x = self._row(st, gx0 + P(10), gx1, g, ['wada', 'women', 'wada'], rng)
        gx = x + P(8)                                  # the red gate, a deepmala on each side
        self._deepmala(st, gx, g, rng)
        w = P(30); gx += P(10)
        st.faced(gx, g - P(22), gx + w, g, KUMKUM, (rng, TILE_DK, .12), BHAGWA)
        for dy in range(P(14)):
            half = int(P(6) * math.sqrt(max(0, 1 - max(0, dy - P(8)) ** 2 / max(1, P(6)) ** 2)))
            st.rect(gx + w // 2 - half, g - dy - 1, gx + w // 2 + half, g - dy, TEAK_DK, RECESS)
        st.faced(gx + P(4), g - P(28), gx + w - P(4), g - P(22), KUMKUM, edge=BHAGWA)
        for kx in range(gx + P(6), gx + w - P(5), P(4)):
            st.px(kx, g - P(29), KALASH, RIM)
        st.rect(gx + w // 2, g - P(42), gx + w // 2 + 1, g - P(28), POLE); st.banners.append((gx + w // 2 + 1, g - P(42), P(12), KUMKUM))
        st.lamps += [(gx + P(4), g - P(18)), (gx + w - P(4), g - P(18))]
        self._deepmala(st, gx + w + P(4), g, rng)
        x = self._row(st, gx + w + P(14), gx1, g, ['women', 'wada', 'warkari', 'wada'], rng)
        c = (gx0 + gx1) // 2
        self._steps(st, c - P(18), c + P(18), rng)
        self._people(st, c - P(18), c + P(18), rng, every=10)
        for k in range(int((gx1 - gx0) / P(40))):      # women in red at the water
            px_ = int(rng.integers(gx0, gx1)); st.rect(px_, g + P(3), px_ + P(1.5), g + P(6), SARI2, FACE_L)

    def _back_tuljapur(self, st, a, b, g, rng):
        """Two hills of the Balaghat with the town on them and Bhavani's temple down in the saddle between,
        its spire just showing, lamp towers either side, the long stair down to it lit at night."""
        P = self.P; c = (a + b) // 2; hw = P(80); top = g - P(30)
        for hc in (c - P(70), c + P(70)):
            for x in range(hc - hw, hc + hw):
                f = abs(x - hc) / hw
                y = top + int((f ** 1.5) * (g - top))
                st.rect(x, y, x + 1, g + P(2), MID if x < hc else MIDTREE, FACE_L if x < hc else FACE_R)
            self._roofs(st, hc - P(40), hc + P(40), top + P(14), rng, climb=10, trees=.2)
        sad = g - P(10)
        st.faced(c - P(16), sad - P(6), c + P(16), sad + P(2), BASALT, (rng, BASALT_DK, .2), BASALT_HI)
        self._spire(st, c, sad - P(6), P(6), P(18))
        for dx in (-P(20), P(18)):
            st.rect(c + dx, sad - P(16), c + dx + P(2), sad, BASALT, FACE_L)
            for yy in range(sad - P(15), sad - P(2), max(3, P(4))):
                st.lamps.append((c + dx + (0 if (yy // 3) % 2 else P(2)), yy))
        for k in range(8):                             # the stair down from the town, lamps along it
            st.lamps.append((c - P(60) + k * P(6), top + P(14) + k * P(2)))
        st.banners.append((c + 1, sad - P(30), P(10), KUMKUM))
        st.rect(c, sad - P(30), c + 1, sad - P(24), POLE)

    # ---- the signature pieces
    def _ajan(self, st, x, g, rng):
        """Alandi's ajan tree by Dnyaneshwar's samadhi: a broad old tree, its leaves flecked with gold, a stone
        platform and a lamp at its foot."""
        P = self.P; cx = x + P(12)
        st.faced(cx - P(9), g - P(3), cx + P(9), g, BASALT, (rng, BASALT_DK, .15), BASALT_HI)
        st.rect(cx - P(1.5), g - P(18), cx + P(1.5), g - P(3), TRUNK, FACE_L)
        for k in range(9):
            r = int(P(5) + rng.random() * P(4)); ox = int((rng.random() - .5) * P(22)); yy = g - P(24) + int(rng.random() * P(6))
            for dy in range(-r, r):
                half = int(math.sqrt(max(0, r * r - dy * dy)) * 1.3)
                st.rect(cx + ox - half, yy + dy, cx + ox + half, yy + dy + 1, LEAF if dy < r // 3 else LEAF_DK, FACE_L if ox < 0 else FACE_R,
                        (rng, AJAN_GOLD, .22 if dy < 0 else .08))
        st.rect(cx - 1, g - P(6), cx + 1, g - P(3), NIRANJAN); st.lamps.append((cx, g - P(7)))
        return P(26)

    def _pundalik(self, st, x, y, rng):
        """Pundalik's little temple on its rock in the middle of the Chandrabhaga."""
        P = self.P; w = P(20)
        for dy in range(P(4)):
            st.rect(x - dy, y - dy, x + w + dy, y - dy + 1, BASALT_DK if dy < P(2) else BASALT, FLAT, (rng, BASALT_HI, .1))
        st.faced(x + P(5), y - P(11), x + w - P(5), y - P(3), LIME, edge=False)
        st.rect(x + w // 2 - P(1), y - P(8), x + w // 2 + P(1), y - P(3), TEAK_DK, RECESS)
        st.tri(x + P(4), x + w - P(4), y - P(11), x + w // 2, y - P(19), LIME_SH)
        st.px(x + w // 2, y - P(20), KALASH, RIM)
        st.rect(x + w // 2 + P(3), y - P(26), x + w // 2 + P(3) + 1, y - P(16), POLE); st.flags.append((x + w // 2 + P(3) + 1, y - P(26)))
        st.lamps.append((x + w // 2, y - P(5)))

    def _palkhi(self, st, x, y, rng):
        """The palkhi carried down the ghat: bearers in white under the saffron canopy, a flag ahead of it."""
        P = self.P; w = P(22)
        for k in range(4):
            px_ = x + P(2) + k * P(5)
            st.rect(px_, y - P(5), px_ + P(1.5), y, WHITE, FACE_L); st.px(px_, y - P(6), SKIN)
        st.rect(x, y - P(7), x + w, y - P(6), TEAK, RIM)                    # the poles
        st.faced(x + P(6), y - P(12), x + w - P(6), y - P(7), BRASS, edge=False)
        st.rect(x + P(4), y - P(14), x + w - P(4), y - P(12), BHAGWA, RIM)  # the canopy
        st.px(x + w // 2, y - P(15), KALASH, RIM)
        st.rect(x - P(3), y - P(18), x - P(3) + 1, y, POLE); st.banners.append((x - P(3) + 1, y - P(18), P(7), BHAGWA))

    # ---- town pieces
    def _hut(self, st, x, g, rng):
        P = self.P; w = int(P(11) + rng.random() * P(5))
        st.faced(x, g - P(5), x + w, g, OCHRE if rng.random() < .6 else LIME_SH, edge=False)
        st.rect(x + w // 2 - P(1), g - P(4), x + w // 2 + P(1), g, TEAK_DK, RECESS)
        if rng.random() < .55:
            st.lamps.append((x + w // 2, g - P(2)))
        st.tri(x - P(2), x + w + P(2), g - P(5), x + w // 2, g - P(11), THATCH)
        return w

    def _nets(self, st, x, g, rng):
        P = self.P; w = P(26)
        for px_ in (x, x + w // 2, x + w):
            st.rect(px_, g - P(12), px_ + 1, g, POLE)
        for k in range(w):
            sag = 4 * (k / w) * (1 - k / w) * P(3)
            for d in range(0, P(6), 2):
                if (k + d) % 2 == 0:
                    st.px(x + k, g - P(11) + sag + d, TEAK_DK)
        return w

    def _mahadwar(self, st, x, g, rng):
        """The great gate: a stone base with an arched way through, tiers of plaster above, a row of kalash."""
        P = self.P; w = P(26)
        st.faced(x, g - P(18), x + w, g, BASALT, (rng, BASALT_DK, .2), BASALT_HI)
        for dy in range(P(13)):
            half = int(P(5) * math.sqrt(max(0, 1 - max(0, dy - P(8)) ** 2 / max(1, P(5)) ** 2)))
            st.rect(x + w // 2 - half, g - dy - 1, x + w // 2 + half, g - dy, TEAK_DK, RECESS)
        y = g - P(18)
        for k in range(3):
            inset = P(3) * (k + 1); h = P(6) - k
            st.faced(x + inset, y - h, x + w - inset, y, LIME_SH, edge=LIME)
            for wx in range(x + inset + P(2), x + w - inset - P(2), P(4)):
                st.rect(wx, y - h + P(2), wx + P(1.5), y - P(1), BASALT_DK, RECESS)
            y -= h
        for kx in range(x + P(9), x + w - P(8), P(3)):
            st.px(kx, y - 1, KALASH, RIM)
        st.rect(x + w // 2, y - P(12), x + w // 2 + 1, y, POLE); st.flags.append((x + w // 2 + 1, y - P(12)))
        st.lamps.append((x + w // 2, g - P(15)))
        return w

    def _big_wada(self, st, x, g, rng):
        """A tall three-storey wada: a stone base, a lime ground floor with an arched door, two teak storeys of
        windows, a long tiled roof."""
        P = self.P; w = P(66)
        st.faced(x, g - P(4), x + w, g, BASALT, (rng, BASALT_DK, .2), BASALT_HI)
        st.faced(x + P(1), g - P(13), x + w - P(1), g - P(4), LIME, (rng, LIME_SH, .05), False)
        dx = x + w // 2 - P(4)
        st.rect(dx, g - P(12), dx + P(8), g - P(4), TEAK_DK, RECESS)
        for wx in range(x + P(4), x + w - P(4), P(9)):
            if abs(wx - dx) > P(9):
                st.rect(wx, g - P(11), wx + P(4), g - P(7), WINDOW, RECESS)
        y = g - P(13)
        for k in range(2):
            st.rect(x, y - 1, x + w, y + 1, TEAK, RIM)
            st.faced(x + P(1), y - P(8), x + w - P(1), y - 1, TEAK, edge=False)
            for wx in range(x + P(3), x + w - P(4), P(5)):
                st.rect(wx, y - P(6), wx + P(3), y - P(2), WINDOW, RECESS)
            y -= P(8)
        st.roof(x + P(1), x + w - P(1), y - 1, P(8), TILE, TILE_DK, overhang=P(3))
        return w

    def _bell(self, st, x, g, rng):
        """The great bell of Menavali in its stone frame."""
        P = self.P; w = P(18)
        st.faced(x, g - P(18), x + P(3), g, BASALT, edge=BASALT_HI); st.faced(x + w - P(3), g - P(18), x + w, g, BASALT, edge=BASALT_HI)
        st.rect(x - P(1), g - P(20), x + w + P(1), g - P(18), BASALT, RIM)
        st.rect(x + w // 2, g - P(18), x + w // 2 + 1, g - P(16), TEAK_DK)
        for dy in range(P(10)):
            half = int(P(1.5) + dy * .6)
            st.rect(x + w // 2 - half, g - P(16) + dy, x + w // 2, g - P(15) + dy, BRASS, FACE_L)
            st.rect(x + w // 2, g - P(16) + dy, x + w // 2 + half, g - P(15) + dy, BRASS, RIM if dy == P(10) - 1 else FACE_R)
        return w

    def _steps(self, st, a, b, rng):
        """A flight of black-stone steps from the bank down into the water, narrowing as it goes."""
        P = self.P; y = self.yg; k = 0
        while y < self.yw + P(3):
            inset = k * P(2)
            st.rect(a + inset, y, b - inset, y + P(2), BASALT, FLAT, (rng, BASALT_DK, .12))
            st.rect(a + inset, y, b - inset, y + 1, STEP, RIM if k == 0 else FLAT)
            y += P(2); k += 1

    def _country(self, st, x0, x1, river, rng):
        P = self.P; g = self.yg
        stuff = ['banyan', 'haystack', 'palm', 'farm', 'shrine', 'cart', 'palm', 'haystack', 'well', 'cane']
        rng.shuffle(stuff)
        x = x0 + P(20); i = 0
        while x < x1 - P(50):
            item = stuff[i % len(stuff)]; i += 1
            w = getattr(self, '_c_' + item)(st, x, g, rng)
            x += w + int(P(14) + rng.random() * P(30))

    # ---- pieces
    def _house(self, st, x, g, rng):
        P = self.P
        w = int(P(9) + rng.random() * P(7)); h = int(P(5) + rng.random() * P(4))
        wall = [LIME, LIME, INDIGO, OCHRE, PINK, LIME_SH][int(rng.integers(0, 6))]
        st.faced(x, g - h, x + w, g, wall, edge=False)
        if rng.random() < .6:
            st.rect(x + w // 2, g - P(3), x + w // 2 + P(1.5), g, TEAK_DK, RECESS)
        st.roof(x, x + w, g - h - 1, int(P(3) + rng.random() * P(2)), TILE if rng.random() < .75 else TILE_DK, TILE_DK, overhang=P(1))
        return w

    def _tree(self, st, x, g, rng, small=False):
        P = self.P
        h = int((P(12) if small else P(24)) + rng.random() * (P(5) if small else P(10)))
        st.rect(x, g - h // 2, x + P(1.5), g, TRUNK)
        for k in range(4 if small else 7):
            r = int((P(3) if small else P(5)) + rng.random() * (P(2) if small else P(4)))
            ox = int((rng.random() - .5) * (P(8) if small else P(16))); yy = g - h + int(rng.random() * P(5))
            for dy in range(-r, r):
                half = int(math.sqrt(max(0, r * r - dy * dy)) * 1.25)
                st.rect(x + ox - half, yy + dy, x + ox + half, yy + dy + 1, LEAF if dy < r // 3 else LEAF_DK, FACE_L)
                st.rect(x + ox, yy + dy, x + ox + half, yy + dy + 1, LEAF if dy < r // 3 else LEAF_DK, FACE_R)
        return P(10)

    def _spire(self, st, sx, base, bw, h):
        """A stepped Hemadpanti shikhara: tiers narrowing in a curve, the amalaka, the gold kalash, the flag."""
        P = self.P
        tiers = max(4, h // max(1, P(3)))
        for j in range(tiers):
            f = j / tiers
            half = bw * (1 - f ** 1.4) + 1
            y1 = base - j * (h / tiers); y0 = y1 - h / tiers
            m = BASALT if j % 2 == 0 else BASALT_DK
            st.rect(sx - half, y0, sx, y1, m, FACE_L); st.rect(sx, y0, sx + half, y1, m, FACE_R)
            st.rect(sx - half, y0, sx + half, y0 + 1, BASALT_HI, RIM)
        top = base - h
        st.rect(sx - P(2), top - P(2), sx + P(2), top, BASALT_HI, RIM)
        st.rect(sx - P(.8), top - P(5), sx + P(.8) + 1, top - P(2), KALASH, RIM)
        st.rect(sx + P(2), top - P(11), sx + P(2) + 1, top, POLE)
        st.flags.append((sx + P(2) + 1, top - P(11)))
        return top

    def _temple(self, st, x, g, rng, small=False):
        P = self.P; k = .7 if small else 1.0
        w = int(P(58) * k)
        st.faced(x, g - P(3), x + w, g, BASALT, (rng, BASALT_DK, .15), BASALT_HI)                     # the plinth
        st.faced(x + P(2), g - P(9) * k, x + w - P(2), g - P(3), BASALT_DK, (rng, BASALT, .2), BASALT_HI)  # the prakar wall
        my = g - P(3); mw = int(w * .42); mx = x + P(4); mh = int(P(13) * k)
        st.faced(mx, my - mh, mx + mw, my, BASALT_DK, edge=False)                                     # the mandapa
        for px_ in range(mx + P(1), mx + mw, max(2, P(4))):
            st.rect(px_, my - mh, px_ + P(1.5), my, BASALT_HI, FACE_L)
        st.rect(mx - P(1), my - mh - P(2), mx + mw + P(1), my - mh, BASALT)
        st.rect(mx - P(1), my - mh - P(2), mx + mw + P(1), my - mh - P(2) + 1, BASALT_HI, RIM)
        for px_ in range(mx, mx + mw, max(2, P(3))):
            st.px(px_, my - mh - P(2) - 1, BASALT_HI, RIM)
        st.rect(mx + mw // 2 - 1, my - P(5), mx + mw // 2 + 1, my - P(3), NIRANJAN); st.lamps.append((mx + mw // 2, my - P(4)))
        sx = mx + mw + int(P(12) * k); bw = int(P(11) * k)
        st.faced(sx - bw, my - mh - P(3), sx + bw, my, BASALT, (rng, BASALT_DK, .12), BASALT_HI)       # the sanctum
        st.rect(sx - P(2), my - P(7), sx + P(2), my, TEAK_DK, RECESS)
        self._spire(st, sx, my - mh - P(3), bw, int(P(30) * k))
        return w

    def _temple_small(self, st, x, g, rng):
        return self._temple(st, x, g, rng, small=True)

    def _deepmala(self, st, x, g, rng):
        P = self.P; dh = P(32); w = P(4)
        st.faced(x - P(1), g - P(3), x + w + P(1), g, BASALT_DK, edge=BASALT_HI)
        for yy in range(g - dh, g - P(3)):
            taper = int((yy - (g - dh)) / dh * P(1.5))
            st.rect(x - taper // 2, yy, x + w // 2, yy + 1, BASALT, FACE_L)
            st.rect(x + w // 2, yy, x + w + taper // 2, yy + 1, BASALT, FACE_R)
        for i, yy in enumerate(range(g - dh + P(3), g - P(4), max(3, P(4)))):
            side = x - P(1) if i % 2 == 0 else x + w
            st.px(side, yy, BASALT_HI, RIM); st.lamps.append((side, yy - 1))
        st.rect(x + P(1), g - dh - P(3), x + w - P(1), g - dh, BASALT_HI, RIM)
        return w + P(4)

    def _chhatri(self, st, x, g, rng):
        P = self.P; w = P(10)
        st.faced(x, g - P(2), x + w, g, BASALT, edge=BASALT_HI)
        for px_ in (x + P(1), x + w - P(2)):
            st.rect(px_, g - P(9), px_ + P(1.2), g - P(2), BASALT_HI, FACE_L)
        st.rect(x - P(1), g - P(10), x + w + P(1), g - P(9), BASALT, RIM)
        n = P(4)
        for k in range(n):                                                                           # the little dome
            half = int((w / 2 + P(1)) * math.sqrt(max(0, 1 - (k / n) ** 2)))
            st.rect(x + w // 2 - half, g - P(10) - k - 1, x + w // 2, g - P(10) - k, BASALT, FACE_L)
            st.rect(x + w // 2, g - P(10) - k - 1, x + w // 2 + half, g - P(10) - k, BASALT, FACE_R)
        st.px(x + w // 2, g - P(10) - n - 1, KALASH, RIM)
        return w

    def _wada(self, st, x, g, rng):
        """A small house: a black-stone plinth, a washed lime ground floor with a teak door, a toran and a barred
        window, mostly a teak upper floor with a balcony, a tiled roof; now and then a solar panel."""
        P = self.P
        w = int(P(24) + rng.random() * P(12)); two = rng.random() < .7
        wall = [LIME, LIME, INDIGO, OCHRE, PINK][int(rng.integers(0, 5))]
        st.faced(x, g - P(2), x + w, g, BASALT, (rng, BASALT_DK, .2), BASALT_HI)
        h1 = P(9)
        st.faced(x + P(1), g - P(2) - h1, x + w - P(1), g - P(2), wall, (rng, LIME_SH, .05), False)
        st.rect(x + P(1), g - P(4), x + w - P(1), g - P(2), LIME_SH if wall == LIME else wall, RECESS)   # the damp line
        dx = x + w // 2 - P(2.5)
        st.rect(dx, g - P(9), dx + P(5), g - P(2), TEAK_DK, RECESS)
        st.rect(dx + P(2.5), g - P(9), dx + P(2.5) + 1, g - P(2), TEAK)
        st.rect(dx - P(1), g - P(10), dx + P(6), g - P(9), TEAK, RIM)
        for tx in range(dx, dx + P(5), 2):                                                           # the toran
            st.px(tx, g - P(9), SAFFRON if (tx // 2) % 2 else LEAF)
        wx = x + P(3) if dx - x > P(9) else x + w - P(7)
        st.rect(wx, g - P(9), wx + P(4), g - P(5), WINDOW, RECESS)
        for b in range(1, P(4), 2):
            st.rect(wx + b, g - P(9), wx + b + 1, g - P(5), TEAK_DK)
        top = g - P(2) - h1
        if two:
            h2 = P(7)
            st.rect(x, top - 1, x + w, top + 1, TEAK, RIM)                                            # the beam
            st.faced(x + P(2), top - h2, x + w - P(2), top - 1, TEAK, edge=False)
            for px_ in range(x + P(4), x + w - P(4), P(6)):
                st.rect(px_, top - h2 + P(2), px_ + P(3), top - P(2), WINDOW, RECESS)
                st.rect(px_ - P(1), top - h2, px_ - P(1) + 1, top - 1, TEAK_DK)
            st.rect(x - P(1), top - P(2), x + w + P(1), top - P(2) + 1, TEAK_DK)                      # the balcony rail
            for bx in range(x, x + w, 2):
                st.px(bx, top - P(1), TEAK_DK)
            top -= h2
        st.roof(x + P(1), x + w - P(1), top - 1, P(6) if two else P(5), TILE if rng.random() < .8 else TILE_DK, TILE_DK, overhang=P(2))
        if rng.random() < .25:
            st.rect(x + w // 2 + P(2), top - P(5), x + w - P(2), top - P(2), SOLAR, FACE_R)
        else:
            st.px(x + w // 2, top - P(6), KALASH, RIM)
        return w

    def _tulsi(self, st, x, g, rng):
        P = self.P; w = P(6)
        st.faced(x, g - P(6), x + w, g, LIME, edge=OCHRE)
        st.rect(x + P(1), g - P(4), x + w - P(1), g - P(3), OCHRE)
        for k in range(w - 1):
            st.rect(x + k + 1, g - P(6) - P(2 + (k % 2) * 2), x + k + 2, g - P(6), TULSI)
        return w

    def _women(self, st, x, g, rng):
        P = self.P; n = int(rng.integers(2, 4))
        for k in range(n):
            px_ = x + k * P(5)
            st.tri(px_ - P(1), px_ + P(3), g, px_ + P(1), g - P(7), SARI if k % 2 == 0 else SARI2)
            st.rect(px_, g - P(9), px_ + P(2), g - P(7), SKIN)
            st.rect(px_ - P(.5), g - P(12), px_ + P(2.5), g - P(9), BRASS, RIM)
        return n * P(5)

    def _warkari(self, st, x, g, rng):
        P = self.P; n = int(rng.integers(3, 6))
        for k in range(n):
            px_ = x + k * P(4)
            st.rect(px_, g - P(7), px_ + P(2), g, WHITE, FACE_L)
            st.rect(px_, g - P(9), px_ + P(2), g - P(7), SAFFRON if k % 2 else WHITE, RIM)
            if k % 2 == 0:
                st.rect(px_ + P(2), g - P(16), px_ + P(2) + 1, g - P(5), POLE)
                st.flags.append((px_ + P(2) + 1, g - P(16)))
        return n * P(4)

    def _boat(self, st, x, y, rng):
        P = self.P; w = P(16)
        for k in range(w):
            lift = 1 if k < P(2) or k > w - P(3) else 0
            st.rect(x + k, y - P(2) - lift, x + k + 1, y, TEAK_DK if k % 5 else TEAK, FACE_L)
        st.rect(x + P(5), y - P(6), x + P(7), y - P(2), WHITE)
        st.px(x + P(5), y - P(7), SKIN)
        st.rect(x + w - P(2), y - P(9), x + w - P(2) + 1, y - P(2), POLE)

    # country pieces: (st, x, g, rng) -> width
    def _c_banyan(self, st, x, g, rng):
        P = self.P; cx = x + P(18)
        st.faced(cx - P(12), g - P(3), cx + P(12), g, BASALT, (rng, BASALT_DK, .15), BASALT_HI)   # the ota
        st.rect(cx - P(2), g - P(20), cx + P(2), g - P(3), TRUNK, FACE_L)
        for k in (-3, -2, 2, 3):
            st.rect(cx + k * P(4), g - P(17), cx + k * P(4) + 1, g - P(3), TRUNK)                   # aerial roots
        for k in range(10):
            r = int(P(5) + rng.random() * P(5)); ox = int((rng.random() - .5) * P(30)); yy = g - P(25) + int(rng.random() * P(7))
            for dy in range(-r, r):
                half = int(math.sqrt(max(0, r * r - dy * dy)) * 1.35)
                st.rect(cx + ox - half, yy + dy, cx + ox + half, yy + dy + 1, LEAF if dy < r // 3 else LEAF_DK, FACE_L if ox < 0 else FACE_R)
        st.rect(cx - 1, g - P(6), cx + 1, g - P(3), NIRANJAN); st.lamps.append((cx, g - P(7)))
        return P(36)

    def _c_palm(self, st, x, g, rng):
        P = self.P
        for n in range(int(rng.integers(1, 3))):
            px_ = x + n * P(9); h = int(P(30) + rng.random() * P(10)); lean = rng.random() * .14 - .07
            for k in range(h):
                st.px(px_ + int(k * lean), g - k, TRUNK, FACE_L)
            tx, ty = px_ + int(h * lean), g - h
            for a in range(0, 360, 30):
                for r in range(1, P(7)):
                    droop = (r / P(7)) ** 2 * P(4)
                    st.px(tx + round(math.cos(math.radians(a)) * r), ty + math.sin(math.radians(a)) * r * .45 + droop, PALM, FACE_L if 90 < a < 270 else FACE_R)
        return P(18)

    def _c_haystack(self, st, x, g, rng):
        P = self.P
        for n in range(int(rng.integers(1, 4))):
            hx = x + n * P(10); hh = int(P(8) + rng.random() * P(3))
            st.tri(hx, hx + P(8), g, hx + P(4), g - hh, THATCH)
            st.rect(hx + P(4), g - hh - P(3), hx + P(4) + 1, g - hh, POLE)
        return P(30)

    def _c_farm(self, st, x, g, rng):
        P = self.P; w = P(20)
        st.faced(x, g - P(8), x + w, g, OCHRE, edge=False)
        st.rect(x + P(8), g - P(5), x + P(11), g, TEAK_DK, RECESS)
        st.tri(x - P(2), x + w + P(2), g - P(8), x + w // 2, g - P(15), THATCH)
        st.rect(x + w + P(3), g - P(4), x + w + P(4), g, POLE)
        self._cow(st, x + w + P(6), g, rng)
        return w + P(20)

    def _cow(self, st, x, g, rng):
        P = self.P; w = P(9)
        st.faced(x + P(1), g - P(5), x + w, g - P(2), COW, edge=False)
        st.rect(x + P(1), g - P(6), x + P(4), g - P(5), COW, RIM)
        st.rect(x + P(2), g - P(2), x + P(2) + 1, g, COW); st.rect(x + w - P(1), g - P(2), x + w - P(1) + 1, g, COW)
        st.rect(x - P(1), g - P(6), x + P(1), g - P(3), COW)
        st.px(x - P(1), g - P(7), SAFFRON); st.px(x + P(1), g - P(7), SAFFRON)

    def _c_shrine(self, st, x, g, rng):
        P = self.P                                       # a roadside Maruti: a small lime shrine, the deity in orange
        st.faced(x, g - P(8), x + P(9), g, LIME, edge=False)
        st.rect(x + P(3), g - P(5), x + P(6), g - P(1), SAFFRON, RECESS)
        st.tri(x - P(1), x + P(10), g - P(8), x + P(4.5), g - P(13), LIME)
        st.rect(x + P(4.5), g - P(20), x + P(4.5) + 1, g - P(13), POLE); st.flags.append((x + P(4.5) + 1, g - P(20)))
        st.rect(x + P(10), g - P(3), x + P(12), g - P(1), NIRANJAN); st.lamps.append((x + P(11), g - P(3)))
        return P(14)

    def _c_cart(self, st, x, g, rng):
        P = self.P; y = g if self.far_bank else self.yf - P(2)
        for bx in (x, x + P(7)):
            st.faced(bx, y - P(6), bx + P(6), y - P(3), COW, edge=False)
            st.rect(bx, y - P(3), bx + 1, y, COW); st.rect(bx + P(5), y - P(3), bx + P(5) + 1, y, COW)
            st.rect(bx - P(2), y - P(8), bx + 1, y - P(5), COW); st.px(bx - P(2), y - P(9), SAFFRON)
        cx = x + P(15)
        st.rect(cx, y - P(9), cx + P(13), y - P(6), CART, FACE_L); st.rect(cx - P(3), y - P(7), cx, y - P(6), CART)
        st.rect(cx + P(2), y - P(13), cx + P(11), y - P(9), THATCH, RIM)                            # the hood
        r = P(3.5); wx = cx + P(6)
        for a in range(0, 360, 24):
            st.px(wx + round(math.cos(math.radians(a)) * r), y - r + round(math.sin(math.radians(a)) * r), TEAK_DK)
        return P(30)

    def _c_well(self, st, x, g, rng):
        P = self.P; w = P(13)
        st.faced(x, g - P(5), x + w, g, BASALT, (rng, BASALT_DK, .2), BASALT_HI)
        st.rect(x + 1, g - P(13), x + 2, g - P(5), TEAK_DK); st.rect(x + w - 2, g - P(13), x + w - 1, g - P(5), TEAK_DK)
        st.rect(x + 1, g - P(13), x + w - 1, g - P(12), TEAK, RIM)
        st.rect(x + w // 2 - 1, g - P(9), x + w // 2 + 1, g - P(7), BRASS, RIM)
        return w

    def _c_cane(self, st, x, g, rng):
        P = self.P; w = P(40)
        for k in range(0, w, max(1, P(2))):
            h = P(9) + (k * 7) % P(4)
            st.rect(x + k, g - h, x + k + 1, g + P(2), FIELD if (k // 2) % 2 else FIELD_DK, FACE_L if k < w // 2 else FACE_R)
            st.px(x + k + 1, g - h + 1, LEAF)
        return w

    # ---- the road's parapet rushing past
    def _fore(self, L, seed):
        st = Strip(self.H, L); P = self.P; H = self.H
        rng = np.random.default_rng(seed + 31)
        y0 = self.yf
        st.rect(0, y0 + P(2), L, H, ROAD)
        x = 0
        while x < L - P(40):                             # blocks of the low stone parapet, with gaps
            w = int(P(30) + rng.random() * P(26))
            st.faced(x, y0 + P(2), x + w, H - P(3), PARAPET, (rng, PARAPET_HI, .10), False)   # black stone, a limed coping
            st.rect(x - 1, y0, x + w + 1, y0 + P(2), LIME, FLAT, (rng, LIME_SH, .2)); st.rect(x - 1, y0, x + w + 1, y0 + 1, WHITE, RIM)
            x += w + int(P(6) + rng.random() * P(14))
        for mx in range(int(L * .3), L - P(10), max(P(400), L // 3)):   # milestones: white, an orange cap
            st.faced(mx, y0 - P(6), mx + P(5), y0 + P(2), MILE, edge=False)
            st.rect(mx, y0 - P(9), mx + P(5), y0 - P(6), MILE_TOP, RIM)
        for k in range(L // max(1, P(5))):               # grass along the verge
            gx = int(rng.integers(0, L)); hh = int(P(1) + rng.random() * P(3))
            st.rect(gx, y0 - hh, gx + 1, y0, GRASS, FACE_L)
        return st


# ---------------------------------------------------------------- the light of the moment
def light(alt, hor):
    """(intensity, tint, sun strength 0..1, glow 0..1) for the sun's altitude and the horizon colour."""
    hz = np.array(hor, np.float32)
    warm = hz / max(1.0, float(hz.max()))
    low = max(0.0, min(1.0, (.30 - alt) / .30))
    if alt >= 0:
        inten = .74 + .26 * min(1.0, alt / .30)
        tint = np.ones(3, np.float32) * (1 - .45 * low) + warm * .45 * low
        sun = 1.0 - .2 * low
    else:
        f = max(0.0, min(1.0, -alt / .22))
        inten = .74 - .40 * f
        tint = warm * .55 * (1 - f) + np.array((.62, .70, 1.12), np.float32) * (f + .45 * (1 - f))
        sun = .8 * (1 - f)
    glow = max(0.0, min(1.0, (0.08 - alt) / 0.15))
    return inten, tint, sun, glow


def materials_lut(alt, top, hor, t, sun_x=.5):
    """Colours for every shade code and material in this light: lut[shade, material] (RGB float).
    sun_x is where the sun (or the moon) is across the picture, 0 left to 1 right: faces towards it are lit."""
    inten, tint, sun, glow = light(alt, hor)
    hz = np.array(hor, np.float32)
    base = np.zeros((IDS, 3), np.float32)
    for i, (c, g) in M.items():
        base[i] = c
    col = base * inten * tint
    flick = 1.0 + .05 * math.sin(t * 9)
    for i, (c, g) in M.items():
        if g is not None:
            col[i] = col[i] * (1 - glow) + np.array(g, np.float32) * glow * flick
    side = (sun_x - .5) * 2
    k = .17 * sun
    f = np.array([1.0, 1.0 - k * side, 1.0 + k * side, .64 + .16 * (1 - sun), 1.0], np.float32)
    lut = col[None, :, :] * f[:, None, None]
    rim = (hz * .55 + np.array((255, 214, 150), np.float32) * .45) * max(0.0, 1 - abs(alt - .05) / .25)
    lut[RIM] = lut[RIM] * (1 - .35 * rim.max() / 255) + rim * .35
    for i, (c, g) in M.items():                               # what glows is never shaded
        if g is not None and glow > 0:
            lut[:, i] = col[i]
    return np.clip(lut, 0, 255)


def _soft(row, k):
    """A wide moving average along a row of colours (edges held), so the sun's disc never makes a hard column
    of haze on the hills below it."""
    pad = np.concatenate([np.repeat(row[:1], k, 0), row, np.repeat(row[-1:], k, 0)], 0)
    c = np.cumsum(pad, 0, dtype=np.float64)
    out = (c[2 * k:] - c[:-2 * k]) / (2 * k)
    return out[:len(row)].astype(np.float32)


def slide(strip, offset, W):
    cols = (np.arange(W) + int(offset)) % strip.L
    return strip.a[:, cols]


def scene(land, t, alt, top, hor, sky, sun_x=.5, style='colour'):
    """The sky (H x W x 3 float, already with the sun or the moon) with the scenery going by, lit by it, and the
    river mirroring it. Returns (image, mask of the near land and the water; the far and middle hills take the sky's colours)."""
    W, H = land.W, land.H
    lut = materials_lut(alt, top, hor, t, sun_x)
    img = sky.copy()
    haze = _soft(sky[min(H - 1, land.horizon)], max(3, W // 5))   # the sky's colour at the horizon, softened sideways
    landmask = np.zeros((H, W), bool)
    inten, tint, sun, glow = light(alt, hor)
    for name in ORDER:
        st = land.layers[name]
        off = t * land.speeds[name] - land.shift.get(name, 0)
        cols = (np.arange(W) + int(off)) % st.L
        y0 = st.top()                                       # only the rows this layer can reach
        ids = st.a[y0:, cols]; sh = st.sh[y0:, cols]
        mask = ids > 0
        if style == 'painted':
            colr = _styled(lut[sh, ids], ids, sh, name, style, alt, top, hor, haze, glow)
        else:                                               # the look is per material: restyle the table, not the pixels
            colr = _styled(lut, _IDGRID, _SHGRID, name, style, alt, top, hor, haze, glow)[sh, ids]
        h = HAZE[name] * (.8 + .2 * (1 - glow))
        if h:
            colr = colr * (1 - h) + haze[None, :, :] * h
        img[y0:] = np.where(mask[..., None], colr, img[y0:])
        if name in ('far', 'mid'):
            landmask[y0:] &= ~mask
        else:
            landmask[y0:] |= mask
        if y0:
            ids = np.concatenate([np.zeros((y0, W), np.uint8), ids], 0)
        if name == 'mid':                                   # turbine blades turning
            for (tx, ty, r) in getattr(st, 'turbines', []):
                sx = (tx - off) % st.L
                if -r <= sx < W + r:
                    for b in range(3):
                        a = t * 1.6 + tx + b * 2 * math.pi / 3
                        for k in range(1, r):
                            xx = int(round(sx + math.cos(a) * k)); yy = int(round(ty + math.sin(a) * k))
                            if 0 <= xx < W and 0 <= yy < H:
                                img[yy, xx] = lut[FLAT, TURB] * (1 - h) + haze[xx] * h
        if name in ('back', 'village'):
            for (bx_, by_, n, m) in st.banners:             # the big swallow-tailed flags wave
                sx = int((bx_ - off) % st.L)
                if -n <= sx < W:
                    hh = max(2, n // 3)
                    for k in range(n):
                        wave = int(round(math.sin(t * 3.2 - k * .6) * (k / n) * 1.5))
                        notch = k > n * .7 and abs(k - n) < hh
                        for j in range(hh):
                            if notch and j == hh // 2:
                                continue
                            xx, yy = sx + k, by_ + j + wave
                            if 0 <= xx < W and 0 <= yy < H:
                                img[yy, xx] = lut[FACE_R if j == hh - 1 else FLAT, m]
            for (dx_, dy_) in st.dust:                      # bhandara: turmeric drifting up in the light
                sx = (dx_ - off) % st.L
                if -20 <= sx < W + 20:
                    for k in range(14):
                        ph = (t * .35 + k * .137 + dx_ * .01) % 1.0
                        xx = int(sx + math.sin(k * 2.3 + t * .8) * 6 * ph + (k - 7) * .6)
                        yy = int(dy_ - ph * 10 + math.cos(k + t) * 1.5)
                        if 0 <= xx < W and 0 <= yy < H:
                            a = .75 * (1 - ph)
                            img[yy, xx] = img[yy, xx] * (1 - a) + np.array((242, 196, 52), np.float32) * a
            for (fx, fy) in st.flags:                       # flags flutter
                sx = int((fx - off) % st.L)
                if 0 <= sx < W - 4:
                    for k in range(3):
                        yy = fy + (1 if (k + int(t * 4)) % 3 == 0 else 0)
                        if 0 <= yy < H:
                            img[yy, sx + k] = lut[FLAT, FLAG]
                            if k < 2 and yy + 1 < H:
                                img[yy + 1, sx + k] = lut[FACE_R, FLAG]
            if glow > .2:                                   # lamps burn after dusk, with a soft halo
                for (lx, ly) in st.lamps:
                    sx = int((lx - off) % st.L)
                    if 0 <= sx < W and 0 <= ly < H and math.sin(t * 7 + lx) > -.7:
                        for (hx, hy) in ((sx - 1, ly), (sx + 1, ly), (sx, ly - 1), (sx, ly + 1)):
                            if 0 <= hx < W and 0 <= hy < H:
                                img[hy, hx] = img[hy, hx] * (1 - .45 * glow) + np.array((255, 190, 90)) * .45 * glow
                        img[ly, sx] = (255, 214, 124)
        if name == 'village':
            img = _reflect(land, img, ids == WATER, t, inten, tint)
    if alt < -.05:                                           # fireflies over the bank at night
        for (fx, fy, ph) in land.flies:
            xx = int((fx + 6 * math.sin(t * .7 + ph)) % W); yy = int(fy + 3 * math.sin(t * 1.1 + ph * 2))
            if 0 <= yy < H and math.sin(t * 2.3 + ph * 3) > .4:
                img[yy, xx] = (220, 240, 120)
    return img, landmask


STYLES = ('colour', 'silhouette', 'painted', 'monsoon')
_IDGRID = np.broadcast_to(np.arange(IDS)[None, :], (5, IDS))
_SHGRID = np.broadcast_to(np.arange(5)[:, None], (5, IDS))
_GLOWS = np.array([i in M and M[i][1] is not None for i in range(IDS)])


def _styled(colr, ids, sh, name, style, alt, top, hor, haze, glow):
    """The look: 'colour' as lit; 'silhouette' the land dark against the sky like the v5.37 sunset, only the
    edges catching the light and the lamps burning; 'painted' every colour pulled towards the sky's own;
    'monsoon' grey-green and soft under cloud."""
    if style == 'colour':
        return colr
    hz = np.array(hor, np.float32); tp = np.array(top, np.float32)
    lit = _GLOWS[ids][..., None] & (glow > 0)
    if style == 'silhouette':
        depth = {'far': .35, 'mid': .55, 'back': .72, 'village': .86, 'fore': .95}[name]
        dark = hz * (.42 - .30 * depth) + tp * (.30 - .10 * depth)
        day = max(0.0, min(1.0, (alt - .05) / .5))
        k = depth * (1 - .55 * day)
        out = colr * (1 - k) + dark[None, None, :] * k
        rim = (sh == RIM)[..., None]
        out = np.where(rim, out * .6 + (hz * .9 + 20) * .4, out)
        return np.where(lit, colr, out)
    if style == 'painted':
        k = .38
        out = colr * (1 - k) + haze[None, :, :] * k * 1.05
        return np.where(lit, colr, out)
    if style == 'monsoon':
        grey = colr.mean(-1, keepdims=True)
        out = colr * .45 + grey * .55
        out = out * np.array((.86, .95, .94), np.float32) + np.array((10, 16, 16), np.float32)
        return np.where(lit, colr, out)
    return colr


def _reflect(land, img, wmask, t, inten, tint):
    """The river: everything above the water line mirrored, rippling, darkened and tinted by the water, with
    slow glints; at night the lamps streak across it."""
    H, W = land.H, land.W
    yw = land.yw
    if not wmask[yw:].any():
        return img
    rows = np.arange(yw, H)
    src = np.clip(land.yg - 1 - (rows - yw) * 1.15, 0, H - 1).astype(int)   # the town on the bank, upside down
    depth = (rows - yw) / max(1, H - yw)
    ripple = np.round(np.sin(rows * 1.7 + t * 1.8) * (.3 + depth * 1.4)).astype(int)
    xs = (np.arange(W)[None, :] + ripple[:, None]) % W
    mirrored = (img[src[:, None], xs] + img[src[:, None], (xs + 1) % W]) * .5
    water = np.array(M[WATER][0], np.float32) * inten * tint
    k = (.40 + .28 * depth)[:, None, None]
    refl = mirrored * (1 - k) * .9 + water[None, None, :] * k
    glint = (rows % 3 == 0)[:, None] & (np.sin(np.arange(W)[None, :] * .37 + rows[:, None] * 2.1 + t * 1.3) > .86)
    refl = np.where(glint[..., None], refl * 1.15 + 8, refl)
    out = img.copy()
    m = wmask[yw:]
    out[yw:][m] = refl[m]
    return out
