# Redraw C and 5 in Pixelify Sans (OFL) so they read clearly: C gets a real opening, 5 a flat top and square bowl.
import sys
from fontTools.ttLib import TTFont
from fontTools.pens.ttGlyphPen import TTGlyphPen
src, out = sys.argv[1], sys.argv[2]
f = TTFont(src)
gs = f.getGlyphSet(); cmap = f.getBestCmap()
def poly(pen, pts):            # clockwise, as TrueType wants for outer contours
    pen.moveTo(pts[0]); [pen.lineTo(p) for p in pts[1:]]; pen.closePath()
def rects(pen, rs):
    for x0, y0, x1, y1 in rs: poly(pen, [(x0, y0), (x0, y1), (x1, y1), (x1, y0)])
glyphs = {}
pen = TTGlyphPen(gs)
poly(pen, [(150, -11), (150, 75), (61, 75), (61, 548), (150, 548), (150, 636), (446, 636), (446, 548), (536, 548), (536, 450),
           (417, 450), (417, 511), (179, 511), (179, 113), (417, 113), (417, 175), (536, 175), (536, 75), (446, 75), (446, -11)][::-1])
glyphs['C'] = pen.glyph()
pen = TTGlyphPen(gs)
rects(pen, [(61, 548, 536, 636), (61, 300, 179, 548), (179, 300, 417, 388), (417, 113, 536, 388), (150, -11, 446, 113), (61, 75, 150, 113), (61, 113, 179, 175)])
glyphs['five'] = pen.glyph()
for name, g in glyphs.items():
    f['glyf'][name] = g
    w, lsb = f['hmtx'][name]
    g.recalcBounds(f['glyf']); f['hmtx'][name] = (w, g.xMin)
for r in f['name'].names:       # OFL: a changed font goes under a new name
    if r.nameID in (1, 4, 16):
        r.string = 'Vithoba Pixel' + (' SemiBold' if r.nameID == 4 else '')
    elif r.nameID == 6:
        r.string = 'VithobaPixel-SemiBold'
f.save(out)
print('saved', out)
