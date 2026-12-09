# /// script
# requires-python = ">=3.10"
# dependencies = ["fonttools[woff]", "uharfbuzz", "resvg-py"]
# ///
"""Builds the CNTXT1 brand kit: the mark, its small cut, the wordmark, the lockups and the PNGs.

    uv run brand/build.py --font path/to/DMSans-variable.(ttf|woff2)

The font is only needed to outline the wordmark; the SVGs it writes carry paths, not text.
DM Sans is SIL OFL: https://fonts.google.com/specimen/DM+Sans (the variable file with a wght axis).
Run from the repo root. Writes into brand/ and brand/png/.
"""
import argparse, io, math, os
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
import uharfbuzz as hb
import resvg_py

OUT = os.path.dirname(os.path.abspath(__file__))

# ── Colours (see tokens.css) ──
P = {50: '#F3EFFA', 100: '#E3DAF3', 200: '#C3B3E3', 300: '#A892D8', 400: '#8C6FCB', 500: '#6F4FB8',
     600: '#5E42A6', 700: '#4F3591', 800: '#3B2670', 900: '#26184B'}
CREAM = '#FBF4E6'
DARK = '#160E2C'  # the dark ground the on-dark files are drawn for

# ── The mark: a cream centre cell marked 1, six touching cells stepping through the ramp ──
HEX = ('M109.6 14Q120 8 130.4 14L206.6 58Q217 64 217 76L217 164Q217 176 206.6 182L130.4 226Q120 232 109.6 226'
       'L33.4 182Q23 176 23 164L23 76Q23 64 33.4 58Z')

def cell(cx, cy, q, fill):
    pts = [(cx + q * math.cos(math.pi / 6 + i * math.pi / 3), cy + q * math.sin(math.pi / 6 + i * math.pi / 3)) for i in range(6)]
    return '<path d="M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in pts) + f'Z" fill="{fill}"/>'

def mark_inner(small=False):
    shades = [P[200], P[300], P[400], P[500], P[600], P[400]]
    ring = ''.join(cell(120 + 60 * math.cos(i * math.pi / 3), 120 + 60 * math.sin(i * math.pi / 3), 32, shades[i]) for i in range(6))
    one = '' if small else (f'<g transform="translate(120 120) scale(.9)"><rect x="-6" y="-19" width="13" height="38" fill="{P[800]}"/>'
                            f'<path d="M-6 -19L-16 -10V-2L-6 -10Z" fill="{P[800]}"/></g>')
    return f'<rect x="0" y="0" width="240" height="240" fill="{P[900]}"/>' + ring + cell(120, 120, 32, CREAM) + one

def mark_group(cid, small=False):
    return f'<clipPath id="{cid}"><path d="{HEX}"/></clipPath><g clip-path="url(#{cid})">{mark_inner(small)}</g>'

def svg(w, h, body, label='CNTXT1', bg=None):
    back = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ''
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" role="img" aria-label="{label}">'
            f'{back}{body}</svg>\n')

# ── Outlined type ──
class Face:
    def __init__(self, path):
        f = TTFont(path); f.flavor = None
        buf = io.BytesIO(); f.save(buf); self.data = buf.getvalue()
        self.font = TTFont(io.BytesIO(self.data))
        self.upm = self.font['head'].unitsPerEm
        self.hbfont = hb.Font(hb.Face(self.data))

    def run(self, text, wght, size, tracking=0.0):
        """Return (list of (char, svg path d), advance width, cap height) at `size` units, baseline y=0."""
        self.hbfont.set_variations({'wght': wght})
        buf = hb.Buffer(); buf.add_str(text); buf.guess_segment_properties()
        hb.shape(self.hbfont, buf, {'kern': True, 'liga': False})
        gs = self.font.getGlyphSet(location={'wght': wght})
        order = self.font.getGlyphOrder(); k = size / self.upm
        x = 0.0; out = []
        for i, (info, pos) in enumerate(zip(buf.glyph_infos, buf.glyph_positions)):
            pen = SVGPathPen(gs, ntos=lambda v: f'{v:.1f}')
            gs[order[info.codepoint]].draw(TransformPen(pen, (k, 0, 0, -k, x + pos.x_offset * k, -pos.y_offset * k)))
            out.append((text[info.cluster], pen.getCommands()))
            x += pos.x_advance * k
            if i < len(text) - 1: x += tracking * size
        cap = self.font['OS/2'].sCapHeight * k
        return out, x, cap

def wordmark(face, size, on_dark=False):
    """CNTXT in ink, the 1 in purple. DM Sans 900, tracking -0.035em. Returns (svg body, width, height of the C)."""
    glyphs, width, _ = face.run('CNTXT1', 900, size, -0.035)
    _, _, cap = face.run('C', 900, size)
    ink, one = (CREAM, P[300]) if on_dark else (P[900], P[500])
    body = (f'<path fill="{ink}" d="' + ''.join(d for c, d in glyphs if c != '1') + '"/>'
            f'<path fill="{one}" d="' + ''.join(d for c, d in glyphs if c == '1') + '"/>')
    return body, width, cap

def write(name, text):
    with open(os.path.join(OUT, name), 'w') as fh: fh.write(text)

def png(name, svg_text, width):
    os.makedirs(os.path.join(OUT, 'png'), exist_ok=True)
    with open(os.path.join(OUT, 'png', name), 'wb') as fh:
        fh.write(bytes(resvg_py.svg_to_bytes(svg_string=svg_text, width=width)))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--font', required=True, help='DM Sans variable font (ttf or woff2)')
    face = Face(ap.parse_args().font)

    # Mark and small cut (the small cut drops the drawn 1; use it below 48 px)
    mark = svg(240, 240, mark_group('cntxt1-hex'))
    small = svg(240, 240, mark_group('cntxt1-s-hex', small=True))
    write('mark.svg', mark); write('mark-small.svg', small)
    for s in (16, 24, 32): png(f'mark-{s}.png', small, s)
    for s in (48, 64, 128, 180, 256, 512, 1024): png(f'mark-{s}.png', mark, s)

    # Wordmark: cap height 100 units, 20 units of clear space
    for dark in (False, True):
        body, w, cap = wordmark(face, 100 / 0.7, dark)
        pad = 20; W, H = w + 2 * pad, cap + 2 * pad
        text = svg(round(W, 1), round(H, 1), f'<g transform="translate({pad} {pad + cap:.1f})">{body}</g>')
        sfx = '-on-dark' if dark else ''
        write(f'wordmark{sfx}.svg', text)
        png(f'wordmark{sfx}-600.png', text, 600); png(f'wordmark{sfx}-1200.png', text, 1200)

    # Horizontal lockup: the mark at 240, cap height 101 (0.42 of the mark), 44 units between
    def lockup(dark, bg=None):
        body, w, cap = wordmark(face, 101 / 0.7, dark)
        gap = 44; W = 240 + gap + w + 24
        base = 120 + cap / 2
        cid = 'cntxt1-lockup-hex' + ('-d' if dark else '')
        inner = mark_group(cid) + f'<g transform="translate({240 + gap} {base:.1f})">{body}</g>'
        return svg(round(W, 1), 240, inner, bg=bg), W, inner
    for dark in (False, True):
        text, W, _ = lockup(dark)
        sfx = '-on-dark' if dark else ''
        write(f'lockup-horizontal{sfx}.svg', text)
        png(f'lockup-horizontal{sfx}-800.png', text, 800); png(f'lockup-horizontal{sfx}-1600.png', text, 1600)

    # GitHub social preview, 1280 x 640, on cream: the lockup and the kit's one-line description
    _, W, inner = lockup(False)
    sc = 760 / W
    line, lw, _ = face.run('A personal knowledge base that an AI agent keeps for you.', 500, 34)
    lpath = '<path fill="' + P[700] + '" d="' + ''.join(d for c, d in line) + '"/>'
    social = svg(1280, 640, f'<g transform="translate({(1280 - 760) / 2:.1f} 180) scale({sc:.4f})">{inner}</g>'
                 f'<g transform="translate({(1280 - lw) / 2:.1f} 470)">{lpath}</g>'
                 f'<rect x="0" y="616" width="1280" height="24" fill="{P[500]}"/>', bg=CREAM)
    write('social-preview.svg', social); png('social-preview.png', social, 1280)
    print('wrote', sorted(os.listdir(OUT)), sorted(os.listdir(os.path.join(OUT, 'png'))))

if __name__ == '__main__':
    main()
