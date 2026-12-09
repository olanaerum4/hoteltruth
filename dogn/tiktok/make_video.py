"""Test video for @tallenesnorge: «Kan du alle kommunene i <dagens fylke>?» -> døgn.no (link i bio)."""
import json, re, subprocess, sys, math, os
from PIL import Image, ImageDraw, ImageFont

# Usage: python3 make_video.py 40 Telemark "8. desember" [--stills]   -> out/dogn-telemark.mp4 + cover.png
HERE = os.path.dirname(os.path.abspath(__file__))
DOGN = os.path.dirname(HERE)                       # kart.json and fakta.json live in dogn/
FONT = os.path.join(HERE, 'fonts')                 # Archivo static instances (SIL OFL, see fonts/OFL.txt)
OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)
FID, FNAME, DATO = sys.argv[1], sys.argv[2], sys.argv[3]   # fylkesnummer, fylkesnavn, dato-tekst
W, H, FPS, DUR = 1080, 1920, 30, 16.0

C = dict(bg='#e4f1fd', land='#ffffff', edge='#bdd9f3', gold='#ffd23f', hot='#ffab00', ink='#0d2643',
         blue='#1d62b5', muted='#4d6683', navy='#0d2643', btn_ink='#3a2a00')
f = lambda name, size: ImageFont.truetype(os.path.join(FONT, name + '.ttf'), size)

K = [k for k in json.load(open(f'{DOGN}/kart.json'))['kommuner'] if k['nr'].startswith(FID)]
FK = json.load(open(f'{DOGN}/fakta.json'))
N = len(K)

def parts(d):
    out = []
    for seg in re.findall(r'M[^M]+', d):
        nums = list(map(float, re.findall(r'-?\d+\.?\d*', seg)))
        x, y = nums[0], nums[1]; pts = [(x, y)]
        for i in range(2, len(nums) - 1, 2):
            x += nums[i]; y += nums[i + 1]; pts.append((x, y))
        out.append(pts)
    return out

for k in K: k['poly'] = parts(k['d']); k['name'] = k['navn'][0]; k['p'] = FK[k['nr']]['p']; k['pt'] = int(k['pt'])

# Which kommuner get revealed: the two biggest, then three rare 4-5 point ones spread over the map
byp = sorted(K, key=lambda k: -k['p'])
rare = [k for k in sorted(K, key=lambda k: (-k['pt'], k['p'])) if k not in byp[:2]]
pick = byp[:2]
for k in rare:
    if len(pick) == 5: break
    if all(math.dist(k['c'], q['c']) > 450 for q in pick): pick.append(k)
for k in rare:
    if len(pick) < 5 and k not in pick: pick.append(k)
REVEAL = [(1.2 + i * 1.45, k) for i, k in enumerate(pick)]

# Map placement (supersampled 2x for smooth edges)
SS = 2
x0 = min(k['b'][0] for k in K); y0 = min(k['b'][1] for k in K); x1 = max(k['b'][2] for k in K); y1 = max(k['b'][3] for k in K)
BOX = (60, 470, 1020, 1300)
s = min((BOX[2] - BOX[0]) / (x1 - x0), (BOX[3] - BOX[1]) / (y1 - y0))
ox = BOX[0] + ((BOX[2] - BOX[0]) - (x1 - x0) * s) / 2; oy = BOX[1] + ((BOX[3] - BOX[1]) - (y1 - y0) * s) / 2
T = lambda p: (ox + (p[0] - x0) * s, oy + (p[1] - y0) * s)

_d = ImageDraw.Draw(Image.new('RGB', (1, 1))); LABELS = {}; _boxes = []
for _, k in REVEAL:
    tw = _d.textlength(k['name'], font=f('cond800', 46)); cx, cy = T(k['c'])
    lx = min(max(cx - tw / 2, 70), 940 - tw); ly = cy - 30
    for dy in (0, 64, -64, 128, -128, 192):
        bx = (lx - 14, ly + dy - 8, lx + tw + 14, ly + dy + 54)
        if all(bx[2] < o[0] or bx[0] > o[2] or bx[3] < o[1] or bx[1] > o[3] for o in _boxes): ly += dy; break
    _boxes.append((lx - 14, ly - 8, lx + tw + 14, ly + 54)); LABELS[k['nr']] = (lx, ly, tw)
ease = lambda t: 0 if t <= 0 else 1 if t >= 1 else t * t * (3 - 2 * t)
def back(t):  # overshoot pop
    if t <= 0: return 0
    if t >= 1: return 1
    c = 1.7; t -= 1; return 1 + (c + 1) * t ** 3 + c * t ** 2
def mix(a, b, t):
    a = tuple(int(a[i:i + 2], 16) for i in (1, 3, 5)); b = tuple(int(b[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))

def fit(draw, text, font_name, size, maxw, minsize=40, maxlines=2):
    """Wrap words and shrink until every line fits maxw."""
    while size >= minsize:
        fn = f(font_name, size); lines, cur = [], ''
        for w in text.split():
            t = (cur + ' ' + w).strip()
            if draw.textlength(t, font=fn) <= maxw: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
        if all(draw.textlength(l, font=fn) <= maxw for l in lines) and len(lines) <= maxlines: return fn, lines
        size -= 4
    return f(font_name, minsize), [text]

def map_layer(t):
    im = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    found = [(t0, k) for t0, k in REVEAL if t >= t0]
    # gentle "your turn" pulse on the rest after the reveals
    pulse = 0.5 + 0.5 * math.sin((t - 8.6) * 5) if 8.6 < t < 11 else 0
    for k in K:
        hit = next((t0 for t0, q in found if q is k), None)
        if hit is not None:
            a = ease((t - hit) / 0.35); col = mix(C['hot'], C['gold'], ease((t - hit - 0.3) / 0.6)) if a >= 1 else mix(C['land'], C['hot'], a)
        else:
            col = mix(C['land'], '#fff4c7', pulse * 0.9)
        for poly in k['poly']:
            d.polygon([(x * SS, y * SS) for x, y in map(T, poly)], fill=col, outline=mix(C['edge'], C['blue'], 0.15), width=SS * 2)
    return im.resize((W, H), Image.LANCZOS)

def frame(i):
    t = i / FPS
    im = Image.new('RGB', (W, H), C['bg']); d = ImageDraw.Draw(im)
    cta = ease((t - 11.2) / 0.6)   # CTA card slides up from 11.2 s

    # header: kicker + hook (visible from frame 0 so it works as the cover)
    d.text((80, 236), f'DØGNETS UTFORDRING · {DATO.upper()}', font=f('reg800', 34), fill=C['blue'])
    fn, lines = fit(d, f'Kan du alle {N} kommunene i {FNAME}?', 'cond900', 128, 860)
    y = 290
    for l in lines: d.text((80, y), l, font=fn, fill=C['ink']); y += fn.size * 1.0

    # map
    m = map_layer(t)
    im.paste(m, (0, 0), m); d = ImageDraw.Draw(im)

    # labels + "+N p" for revealed kommuner (positions fixed in LABELS so they never overlap)
    for t0, k in REVEAL:
        a = back((t - t0) / 0.45)
        if a <= 0 or cta >= 1: continue
        lx, ly, tw = LABELS[k['nr']]; fn = f('cond800', max(1, int(46 * min(a, 1.1))))
        d.rounded_rectangle((lx - 12, ly - 6, lx + tw + 12, ly + 52), 12, fill=(255, 255, 255))
        d.text((lx, ly), k['name'], font=fn, fill=C['ink'])

    # counter + points
    n = sum(1 for t0, _ in REVEAL if t >= t0); p = sum(k['pt'] for t0, k in REVEAL if t >= t0)
    d.text((80, 1350), f'{n}', font=f('cond900', 120), fill=C['ink'])
    nw = d.textlength(f'{n}', font=f('cond900', 120))
    d.text((80 + nw + 6, 1394), f'/{N}', font=f('cond800', 64), fill=C['muted'])
    pts = f'{p} poeng'; pw = d.textlength(pts, font=f('cond900', 56))
    d.rounded_rectangle((940 - pw - 36, 1380, 940, 1452), 36, fill=C['gold'])
    d.text((940 - pw - 18, 1384), pts, font=f('cond900', 56), fill=C['btn_ink'])
    for t0, k in REVEAL:  # «+N p» pops up above the points pill
        g = (t - t0) / 1.0
        if 0 < g < 1 and cta < 1:
            pf = f('cond900', 60); tag = f'+{k["pt"]} p'; tw2 = d.textlength(tag, font=pf)
            d.text((940 - tw2 - 10, 1300 - 50 * ease(g)), tag, font=pf, fill=mix(C['hot'], C['bg'], max(0, g - 0.55) / 0.45))

    # «Klarer du resten?» overlay after the reveals
    r = ease((t - 8.4) / 0.4) * (1 - cta)
    if r > 0:
        txt = f'Klarer du de {N - len(REVEAL)} andre?'; fn = f('cond900', 92); tw = d.textlength(txt, font=fn)
        bx = (W - tw) / 2 - 30; by = 900 + 30 * (1 - r)
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
        od.rounded_rectangle((bx, by, bx + tw + 60, by + 130), 28, fill=(13, 38, 67, int(235 * r)))
        od.text((bx + 30, by + 14), txt, font=fn, fill=(255, 255, 255, int(255 * r)))
        im.paste(ov, (0, 0), ov); d = ImageDraw.Draw(im)

    # watermark (hidden under the CTA)
    if cta < 1: d.text((80, 1474), 'døgn.no', font=f('reg800', 34), fill=mix(C['blue'], C['bg'], cta))

    # CTA card
    if cta > 0:
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
        top = 560 + 900 * (1 - cta)
        od.rectangle((0, 0, W, H), fill=(228, 241, 253, int(150 * cta)))
        od.rounded_rectangle((60, top, 1020, top + 900), 48, fill=C['navy'])
        tf = f('cond900', 84); lines = ['Spill med', 'vennene dine']
        for j, l in enumerate(lines): od.text((110, top + 70 + j * 92), l, font=tf, fill='#ffffff')
        big = f('cond900', 190); od.text((104, top + 290), 'døgn.no', font=big, fill=C['gold'])
        # button «Link i bio» with an up arrow that bobs
        bob = 10 * math.sin(t * 6) if cta >= 1 else 0
        bf = f('cond900', 70); label = 'Link i bio'; bw = od.textlength(label, font=bf)
        bx0, by0 = 110, top + 560
        od.rounded_rectangle((bx0, by0, bx0 + bw + 160, by0 + 120), 60, fill=C['gold'])
        od.text((bx0 + 44, by0 + 18), label, font=bf, fill=C['btn_ink'])
        ax = bx0 + bw + 90; ay = by0 + 60 + bob
        od.polygon([(ax, ay - 34), (ax - 26, ay - 2), (ax + 26, ay - 2)], fill=C['btn_ink'])
        od.rectangle((ax - 9, ay - 4, ax + 9, ay + 30), fill=C['btn_ink'])
        sf = f('reg800', 46)
        od.text((110, top + 730), '100 % gratis · ingen reklame', font=sf, fill='#ffffff')
        im.paste(ov, (0, 0), ov)
    return im

if __name__ == '__main__':
    mp4 = os.path.join(OUT, f'dogn-{FNAME.lower()}.mp4')
    frame(0).save(os.path.join(OUT, 'cover.png'))
    for ts in (0, 3.2, 7.5, 9.4, 13.5):
        frame(int(ts * FPS)).save(os.path.join(OUT, f'still_{ts:04.1f}.png'))
    if '--stills' in sys.argv: sys.exit()
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', mp4], stdin=subprocess.PIPE)
    for i in range(int(DUR * FPS)):
        p.stdin.write(frame(i).tobytes())
    p.stdin.close(); p.wait()
    print('ok', mp4, [k['name'] for _, k in REVEAL])
