"""Convert Kartverket kommune TopoJSON into a compact SVG-ready JSON for the Døgn game."""
import json, math, sys

src, out = sys.argv[1], sys.argv[2]
t = json.load(open(src))
geoms = t['objects']['Kommuner']['geometries']

# Transverse Mercator, central meridian 15E (like UTM33, the Norwegian standard map look)
a = 6378137.0; f = 1 / 298.257223563; e2 = f * (2 - f); k0 = 0.9996; lon0 = math.radians(15)
ep2 = e2 / (1 - e2)
def tm(lon, lat):
    phi = math.radians(lat); lam = math.radians(lon) - lon0
    N = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    T = math.tan(phi) ** 2; C = ep2 * math.cos(phi) ** 2; A = math.cos(phi) * lam
    M = a * ((1 - e2/4 - 3*e2**2/64) * phi - (3*e2/8 + 3*e2**2/32) * math.sin(2*phi) + (15*e2**2/256) * math.sin(4*phi))
    x = k0 * N * (A + (1 - T + C) * A**3 / 6 + (5 - 18*T + T*T) * A**5 / 120)
    y = k0 * (M + N * math.tan(phi) * (A*A/2 + (5 - T + 9*C) * A**4 / 24))
    return x, -y

arcs = [[tm(*p) for p in arc] for arc in t['arcs']]
arcs_m = arcs  # projected metres, full resolution (for areas)
xs = [p[0] for arc in arcs for p in arc]; ys = [p[1] for arc in arcs for p in arc]
minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
W = 1000.0
s = W / (maxx - minx)
H = (maxy - miny) * s
Q = 10  # integer units per viewBox unit -> viewBox 0..10000
def P(p): return ((p[0] - minx) * s * Q, (p[1] - miny) * s * Q)
arcs = [[P(p) for p in arc] for arc in arcs]

def dp(pts, tol):
    if len(pts) < 3: return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (x1, y1), (x2, y2) = pts[i], pts[j]
        dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy) or 1e-9
        best, bi = -1, -1
        for k in range(i + 1, j):
            x, y = pts[k]
            d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / L if (dx or dy) else math.hypot(x - x1, y - y1)
            if d > best: best, bi = d, k
        if best > tol:
            keep[bi] = True; stack += [(i, bi), (bi, j)]
    return [p for p, k in zip(pts, keep) if k]

TOL = float(sys.argv[3]) if len(sys.argv) > 3 else 6
arcs = [[(round(x), round(y)) for x, y in dp(arc, TOL)] for arc in arcs]

def arc_pts(i):
    return arcs[i] if i >= 0 else arcs[~i][::-1]

def ring_pts(ring):
    pts = []
    for i in ring:
        a_ = arc_pts(i)
        pts += a_ if not pts else a_[1:]
    return pts

def area(pts):
    return 0.5 * sum(pts[k][0] * pts[k+1][1] - pts[k+1][0] * pts[k][1] for k in range(len(pts) - 1))

def path(pts):
    # absolute first point, then relative integer deltas; close
    out = [f"M{pts[0][0]} {pts[0][1]}l"]
    d = []
    for k in range(1, len(pts) - 1):
        dx = pts[k][0] - pts[k-1][0]; dy = pts[k][1] - pts[k-1][1]
        if dx or dy: d.append(f"{dx} {dy}")
    return out[0] + " ".join(d) + "z"

def ring_m(ring):
    pts = []
    for i in ring:
        a_ = arcs_m[i] if i >= 0 else arcs_m[~i][::-1]
        pts += a_ if not pts else a_[1:]
    return pts

MIN_AREA = 2500  # in (Q units)^2 => 25 sq viewBox units; drop tiny islets
arc_use = {}
kommuner = []
for g in geoms:
    pr = g['properties']
    polys = g['arcs'] if g['type'] == 'MultiPolygon' else [g['arcs']]
    rings = []
    for poly in polys:
        for ri, ring in enumerate(poly):
            pts = ring_pts(ring)
            rings.append((abs(area(pts)), ri == 0, pts, ring))
    biggest = max(r[0] for r in rings)
    d = []; cx = cy = wsum = 0; bx = [1e9, 1e9, -1e9, -1e9]
    for ar, outer, pts, ring in rings:
        for i in ring:
            arc_use.setdefault(i if i >= 0 else ~i, []).append(pr['kommunenummer'])
        if ar < MIN_AREA and ar != biggest: continue
        if len(pts) < 4: continue
        d.append(path(pts))
        if outer:
            for x, y in pts:
                bx = [min(bx[0], x), min(bx[1], y), max(bx[2], x), max(bx[3], y)]
            # polygon centroid
            A = area(pts)
            if A:
                sx = sum((pts[k][0] + pts[k+1][0]) * (pts[k][0]*pts[k+1][1] - pts[k+1][0]*pts[k][1]) for k in range(len(pts)-1)) / (6*A)
                sy = sum((pts[k][1] + pts[k+1][1]) * (pts[k][0]*pts[k+1][1] - pts[k+1][0]*pts[k][1]) for k in range(len(pts)-1)) / (6*A)
                w = abs(A); cx += sx * w; cy += sy * w; wsum += w
    # label anchor: centroid of largest outer ring if it falls inside, else weighted
    km2 = 0
    for poly in polys:
        for ri, ring in enumerate(poly):
            ar = abs(area(ring_m(ring))) / 1e6
            km2 += ar if ri == 0 else -ar
    names = [n.strip() for n in pr['kommunenavn'].split(' - ')]
    kommuner.append({'nr': pr['kommunenummer'], 'navn': names, 'd': ''.join(d),
                     'a': round(km2), 'c': [round(cx / wsum), round(cy / wsum)] if wsum else [round((bx[0]+bx[2])/2), round((bx[1]+bx[3])/2)], 'b': [round(v) for v in bx]})

# meshes: coast (arc used once), fylke borders, kommune borders
coast, fyl, kom = [], [], []
for i, users in arc_use.items():
    pts = arcs[i]
    if len(pts) < 2: continue
    seg = f"M{pts[0][0]} {pts[0][1]}l" + " ".join(f"{pts[k][0]-pts[k-1][0]} {pts[k][1]-pts[k-1][1]}" for k in range(1, len(pts)))
    u = set(users)
    if len(u) == 1 and len(users) == 1: coast.append(seg)
    elif len({x[:2] for x in u}) > 1: fyl.append(seg)
    elif len(u) > 1: kom.append(seg)

by = {k['nr']: k for k in kommuner}
for k in kommuner: k['nb'] = set()
for i, users in arc_use.items():
    u = sorted(set(users))
    for x in u:
        for y in u:
            if x != y: by[x]['nb'].add(y)
for k in kommuner: k['nb'] = sorted(k['nb'])
data = {'w': round(W * Q), 'h': round(H * Q), 'kommuner': kommuner,
        'mesh': {'fylke': ''.join(fyl), 'kommune': ''.join(kom)},
        'kilde': 'Kartverket (CC BY 4.0) via robhop/fylker-og-kommuner'}
json.dump(data, open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
print('size', len(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()), 'viewBox', data['w'], data['h'], 'kommuner', len(kommuner))
