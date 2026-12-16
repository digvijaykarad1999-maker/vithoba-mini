#!/usr/bin/env python3
"""VITHOBA W3-10: five more towns on BUFFER's road.

  DEHU      on the Indrayani, Tukaram's village: a small ghat, his temple, the nandurki tree, warkaris; behind
            it, the white tiers of the Gatha mandir
  PAITHAN   on the Godavari: Eknath's long ghat, the Nath temple, Paithani silks hung out to dry on lines,
            peacock colours with gold zari borders
  WAI       Dakshin Kashi on the Krishna: ghats the whole length of the front, small temples standing on the
            steps, the Dholya Ganpati's big black-stone temple at the water; the Sahyadri hills close behind
            with Pandavgad's walls on top
  MORGAON   Mayureshwar, the first of the Ashtavinayak: the black-stone temple walled like a fort, its four
            corner towers like minarets, the Nandi and the deepmalas before the gate, flat jowar country around
  LONAR     the crater lake: the long, low rim with the green water showing through a dip in it, forest on the
            slopes; at the front, the Daitya Sudan temple, low, wide and carved in bands, its spire never built

The scenery itself (vithoba_village_v538.py) is the same file the Pis run, byte for byte, so it is not edited:
this module adds the new towns' drawings and notes to it when imported, before any picture is made, and sets
the road's order so the towns that are near each other in life sit together (Alandi then Dehu, Menavali then
Wai, Morgaon then Jejuri). apply() is safe to call twice.
"""
from __future__ import annotations
import math

import vithoba_village_v538 as V
from vithoba_village_v538 import (FLAT, FACE_L, FACE_R, RECESS, RIM, BASALT, BASALT_HI, BASALT_DK, TEAK, TEAK_DK,
                                  LIME, LIME_SH, INDIGO, WINDOW, NIRANJAN, KALASH, SAFFRON, BRASS, LEAF, LEAF_DK,
                                  EARTH, GRASS, WATER, MID, MIDTREE, SARI, SARI2, BHAGWA, KUMKUM, POLE, TRUNK,
                                  COW, OCHRE)

NEW_NOTES = {
    'dehu': ('DEHU', 'on the Indrayani · Tukaram’s village · the Gatha mandir'),
    'paithan': ('PAITHAN', 'on the Godavari · Eknath’s ghat · Paithani silks drying'),
    'wai': ('WAI', 'Dakshin Kashi · the Dholya Ganpati on the Krishna'),
    'morgaon': ('MORGAON', 'Mayureshwar · the first of the Ashtavinayak'),
    'lonar': ('LONAR', 'the crater lake · the Daitya Sudan temple'),
}
ROUTE = (('alandi', 470), ('dehu', 440), ('gadhi', 430), ('pandharpur', 560), ('paithan', 480), ('koli', 360),
         ('menavali', 440), ('wai', 480), ('morgaon', 460), ('jejuri', 460), ('lonar', 470), ('tuljapur', 480))


# ---------------------------------------------------------------- shared pieces
def _shikhara(self, st, sx, base, bw, h, m=LIME, dark=LIME_SH, hi=LIME, flag=True):
    """A curved stepped spire like _spire, in any stone or plaster."""
    P = self.P
    tiers = max(4, h // max(1, P(3)))
    for j in range(tiers):
        f = j / tiers
        half = bw * (1 - f ** 1.4) + 1
        y1 = base - j * (h / tiers); y0 = y1 - h / tiers
        c = m if j % 2 == 0 else dark
        st.rect(sx - half, y0, sx, y1, c, FACE_L); st.rect(sx, y0, sx + half, y1, c, FACE_R)
        st.rect(sx - half, y0, sx + half, y0 + 1, hi, RIM)
    top = base - h
    st.rect(sx - P(2), top - P(2), sx + P(2), top, hi, RIM)
    st.rect(sx - P(.8), top - P(5), sx + P(.8) + 1, top - P(2), KALASH, RIM)
    if flag:
        st.rect(sx + P(2), top - P(11), sx + P(2) + 1, top, POLE)
        st.flags.append((sx + P(2) + 1, top - P(11)))
    return top


def _hill(self, st, c, hw, top, g, flat=0.0, power=1.4):
    """A hill rising behind a town (flat: the share of its width that is a level top)."""
    for x in range(c - hw, c + hw):
        f = max(0.0, (abs(x - c) / hw - flat) / max(.01, 1 - flat))
        y = top + int((f ** power) * (g - top))
        st.rect(x, y, x + 1, g + self.P(2), MID if x < c else MIDTREE, FACE_L if x < c else FACE_R)


def _saris(self, st, x, g, rng):
    """Paithani silks hung out to dry: a line between two poles, the saris hanging from it, each in its own
    colour with a gold zari border and a bright pallu."""
    P = self.P
    n = int(rng.integers(4, 7)); pw = P(5); gap = P(1.5)
    w = n * (pw + gap) + P(2)
    top = g - P(17)
    st.rect(x, top - P(1), x + 1, g, POLE); st.rect(x + w, top - P(1), x + w + 1, g, POLE)
    st.rect(x, top, x + w + 1, top + 1, TEAK_DK)
    cols = [SARI, SARI2, INDIGO, BHAGWA, KUMKUM, SARI]
    start = int(rng.integers(0, len(cols)))
    for k in range(n):
        px_ = x + P(1.5) + k * (pw + gap)
        col = cols[(start + k) % len(cols)]
        ln = int(P(10) + rng.random() * P(2))
        for j in range(pw):
            st.rect(px_ + j, top + 1, px_ + j + 1, top + 1 + ln, col, RECESS if j % 3 == 2 else (FACE_L if j < pw // 2 else FACE_R))
        st.rect(px_, top + 1 + ln - P(2), px_ + pw, top + 1 + ln, BRASS, RIM)            # the zari border
        st.rect(px_, top + 1, px_ + 1, top + 1 + ln, KALASH)
        if k % 2 == 0:                                                                  # the pallu, bright bands
            for yy in range(top + P(3), top + ln - P(3), max(2, P(2.5))):
                st.rect(px_ + 1, yy, px_ + pw, yy + 1, KALASH if (yy // 2) % 2 else SAFFRON)
    return w + P(2)


# ---------------------------------------------------------------- DEHU
def _town_dehu(self, st, x0, x1, rng):
    P = self.P; g, yw = self.yg, self.yw
    gx0, gx1 = x0 + P(24), x1 - P(24)
    self._embankment(st, gx0 - P(10), gx1 + P(10), rng)
    c = (gx0 + gx1) // 2
    self._steps(st, c - P(34), c + P(34), rng)
    self._people(st, c - P(34), c + P(34), rng, every=10)
    x = self._row(st, gx0 + P(10), gx1, g, ['wada', 'tulsi', 'warkari', 'wada'], rng)
    x = self._row(st, max(x, c - P(44)), gx1, g, ['temple_small', 'deepmala'], rng)       # Tukaram's temple
    self._c_banyan(st, x + P(4), g, rng); x += P(42)                                      # the nandurki tree
    self._row(st, x, gx1, g, ['warkari', 'wada', 'women', 'wada'], rng)
    for k in range(2):
        self._boat(st, int(gx0 + (k + .3) * (gx1 - gx0) / 2 + rng.random() * P(24)), yw + P(7), rng)


def _back_dehu(self, st, a, b, g, rng):
    """The town behind, and over it the Gatha mandir: a broad white building in tiers, rows of arched windows,
    little domes at its corners, a tall white spire."""
    P = self.P
    self._roofs(st, a, b, g, rng, climb=5)
    cx = (a + b) // 2 + P(40); base = g - P(6)
    hw = P(32)
    st.faced(cx - hw, base - P(11), cx + hw, base, LIME, (rng, LIME_SH, .06), LIME)
    for wx in range(cx - hw + P(3), cx + hw - P(3), P(6)):
        st.rect(wx, base - P(8), wx + P(3), base - P(3), WINDOW, RECESS)
        st.lamps.append((wx + P(1), base - P(5)))
    st.faced(cx - P(22), base - P(18), cx + P(22), base - P(11), LIME, edge=LIME_SH)
    for wx in range(cx - P(19), cx + P(19), P(5)):
        st.rect(wx, base - P(16), wx + P(2), base - P(13), WINDOW, RECESS)
    for dx in (-P(28), P(28)):                                                             # the corner domes
        n = P(4)
        for k in range(n):
            half = int(P(4) * math.sqrt(max(0, 1 - (k / n) ** 2)))
            st.rect(cx + dx - half, base - P(11) - k - 1, cx + dx, base - P(11) - k, LIME, FACE_L)
            st.rect(cx + dx, base - P(11) - k - 1, cx + dx + half, base - P(11) - k, LIME_SH, FACE_R)
        st.px(cx + dx, base - P(11) - n - 1, KALASH, RIM)
    _shikhara(self, st, cx, base - P(18), P(12), P(30))


# ---------------------------------------------------------------- PAITHAN
def _town_paithan(self, st, x0, x1, rng):
    P = self.P; g, yw = self.yg, self.yw
    gx0, gx1 = x0 + P(20), x1 - P(20)
    self._embankment(st, gx0 - P(6), gx1 + P(6), rng)
    self._steps(st, gx0, gx1, rng)                                                         # Eknath's long ghat
    for cx in range(gx0 + P(10), gx1 - P(12), P(110)):
        self._chhatri(st, cx, g, rng)
    self._people(st, gx0, gx1, rng, every=14)
    x = self._row(st, gx0 + P(18), gx1, g, ['wada', 'women', 'saris'], rng)
    x = self._row(st, x + P(4), gx1, g, ['temple', 'deepmala', 'wada'], rng)               # the Nath temple
    self._row(st, x + P(4), gx1, g, ['saris', 'wada', 'tulsi', 'saris'], rng)
    for k in range(2):
        self._boat(st, int(gx0 + (k + .25) * (gx1 - gx0) / 2 + rng.random() * P(20)), yw + P(7), rng)


def _back_paithan(self, st, a, b, g, rng):
    P = self.P
    self._roofs(st, a, b, g, rng, climb=9, trees=.1)
    self._spire(st, int(a + (b - a) * .42), g - P(10), P(6), P(22))
    wx = int(a + (b - a) * .66)                                                             # an old wada's long wall
    st.faced(wx, g - P(16), wx + P(46), g, BASALT, (rng, BASALT_DK, .2), BASALT_HI)
    for k in range(wx + P(3), wx + P(44), P(7)):
        st.rect(k, g - P(12), k + P(3), g - P(8), WINDOW, RECESS); st.lamps.append((k + P(1), g - P(10)))


# ---------------------------------------------------------------- WAI
def _town_wai(self, st, x0, x1, rng):
    P = self.P; g, yw = self.yg, self.yw
    gx0, gx1 = x0 + P(20), x1 - P(20)
    self._embankment(st, gx0 - P(6), gx1 + P(6), rng)
    self._steps(st, gx0, gx1, rng)
    self._people(st, gx0, gx1, rng, every=14)
    x = self._row(st, gx0 + P(12), gx1, g, ['temple_small', 'chhatri', 'wada'], rng)
    tx = x + P(6)                                                                           # the Dholya Ganpati
    w = self._temple(st, tx, g, rng)
    mw = int(w * .42); sx = tx + P(4) + mw + P(12); my = g - P(3)
    st.rect(sx - P(1.5), my - P(6), sx + P(1.5), my - P(1), SAFFRON, RECESS)               # Ganpati in the sanctum
    st.rect(tx + P(2), g - P(1), tx + w - P(2), g, KUMKUM, RIM)
    x = tx + w + P(6)
    self._row(st, x, gx1, g, ['deepmala', 'temple_small', 'wada', 'women', 'chhatri', 'wada'], rng)
    for k in range(int((gx1 - gx0) / P(36))):                                               # washing at the water
        px_ = int(rng.integers(gx0, gx1)); st.rect(px_, yw - P(3), px_ + P(1.5), yw, SARI if k % 2 else SARI2, FACE_L)
    for k in range(2):
        self._boat(st, int(gx0 + (k + .4) * (gx1 - gx0) / 2 + rng.random() * P(20)), yw + P(8), rng)


def _back_wai(self, st, a, b, g, rng):
    """The Sahyadris close behind: two steep hills, one flat-topped with Pandavgad's walls along its rim."""
    P = self.P
    c1, c2 = a + (b - a) // 3, a + (b - a) * 3 // 4
    _hill(self, st, c2, P(90), g - P(34), g, flat=.0, power=1.2)
    _hill(self, st, c1, P(120), g - P(44), g, flat=.18, power=1.1)
    top = g - P(44)
    st.faced(c1 - P(22), top - P(5), c1 + P(22), top + P(1), BASALT, (rng, BASALT_DK, .2), BASALT_HI)
    for k in range(-22, 23, 4):
        st.rect(c1 + P(k), top - P(7), c1 + P(k) + P(2), top - P(5), BASALT)
    st.rect(c1, top - P(22), c1 + 1, top - P(7), POLE); st.banners.append((c1 + 1, top - P(22), P(10), BHAGWA))
    self._roofs(st, a, b, g, rng, climb=3, trees=.25)


# ---------------------------------------------------------------- MORGAON
def _mayureshwar(self, st, x, g, rng):
    """The temple walled like a fort: a black-stone wall, four tall corner towers with small domes (the front
    pair taller, the back pair darker), the gate with its drum-house over it, the spire rising inside."""
    P = self.P; w = P(92)
    for tx in (x + P(14), x + w - P(19)):                                                   # the back towers
        st.faced(tx, g - P(30), tx + P(5), g - P(10), BASALT_DK, edge=BASALT)
        st.tri(tx - P(1), tx + P(6), g - P(30), tx + P(2.5), g - P(35), LIME_SH)
    _shikhara(self, st, x + w // 2, g - P(14), P(13), P(24), m=LIME_SH, dark=LIME, hi=LIME)
    st.faced(x, g - P(14), x + w, g, BASALT, (rng, BASALT_DK, .22), BASALT_HI)              # the wall
    for k in range(x, x + w, P(4)):
        st.rect(k, g - P(16), k + P(2), g - P(14), BASALT, RIM)
    for tx in (x - P(2), x + w - P(4)):                                                     # the front towers
        st.faced(tx, g - P(36), tx + P(6), g, BASALT, (rng, BASALT_DK, .15), BASALT_HI)
        for yy in range(g - P(32), g - P(4), P(7)):
            st.rect(tx, yy, tx + P(6), yy + 1, BASALT_HI, RIM)
        n = P(4)
        for k in range(n):
            half = int(P(3.5) * math.sqrt(max(0, 1 - (k / n) ** 2)))
            st.rect(tx + P(3) - half, g - P(36) - k - 1, tx + P(3), g - P(36) - k, LIME, FACE_L)
            st.rect(tx + P(3), g - P(36) - k - 1, tx + P(3) + half, g - P(36) - k, LIME_SH, FACE_R)
        st.px(tx + P(3), g - P(36) - n - 1, KALASH, RIM)
        st.lamps.append((tx + P(3), g - P(30)))
    mx = x + w // 2                                                                          # the gate
    st.faced(mx - P(10), g - P(22), mx + P(10), g, BASALT, (rng, BASALT_DK, .2), BASALT_HI)
    for dy in range(P(12)):
        half = int(P(5) * math.sqrt(max(0, 1 - max(0, dy - P(7)) ** 2 / max(1, P(5)) ** 2)))
        st.rect(mx - half, g - dy - 1, mx + half, g - dy, TEAK_DK, RECESS)
    st.faced(mx - P(8), g - P(28), mx + P(8), g - P(22), LIME, edge=LIME_SH)                # the drum-house
    for wx in range(mx - P(6), mx + P(6), P(4)):
        st.rect(wx, g - P(26), wx + P(2), g - P(23), WINDOW, RECESS)
    st.lamps += [(mx - P(6), g - P(15)), (mx + P(6), g - P(15))]
    return w


def _nandi(self, st, x, g, rng):
    """The black-stone Nandi, seated, facing the gate."""
    P = self.P; w = P(12)
    st.faced(x, g - P(2), x + w, g, BASALT_HI, edge=False)
    st.faced(x + P(1), g - P(6), x + w - P(2), g - P(2), BASALT_DK, edge=BASALT)
    st.rect(x + P(3), g - P(8), x + P(6), g - P(6), BASALT_DK, RIM)                          # the hump
    st.faced(x + w - P(3), g - P(8), x + w, g - P(4), BASALT_DK, edge=BASALT)               # the head
    st.px(x + w - P(1), g - P(9), BASALT_HI, RIM)
    st.rect(x + P(1), g - P(5), x + w - P(3), g - P(4), BRASS, RIM)                           # its garland
    return w


def _town_morgaon(self, st, x0, x1, rng):
    P = self.P; g, yw = self.yg, self.yw
    gx0, gx1 = x0 + P(24), x1 - P(24)
    self._embankment(st, gx0 - P(10), gx1 + P(10), rng)
    x = self._row(st, gx0 + P(10), gx1, g, ['wada', 'women', 'wada'], rng)
    x = self._row(st, x + P(6), gx1, g, ['deepmala', 'nandi', 'deepmala'], rng)
    w = _mayureshwar(self, st, x + P(10), g, rng)
    c = x + P(10) + w // 2
    self._steps(st, c - P(14), c + P(14), rng)
    self._people(st, c - P(30), c + P(30), rng, every=8)
    self._row(st, x + P(10) + w + P(8), gx1, g, ['warkari', 'wada', 'tulsi', 'wada'], rng)
    self._boat(st, gx1 - P(40), yw + P(7), rng)


def _back_morgaon(self, st, a, b, g, rng):
    """Flat jowar country round the town: low roofs, haystacks, a few palms."""
    P = self.P; x = a
    while x < b - P(30):
        r = rng.random()
        if r < .45:
            w = self._house(st, x, g, rng)
        elif r < .65:
            w = self._c_haystack(st, x, g, rng)
        elif r < .8:
            w = self._c_palm(st, x, g + P(2), rng)
        else:
            w = self._tree(st, x, g + P(2), rng, small=True)
        x += w + int(P(4) + rng.random() * P(8))


# ---------------------------------------------------------------- LONAR
def _daitya_sudan(self, st, x, g, rng):
    """Low and wide, its walls carved in bands and broken into many small faces (the plan is a star), a
    porch to one side, and a flat stepped top where the spire was never finished."""
    P = self.P; w = P(74)
    st.faced(x - P(3), g - P(3), x + w + P(3), g, BASALT, (rng, BASALT_DK, .15), BASALT_HI)  # the plinth
    st.faced(x, g - P(5), x + w, g - P(3), BASALT_DK, edge=BASALT_HI)
    mx0, mx1 = x + P(2), x + P(24)                                                            # the porch
    st.faced(mx0, g - P(14), mx1, g - P(5), BASALT_DK, edge=False)
    for px_ in range(mx0 + P(1), mx1, P(4)):
        st.rect(px_, g - P(14), px_ + P(1.5), g - P(5), BASALT_HI, FACE_L)
    st.faced(mx0 - P(1), g - P(16), mx1 + P(1), g - P(14), BASALT, edge=BASALT_HI)
    sx0, sx1 = x + P(26), x + w                                                               # the sanctum's walls
    k = 0
    for fx in range(sx0, sx1, P(4)):                                                          # the star's faces
        st.rect(fx, g - P(22), min(sx1, fx + P(4)), g - P(5), BASALT, FACE_L if k % 2 == 0 else FACE_R, (rng, BASALT_DK, .12))
        k += 1
    for yy in range(g - P(21), g - P(5), P(3)):                                               # the carved bands
        st.rect(sx0, yy, sx1, yy + 1, BASALT_HI if (yy // P(3)) % 2 else BASALT_DK, RIM)
    st.rect(sx0 + P(18), g - P(12), sx0 + P(24), g - P(5), TEAK_DK, RECESS)
    st.lamps.append((sx0 + P(21), g - P(8)))
    y = g - P(22)
    for j in range(3):                                                                        # the unfinished top
        inset = P(5) * (j + 1)
        st.faced(sx0 + inset, y - P(3), sx1 - inset, y, BASALT if j % 2 == 0 else BASALT_DK, edge=BASALT_HI)
        y -= P(3)
    return w + P(3)


def _town_lonar(self, st, x0, x1, rng):
    P = self.P; g, yw = self.yg, self.yw
    st.rect(x0 + P(10), g, x1 - P(10), yw, EARTH, FLAT, (rng, GRASS, .3))                    # a plain bank, no ghat
    x = self._row(st, x0 + P(24), x1, g, ['wada', 'women', 'wada'], rng)
    x += P(10)
    x += _daitya_sudan(self, st, x, g, rng) + P(8)
    self._tree(st, x, g, rng); x += P(20)                                                     # tamarinds
    self._tree(st, x, g, rng); x += P(18)
    self._row(st, x, x1 - P(10), g, ['wada', 'tulsi', 'wada', 'warkari'], rng)
    self._people(st, x0 + P(20), x1 - P(20), rng, every=40)
    for k in range(int((x1 - x0) / P(6))):                                                    # reeds at the water
        rx = int(rng.integers(x0 + P(10), x1 - P(10))); rh = int(P(2) + rng.random() * P(4))
        st.rect(rx, yw - rh, rx + 1, yw + P(1), GRASS, FACE_L)


def _back_lonar(self, st, a, b, g, rng):
    """The crater's rim: a long low ridge, wooded, dipping in the middle so the green lake shows."""
    P = self.P; c = (a + b) // 2; hw = min(P(170), (b - a) // 2)
    rim = g - P(46); dip = g - P(30)
    for x in range(c - hw, c + hw):
        f = abs(x - c) / hw
        if f > .72:
            y = rim + int(((f - .72) / .28) ** 1.3 * (g - rim))
        elif f > .42:
            y = rim
        else:
            y = dip - int((f / .42) ** 2 * (dip - rim))
        st.rect(x, y, x + 1, g + P(2), MID if x < c else MIDTREE, FACE_L if x < c else FACE_R)
    lake = dip + P(1)
    lw = int(hw * .36)
    for x in range(c - lw, c + lw):                                                           # the lake
        f = abs(x - c) / lw
        st.rect(x, lake, x + 1, lake + max(1, int(P(5) * (1 - f * f))), WATER, FLAT, (rng, LEAF_DK, .3))
    for x in range(c - hw + P(10), c + hw - P(10), P(5)):                                     # the forest on the rim
        f = abs(x - c) / hw
        if .3 < f < .85 and rng.random() < .7:
            y = rim if f <= .72 else rim + int(((f - .72) / .28) ** 1.3 * (g - rim))
            r = int(P(2) + rng.random() * P(2))
            for dy in range(-r, 1):
                half = int(math.sqrt(max(0, r * r - dy * dy)) * 1.3)
                st.rect(x - half, y + dy, x + half + 1, y + dy + 1, LEAF_DK if rng.random() < .5 else MIDTREE)
    self._spire(st, c + lw + P(4), dip + P(4), P(3), P(10))                                   # a temple at the water
    self._roofs(st, a, c - hw + P(10), g, rng, climb=2)
    self._roofs(st, c + hw - P(10), b, g, rng, climb=2)


PIECES = {'_town_dehu': _town_dehu, '_back_dehu': _back_dehu, '_town_paithan': _town_paithan, '_back_paithan': _back_paithan,
          '_town_wai': _town_wai, '_back_wai': _back_wai, '_town_morgaon': _town_morgaon, '_back_morgaon': _back_morgaon,
          '_town_lonar': _town_lonar, '_back_lonar': _back_lonar, '_saris': _saris, '_nandi': _nandi}


def apply():
    """Add the new towns to the shared scenery (once)."""
    for name, fn in PIECES.items():
        setattr(V.Landscape, name, fn)
    V.TOWN_NOTES.update(NEW_NOTES)
    V.Landscape.TOWNS = ROUTE
    return V


apply()
