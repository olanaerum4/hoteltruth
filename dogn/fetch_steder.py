"""Fetch places for the "Norge på kartet" categories and write steder.json.

Categories: the largest tettsteder (SSB), the best-known mountains, the largest lakes
and the largest islands (Wikidata). Each place is projected onto the same map as
kart.json and tagged with the kommune it lies in.

Run: python3 fetch_steder.py   (responses are cached in .cache/, delete to refresh)
"""
import collections, json, math, os, re, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ROOT, '.cache')
YEAR = 2026
UA = {'User-Agent': 'dogn-build/1.0 (Norwegian geography quiz; yearly build)'}
SKIP = {'Kjeragbolten'}  # a boulder, not a mountain
N = {'tettsted': 60, 'fjell': 50, 'innsjo': 50, 'oy': 50}

# Same projection as build_map.py (Transverse Mercator 15E), fitted to Kommuner-M.topojson
MINX, MINY, S, Q = -576186.3410001667, -7939979.568033841, 0.0008394314028718009, 10
_a = 6378137.0; _f = 1 / 298.257223563; _e2 = _f * (2 - _f); _k0 = 0.9996; _lon0 = math.radians(15); _ep2 = _e2 / (1 - _e2)


def project(lon, lat):
    phi = math.radians(lat); lam = math.radians(lon) - _lon0
    Nn = _a / math.sqrt(1 - _e2 * math.sin(phi) ** 2)
    T = math.tan(phi) ** 2; C = _ep2 * math.cos(phi) ** 2; A = math.cos(phi) * lam
    M = _a * ((1 - _e2 / 4 - 3 * _e2 ** 2 / 64) * phi - (3 * _e2 / 8 + 3 * _e2 ** 2 / 32) * math.sin(2 * phi) + (15 * _e2 ** 2 / 256) * math.sin(4 * phi))
    x = _k0 * Nn * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T) * A ** 5 / 120)
    y = -_k0 * (M + Nn * math.tan(phi) * (A * A / 2 + (5 - T + 9 * C) * A ** 4 / 24))
    return round((x - MINX) * S * Q), round((y - MINY) * S * Q)


def cached(name, fn):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if os.path.exists(p):
        return json.load(open(p, encoding='utf-8'))
    v = fn()
    json.dump(v, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    return v


def http_json(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=dict(UA, **(headers or {})))
    return json.load(urllib.request.urlopen(req, timeout=180))


def sparql(q, tries=4):
    for i in range(tries):
        try:
            return http_json('https://query.wikidata.org/sparql', urllib.parse.urlencode({'query': q}).encode(),
                             {'Accept': 'application/sparql-results+json', 'Content-Type': 'application/x-www-form-urlencoded'})['results']['bindings']
        except Exception as e:  # timeouts come back as 5xx or as a cut-off JSON body
            print(f'  Wikidata-feil ({e.__class__.__name__}), prøver igjen …', flush=True)
            time.sleep(10 * (i + 1))
    sys.exit('Wikidata svarte ikke')


def ssb_tettsteder():
    q = {"query": [{"code": "TettSted", "selection": {"filter": "all", "values": ["*"]}},
                   {"code": "ContentsCode", "selection": {"filter": "item", "values": ["Bosatte"]}},
                   {"code": "Tid", "selection": {"filter": "item", "values": [str(YEAR)]}}],
         "response": {"format": "json-stat2"}}
    d = http_json('https://data.ssb.no/api/v0/no/table/04859', json.dumps(q).encode(), {'Content-Type': 'application/json'})
    cat = d['dimension']['TettSted']['category']
    return {code: [cat['label'][code], d['value'][i]] for code, i in cat['index'].items()}


LABELS = 'SERVICE wikibase:label { bd:serviceParam wikibase:language "nb,nn,en". }'
Q_TETT = f'''SELECT ?item ?code ?coord ?itemLabel WHERE {{ ?item wdt:P3992 ?code ; wdt:P625 ?coord . {LABELS} }}'''
def q_nature(cls, key, prop, min_links):
    """Lightweight query: nb label directly (no label service), Northern Sami label optional."""
    return f'''SELECT ?item ?itemLabel ?coord ?{key} ?links ?seLabel WHERE {{
  VALUES ?cls {{ {cls} }} ?item wdt:P31 ?cls ; wdt:P17 wd:Q20 ; {prop} ?{key} ; wikibase:sitelinks ?links .
  FILTER(?links >= {min_links}) ?item wdt:P625 ?coord ; rdfs:label ?itemLabel . FILTER(lang(?itemLabel) = "nb")
  OPTIONAL {{ ?item rdfs:label ?seLabel . FILTER(lang(?seLabel) = "se") }} }}'''


# psn: = values normalised to SI units (metres, square metres), so ha/km²/m² mix-ups disappear
Q_FJELL = q_nature('wd:Q8502 wd:Q207326', 'elev', 'p:P2044/psn:P2044/wikibase:quantityAmount', 5)
Q_INNSJO = q_nature('wd:Q23397 wd:Q131681', 'area', 'p:P2046/psn:P2046/wikibase:quantityAmount', 1).replace('?item wdt:P625', 'FILTER NOT EXISTS { ?item wdt:P17 wd:Q34 } ?item wdt:P625')
Q_OY = q_nature('wd:Q23442', 'area', 'p:P2046/psn:P2046/wikibase:quantityAmount', 1)


def lonlat(wkt):
    m = re.match(r'Point\(([-\d.eE]+) ([-\d.eE]+)\)', wkt)
    return (float(m.group(1)), float(m.group(2))) if m else None


def parse_rings(d):
    rings = []
    for sub in re.findall(r'M[^M]*', d):
        nums = [int(v) for v in re.findall(r'-?\d+', sub)]
        x, y = nums[0], nums[1]; pts = [(x, y)]
        for i in range(2, len(nums) - 1, 2):
            x += nums[i]; y += nums[i + 1]; pts.append((x, y))
        rings.append(pts)
    return rings


def inside(pt, ring):
    x, y = pt; c = False
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i - 1], ring[i]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def nb(n, d=0):
    return f"{n:,.{d}f}".replace(',', ' ').replace('.', ',')


def main():
    kart = json.load(open(os.path.join(ROOT, 'kart.json'), encoding='utf-8'))
    K = kart['kommuner']
    SAMI = {"Hábmer", "Raarvihke", "Unjárga", "Rosse", "Loabák", "Aarborte", "Snåase", "Kárášjohka", "Gáivuotna", "Deatnu", "Guovdageaidnu", "Dielddanuorri"}
    for k in K:
        k['name'] = next((n for n in k['navn'] if n not in SAMI), k['navn'][0])
        k['rings'] = parse_rings(k['d'])
    FYLKER = {"03": "Oslo", "31": "Østfold", "32": "Akershus", "33": "Buskerud", "34": "Innlandet", "39": "Vestfold", "40": "Telemark", "42": "Agder", "11": "Rogaland",
              "46": "Vestland", "15": "Møre og Romsdal", "50": "Trøndelag", "18": "Nordland", "55": "Troms", "56": "Finnmark"}

    def kommune_at(p):
        for k in K:
            b = k['b']
            if b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3] and sum(inside(p, r) for r in k['rings']) % 2:
                return k
        return None

    def nearest(p):
        return min(K, key=lambda k: (k['c'][0] - p[0]) ** 2 + (k['c'][1] - p[1]) ** 2)

    out = {}

    # ---- tettsteder: SSB population, Wikidata coordinates ----
    ssb = cached(f'ssb-tettsteder-{YEAR}.json', ssb_tettsteder)
    wt = cached('wikidata-tettsteder.json', lambda: sparql(Q_TETT))
    coord = {}
    for b in wt:
        c = lonlat(b['coord']['value'])
        if c:
            coord.setdefault(b['code']['value'].zfill(4), c)
    rows = sorted(((code, n, p) for code, (n, p) in ssb.items() if p and code not in ('9999',) and not code.startswith('9')), key=lambda r: -r[2])
    tett = []
    for code, name, pop in rows:
        c = coord.get(code)
        if not c:
            # fall back to the kommune of the same name
            k = next((k for k in K if name.split('/')[0] in k['navn']), None)
            if not k:
                print('  hopper over tettsted uten posisjon:', name)
                continue
            p = tuple(k['c'])
        else:
            p = project(*c)
        k = kommune_at(p) or nearest(p)
        parts = [x.strip() for x in name.split('/')]
        tett.append({'id': 't' + code, 'n': [name] + (parts if len(parts) > 1 else []), 'p': list(p), 'v': pop,
                     's': f"{nb(pop)} innbyggere · {FYLKER[k['nr'][:2]]}", 'k': k['nr']})
        if len(tett) >= N['tettsted']:
            break
    out['tettsted'] = tett

    def from_wd(rows, key, fmt, n, rank, limit=1e9):
        seen, res = set(), []
        for b in sorted(rows, key=rank):
            name = b['itemLabel']['value']
            if re.fullmatch(r'Q\d+', name) or name.lower() in seen or name in SKIP:
                continue
            c = lonlat(b['coord']['value'])
            if not c or not (4 <= c[0] <= 32 and 57.8 <= c[1] <= 71.3):
                continue
            p = project(*c)
            k = kommune_at(p)
            if not k:
                continue  # outside the mainland map (or in the sea at map resolution)
            seen.add(name.lower())
            names = [name]
            se = b.get('seLabel', {}).get('value')
            if se and se != name:
                names.append(se)
            v = float(b[key]['value']) / (1e6 if key == 'area' else 1)
            if key == 'area' and v > limit:
                continue  # obviously wrong value in Wikidata
            res.append({'id': key[0] + b['item']['value'].rsplit('Q', 1)[1], 'n': names, 'p': list(p), 'v': round(v, 1),
                        's': fmt(v, k), 'k': k['nr']})
            if len(res) >= n:
                break
        return res

    fj = cached('wikidata-fjell.json', lambda: sparql(Q_FJELL))
    out['fjell'] = from_wd(fj, 'elev', lambda v, k: f"{nb(v)} moh. · {k['name']}", N['fjell'], lambda b: -int(b['links']['value']))
    ins = cached('wikidata-innsjoer.json', lambda: sparql(Q_INNSJO))
    out['innsjo'] = from_wd(ins, 'area', lambda v, k: f"{nb(v, 1 if v < 10 else 0)} km² · {k['name']}", N['innsjo'], lambda b: -float(b['area']['value']), limit=370)
    oy = cached('wikidata-oyer.json', lambda: sparql(Q_OY))
    out['oy'] = from_wd(oy, 'area', lambda v, k: f"{nb(v, 1 if v < 10 else 0)} km² · {k['name']}", N['oy'], lambda b: -float(b['area']['value']), limit=2300)

    # a Sami name used by more than one place in a list is ambiguous (or wrong): drop it
    for lst in out.values():
        cnt = collections.Counter(n for x in lst for n in x['n'][1:])
        for x in lst:
            x['n'] = [x['n'][0]] + [n for n in x['n'][1:] if cnt[n] == 1]
    meta = {'aar': YEAR, 'kilder': f'SSB tabell 04859 (bosatte i tettsteder 1. januar {YEAR}), Wikidata (CC0)'}
    with open(os.path.join(ROOT, 'steder.json'), 'w', encoding='utf-8') as fh:
        json.dump({'_': meta, **out}, fh, ensure_ascii=False, separators=(',', ':'))
    for k, v in out.items():
        print(f'{k}: {len(v)}  ', ', '.join(x["n"][0] for x in v[:12]), '…')
    print('Skrev steder.json,', os.path.getsize(os.path.join(ROOT, 'steder.json')) // 1024, 'KB')


if __name__ == '__main__':
    main()
