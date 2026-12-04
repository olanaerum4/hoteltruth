"""Fetch open facts about every kommune and write fakta.json for the kommune pages.

Sources (all open):
- SSB statbank table 11342: population and area per 1 January (NLOD)
- Wikidata: administrative centre, highest point, founding year, website, twin towns, images (CC0)
- Wikimedia Commons: image URLs, photographer and licence for each photo and coat of arms
- Norwegian Wikipedia: the intro paragraph of each kommune article (CC BY-SA 4.0)

The fun facts are computed from those numbers and the map (kart.json), so every
claim can be traced back to a source. Run once a year, after SSB publishes new
population figures:  python3 fetch_facts.py [--year 2026]

Wikimedia rate-limits shared IPs hard, so responses are cached in .cache/ and the
script waits as long as the API asks. A full run from an empty cache takes about
half an hour; later runs reuse the cache.
"""
import collections, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ROOT, '.cache')
YEAR = int(sys.argv[sys.argv.index('--year') + 1]) if '--year' in sys.argv else 2026
UA = {'User-Agent': 'dogn-build/1.0 (Norwegian geography quiz; yearly build)'}
FYLKER = {"03": "Oslo", "31": "Østfold", "32": "Akershus", "33": "Buskerud", "34": "Innlandet", "39": "Vestfold",
          "40": "Telemark", "42": "Agder", "11": "Rogaland", "46": "Vestland", "15": "Møre og Romsdal",
          "50": "Trøndelag", "18": "Nordland", "55": "Troms", "56": "Finnmark"}
SAMI_FIRST = {"Hábmer", "Raarvihke", "Unjárga", "Rosse", "Loabák", "Aarborte", "Snåase", "Kárášjohka",
              "Gáivuotna", "Deatnu", "Guovdageaidnu", "Dielddanuorri"}
# Well-known places to compare areas with (km²)
PLACES = [("Gibraltar", 6.8), ("Manhattan", 59), ("San Marino", 61), ("Liechtenstein", 160), ("Malta", 316),
          ("Andorra", 468), ("Bornholm", 588), ("Singapore", 734), ("Hongkong", 1114), ("Gran Canaria", 1560),
          ("Tenerife", 2034), ("Luxembourg", 2586), ("Mallorca", 3640), ("Kreta", 8336), ("Kypros", 9251)]
PLACES_BIG = PLACES + [("Jamaica", 10991), ("Montenegro", 13812), ("Slovenia", 20271), ("Wales", 20779),
                       ("Belgia", 30689), ("Sveits", 41285), ("Nederland", 41850), ("Danmark", 42933)]
FOTBALLBANE = 105 * 68  # m²


def cached(name, fn):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if os.path.exists(p):
        return json.load(open(p, encoding='utf-8'))
    v = fn()
    json.dump(v, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    return v


def http_json(url, data=None, headers=None, tries=40):
    h = dict(UA, **(headers or {}))
    for _ in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=120))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise
            wait = int(e.headers.get('retry-after') or 20) + 2
            print(f'  venter {wait} s ({e.code})', flush=True)
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError) as e:
            print('  nettverksfeil, prøver igjen:', e, flush=True)
            time.sleep(10)
    sys.exit('Ga opp: ' + url)


def sparql(q):
    return http_json('https://query.wikidata.org/sparql', urllib.parse.urlencode({'query': q}).encode(),
                     {'Accept': 'application/sparql-results+json', 'Content-Type': 'application/x-www-form-urlencoded'})['results']['bindings']


Q_MAIN = '''SELECT ?item ?nr ?article ?coa ?img ?centerLabel ?inception ?hpLabel ?hpElev ?web WHERE {
  ?item p:P2504 ?st . ?st ps:P2504 ?nr . FILTER NOT EXISTS { ?st pq:P582 ?end }
  ?item wdt:P31 wd:Q755707 .
  OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://no.wikipedia.org/> }
  OPTIONAL { ?item wdt:P94 ?coa } OPTIONAL { ?item wdt:P18 ?img } OPTIONAL { ?item wdt:P36 ?center }
  OPTIONAL { ?item wdt:P571 ?inception } OPTIONAL { ?item wdt:P610 ?hp . OPTIONAL { ?hp wdt:P2044 ?hpElev } }
  OPTIONAL { ?item wdt:P856 ?web }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "nb,nn,no,se,en". } }'''
Q_FYLKE = '''SELECT ?item ?itemLabel ?article ?coa ?img ?centerLabel ?hpLabel ?hpElev WHERE {
  ?item wdt:P31 wd:Q192299 . FILTER NOT EXISTS { ?item wdt:P576 ?d }
  OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://no.wikipedia.org/> }
  OPTIONAL { ?item wdt:P94 ?coa } OPTIONAL { ?item wdt:P18 ?img } OPTIONAL { ?item wdt:P36 ?center }
  OPTIONAL { ?item wdt:P610 ?hp . OPTIONAL { ?hp wdt:P2044 ?hpElev } }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "nb,nn,en". } }'''
Q_TWIN = '''SELECT ?nr ?twinLabel ?cLabel WHERE {
  ?item p:P2504 ?st . ?st ps:P2504 ?nr . FILTER NOT EXISTS { ?st pq:P582 ?end }
  ?item wdt:P31 wd:Q755707 . ?item wdt:P190 ?twin . OPTIONAL { ?twin wdt:P17 ?c }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "nb,nn,en". } }'''


def ssb(nrs):
    years = sorted({YEAR, YEAR - 2, 2020})
    q = {"query": [{"code": "Region", "selection": {"filter": "item", "values": nrs + ["0"]}},
                   {"code": "ContentsCode", "selection": {"filter": "item", "values": ["Folkemengde", "ArealKm2", "LandArealKm2"]}},
                   {"code": "Tid", "selection": {"filter": "item", "values": [str(y) for y in years]}}],
         "response": {"format": "json-stat2"}}
    d = http_json('https://data.ssb.no/api/v0/no/table/11342', json.dumps(q).encode(), {'Content-Type': 'application/json'})
    reg, cc, tt = (d['dimension'][k]['category']['index'] for k in ('Region', 'ContentsCode', 'Tid'))
    _, C, T = d['size']
    return {r: {f'{c}{t}': d['value'][(i * C + j) * T + k] for c, j in cc.items() for t, k in tt.items()} for r, i in reg.items()}


def wm_batches(host, items, size, params, key):
    """Query a MediaWiki API in batches, merging into a cache file so interrupted runs can resume."""
    p = os.path.join(CACHE, key)
    out = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    todo = [t for t in items if t not in out or out[t].get('missing') or (key.startswith('wiki') and not out[t].get('extract'))]
    for i in range(0, len(todo), size):
        chunk = todo[i:i + size]
        r = http_json(f'https://{host}/w/api.php?' + urllib.parse.urlencode(dict(params, titles='|'.join(chunk))))
        q = r.get('query', {})
        back = {n['to']: n['from'] for n in q.get('normalized', [])}
        for r_ in q.get('redirects', []):
            back[r_['to']] = back.get(r_['from'], r_['from'])
        for pg in q.get('pages', []):
            out[back.get(pg['title'], pg['title'])] = pg
        json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
        print(f'  {key}: {len(out)}/{len(items)}', flush=True)
        time.sleep(3)
    return out


def file_name(uri):
    return urllib.parse.unquote(uri.rsplit('/Special:FilePath/', 1)[1])


def strip_html(s):
    s = re.sub(r'<[^>]+>', '', s or '')
    s = s.replace('&amp;', '&').replace('&quot;', '"').replace('&#39;', "'").replace('&nbsp;', ' ')
    return re.sub(r'\s+', ' ', s).strip()


def trim_intro(x, limit=620):
    x = re.sub(r'\s*\([^()]*\)', '', x or '')  # drop pronunciation and parentheticals
    x = re.sub(r'\s+([,.])', r'\1', x)
    x = re.sub(r'[ \t]{2,}', ' ', x)
    paras = [p.strip() for p in x.split('\n') if p.strip()]
    if not paras:
        return ''
    text = paras[0]
    for p in paras[1:]:
        if len(text) + len(p) + 1 > limit:
            break
        text += '\n' + p
    if len(text) > limit:
        sents = re.split(r'(?<=[.!?])\s+(?=[A-ZÆØÅ])', text)
        text = ''
        for s in sents:
            if text and len(text) + len(s) > limit:
                break
            text += (' ' if text else '') + s
    return text.strip()


def nb(n, d=0):
    s = f"{n:,.{d}f}".replace(',', ' ').replace('.', ',')
    return s


def round_sig(x, sig=2):
    if x < 10:
        return round(x)
    return int(round(x, -int(math.floor(math.log10(x))) + sig - 1))


def main():
    kart = json.load(open(os.path.join(ROOT, 'kart.json'), encoding='utf-8'))
    K = {k['nr']: k for k in kart['kommuner']}
    nrs = sorted(K)
    name = {nr: next((n for n in k['navn'] if n not in SAMI_FIRST), k['navn'][0]) for nr, k in K.items()}

    print('SSB …', flush=True)
    S = cached(f'ssb-{YEAR}.json', lambda: ssb(nrs))
    print('Wikidata …', flush=True)
    W = cached('wikidata.json', lambda: sparql(Q_MAIN))
    T = cached('wikidata-twins.json', lambda: sparql(Q_TWIN))

    wd = collections.defaultdict(lambda: collections.defaultdict(list))
    for b in W:
        nr = b['nr']['value']
        for k, v in b.items():
            if v['value'] not in wd[nr][k]:
                wd[nr][k].append(v['value'])
    twins = collections.defaultdict(list)
    for b in T:
        t = b['twinLabel']['value']
        c = b.get('cLabel', {}).get('value')
        if re.fullmatch(r'Q\d+', t):
            continue
        lab = f'{t} ({c})' if c and not re.fullmatch(r'Q\d+', c) and c != t else t
        if lab not in twins[b['nr']['value']]:
            twins[b['nr']['value']].append(lab)

    files = sorted({file_name(u) for nr in nrs for k in ('coa', 'img') for u in wd[nr].get(k, [])[:1]})
    print('Commons …', flush=True)
    CM = wm_batches('commons.wikimedia.org', ['File:' + f for f in files], 50,
                    {'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'imageinfo', 'iiprop': 'url|extmetadata',
                     'iiurlwidth': '960', 'iiextmetadatafilter': 'LicenseShortName|Artist|LicenseUrl'}, 'commons.json')
    titles = sorted({urllib.parse.unquote(wd[nr]['article'][0].rsplit('/wiki/', 1)[1]).replace('_', ' ') for nr in nrs if wd[nr].get('article')})
    print('Wikipedia …', flush=True)
    WP = wm_batches('no.wikipedia.org', titles, 20,
                    {'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'extracts', 'exintro': '1',
                     'explaintext': '1', 'exlimit': '20', 'redirects': '1'}, 'wikipedia.json')

    # ---- numbers ----
    P = S['0'][f'Folkemengde{YEAR}']
    LA = S['0'][f'LandArealKm2{YEAR}']
    pop = {nr: S[nr][f'Folkemengde{YEAR}'] for nr in nrs}
    area = {nr: S[nr][f'ArealKm2{YEAR}'] for nr in nrs}
    land = {nr: S[nr][f'LandArealKm2{YEAR}'] for nr in nrs}
    rank = lambda d: {nr: i + 1 for i, nr in enumerate(sorted(nrs, key=lambda x: -d[x]))}
    rp, ra = rank(pop), rank(area)
    dens = {nr: pop[nr] / max(land[nr], 1) for nr in nrs}
    rd = rank(dens)

    # population share living further north (by map centroid; y grows southwards)
    order = sorted(nrs, key=lambda nr: K[nr]['c'][1])
    north_of, acc = {}, 0
    for nr in order:
        north_of[nr] = acc
        acc += pop[nr]

    # steps to Oslo over land borders
    dist = {'0301': 0}
    queue = collections.deque(['0301'])
    while queue:
        a = queue.popleft()
        for b in K[a]['nb']:
            if b not in dist:
                dist[b] = dist[a] + 1
                queue.append(b)

    by_f = collections.defaultdict(list)
    for nr in nrs:
        by_f[nr[:2]].append(nr)
    max_nb = {f: max(len(K[x]['nb']) for x in kids) for f, kids in by_f.items()}

    def credit(f):
        pg = CM.get('File:' + f)
        ii = (pg or {}).get('imageinfo')
        if not ii:
            return None
        ii, m = ii[0], ii[0].get('extmetadata', {})
        return {'u': (ii.get('thumburl') or ii['url']).split('?')[0], 'o': ii['url'].split('?')[0], 'w': ii.get('thumbwidth'), 'h': ii.get('thumbheight'),
                'src': ii.get('descriptionurl'), 'by': strip_html(m.get('Artist', {}).get('value'))[:80] or None,
                'lic': strip_html(m.get('LicenseShortName', {}).get('value')) or None}

    out = {}
    for nr in nrs:
        n, k, w = name[nr], K[nr], wd[nr]
        f = {}
        f['p'], f['ar'], f['la'] = pop[nr], area[nr], land[nr]
        f['rp'], f['ra'], f['rd'] = rp[nr], ra[nr], rd[nr]
        base_year = 2020 if S[nr].get('Folkemengde2020') else YEAR - 2
        p0 = S[nr][f'Folkemengde{base_year}']
        if p0:
            f['p0'] = [base_year, p0]
        sen = [c for c in w.get('centerLabel', []) if not re.fullmatch(r'Q\d+', c)]
        if nr == '0301':
            sen = []
        if sen:
            f['sen'] = sen[0]
        hp = [h for h in w.get('hpLabel', []) if not re.fullmatch(r'Q\d+', h)]
        if hp:
            el = [float(e) for e in w.get('hpElev', [])]
            f['hp'] = [hp[0], round(max(el))] if el and len(hp) == 1 else [hp[0], None]
        inc = sorted({int(x[:4]) for x in w.get('inception', [])})
        if len(inc) == 1:
            f['inc'] = inc[0]
        if w.get('web'):
            f['web'] = sorted(w['web'], key=lambda u: (not u.startswith('https'), len(u)))[0]
        if w.get('coa'):
            c = credit(file_name(w['coa'][0]))
            if c and c['u']:
                f['vap'] = c['o'] if c['o'].lower().endswith('.svg') else c['u']
        if w.get('img'):
            c = credit(file_name(w['img'][0]))
            if c and c['lic']:
                c.pop('o', None)
                f['img'] = c
        if w.get('article'):
            t = urllib.parse.unquote(w['article'][0].rsplit('/wiki/', 1)[1]).replace('_', ' ')
            x = trim_intro((WP.get(t) or {}).get('extract', ''))
            if x:
                f['wp'] = {'t': t, 'x': x}
        if twins.get(nr):
            f['tw'] = twins[nr][:6]

        # ---- fun facts, most surprising first ----
        ff = []
        a = area[nr]
        below = [p for p in PLACES if p[1] < a]
        if below:
            pl, pa = below[-1]
            r = a / pa
            ff.append(f'{n} er større enn {pl}.' if r < 2 else f'{n} er over {int(r)} ganger så stor som {pl}.')
        else:
            ff.append(f'{n} er bare {nb(a)} km² – mindre enn Gibraltar.')
        every = P / pop[nr]
        ff.append(f'Omtrent hver {nb(round_sig(every))}. nordmann bor i {n}.' if every >= 2 else f'{n} har en stor del av Norges innbyggere.')
        per = land[nr] * 1e6 / pop[nr]
        if per >= FOTBALLBANE * 1.5:
            ff.append(f'Det er plass til {nb(round_sig(per / FOTBALLBANE))} fotballbaner med land per innbygger.')
        else:
            x = dens[nr] / (P / LA)
            ff.append(f'Det bor {nb(round_sig(dens[nr]))} mennesker per km² land – {nb(round_sig(x))} ganger tettere enn snittet i Norge.'
                      if x >= 2 else f'Hver innbygger har i snitt {nb(round_sig(per))} m² land for seg selv.')
        sh = north_of[nr] / P * 100
        if north_of[nr] == 0:
            ff.append(f'{n} er Norges nordligste kommune, målt ved midtpunktet. Alle andre nordmenn bor lenger sør.')
        elif sh < 0.1:
            ff.append(f'Under 0,1 % av nordmenn bor lenger nord enn {n}.')
        elif sh < 50:
            ff.append(f'Bare {nb(sh, 1 if sh < 1 else 0)} % av nordmenn bor lenger nord enn {n}.')
        else:
            ff.append(f'{nb(100 - sh - pop[nr] / P * 100, 1 if 100 - sh < 1 else 0)} % av nordmenn bor lenger sør enn {n}.')
        d = dist.get(nr)
        if d == 1:
            ff.append(f'{n} grenser til Oslo.')
        elif d:
            ff.append(f'Fra {n} til Oslo krysser du minst {d - 1} {"kommune" if d - 1 == 1 else "kommuner"} på veien over land.')
        elif not k['nb']:
            ff.append(f'{n} har ingen landegrense mot andre kommuner. Du må over sjøen eller en bro for å komme hit.')
        if abs(rp[nr] - ra[nr]) > 150:
            ff.append(f'Nr. {rp[nr]} i folketall, men nr. {ra[nr]} i areal av Norges 357 kommuner.' if rp[nr] > ra[nr]
                      else f'Nr. {rp[nr]} i folketall, men bare nr. {ra[nr]} i areal av Norges 357 kommuner.')
        if p0:
            g = (pop[nr] / p0 - 1) * 100
            if g >= 0.5:
                ff.append(f'Folketallet har økt med {nb(g, 1 if g < 10 else 0)} % siden {base_year}.')
            elif g <= -0.5:
                ff.append(f'Folketallet har gått ned med {nb(-g, 1 if -g < 10 else 0)} % siden {base_year}.')
        nbf = {x[:2] for x in k['nb']} - {nr[:2]}
        if k['nb'] and len(k['nb']) == max_nb[nr[:2]] and len(by_f[nr[:2]]) > 2:
            ff.append(f'{n} grenser til {len(k["nb"])} kommuner – flest i {FYLKER[nr[:2]]}.')
        elif len(nbf) >= 2:
            ff.append(f'{n} grenser til kommuner i {len(nbf)} andre fylker: {", ".join(sorted(FYLKER[x] for x in nbf))}.')
        if f.get('hp') and f['hp'][1] and f['hp'][1] >= 1500:
            ff.append(f'Det høyeste punktet, {f["hp"][0]}, rager {nb(f["hp"][1])} meter over havet.')
        y = f.get('inc')
        if y in (1837, 1838):
            ff.append(f'{n} har røtter helt tilbake til formannskapslovene fra 1837, da de første kommunene kom.')
        elif y and y >= 2017:
            ff.append(f'{n} er en ung kommune, opprettet i {y}.')
        if f.get('tw'):
            ff.append(f'{n} har vennskapsbyer, blant annet {", ".join(f["tw"][:3])}.')
        f['ff'] = ff
        out[nr] = f

    # ---- fylker (Oslo is both, and uses its kommune facts) ----
    fids = [f for f in FYLKER if f != '03']
    SF = cached(f'ssb-fylker-{YEAR}.json', lambda: ssb(fids))
    FW = cached('wikidata-fylker.json', lambda: sparql(Q_FYLKE))
    fwd = collections.defaultdict(lambda: collections.defaultdict(list))
    by_name = {v: k for k, v in FYLKER.items()}
    for b in FW:
        fid = by_name.get(b['itemLabel']['value'])
        if not fid:
            continue
        for k, v in b.items():
            if v['value'] not in fwd[fid][k]:
                fwd[fid][k].append(v['value'])
    ffiles = sorted({file_name(u) for fid in fids for k in ('coa', 'img') for u in fwd[fid].get(k, [])[:1]})
    CM.update(wm_batches('commons.wikimedia.org', ['File:' + f for f in ffiles], 50,
                         {'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'imageinfo', 'iiprop': 'url|extmetadata',
                          'iiurlwidth': '960', 'iiextmetadatafilter': 'LicenseShortName|Artist|LicenseUrl'}, 'commons.json'))
    ftitles = sorted({urllib.parse.unquote(fwd[fid]['article'][0].rsplit('/wiki/', 1)[1]).replace('_', ' ') for fid in fids if fwd[fid].get('article')})
    WP.update(wm_batches('no.wikipedia.org', ftitles, 20,
                         {'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'extracts', 'exintro': '1',
                          'explaintext': '1', 'exlimit': '20', 'redirects': '1'}, 'wikipedia.json'))
    fpop = {fid: SF[fid][f'Folkemengde{YEAR}'] for fid in fids}
    farea = {fid: SF[fid][f'ArealKm2{YEAR}'] for fid in fids}
    for fid in fids:
        fn, w, kids = FYLKER[fid], fwd[fid], by_f[fid]
        f = {'p': fpop[fid], 'ar': farea[fid], 'la': SF[fid][f'LandArealKm2{YEAR}'], 'n': len(kids)}
        f['rp'] = 1 + sum(fpop[x] > fpop[fid] for x in fids)
        f['ra'] = 1 + sum(farea[x] > farea[fid] for x in fids)
        p0 = SF[fid].get(f'Folkemengde{YEAR - 2}')
        if p0:
            f['p0'] = [YEAR - 2, p0]
        sen = [{'Q585': 'Oslo'}.get(c, c) for c in w.get('centerLabel', [])]
        sen = [c for c in sen if not re.fullmatch(r'Q\d+', c)]
        if sen:
            f['sen'] = ' og '.join(sorted(sen))
        hp = [h for h in w.get('hpLabel', []) if not re.fullmatch(r'Q\d+', h)]
        if hp and len(hp) == 1:
            el = [float(e) for e in w.get('hpElev', [])]
            f['hp'] = [hp[0], round(max(el)) if el else None]
        if w.get('coa'):
            c = credit(file_name(w['coa'][0]))
            if c:
                f['vap'] = c['o'] if c['o'].lower().endswith('.svg') else c['u']
        if w.get('img'):
            c = credit(file_name(w['img'][0]))
            if c and c['lic']:
                c.pop('o', None)
                f['img'] = c
        if w.get('article'):
            t = urllib.parse.unquote(w['article'][0].rsplit('/wiki/', 1)[1]).replace('_', ' ')
            x = trim_intro((WP.get(t) or {}).get('extract', ''))
            if x:
                f['wp'] = {'t': t, 'x': x}
        big = max(kids, key=lambda x: area[x]); small = min(kids, key=lambda x: area[x])
        most = max(kids, key=lambda x: pop[x]); least = min(kids, key=lambda x: pop[x])
        f['top'] = {'big': big, 'small': small, 'most': most, 'least': least}

        ff = []
        a = farea[fid]
        below = [p for p in PLACES_BIG if p[1] < a]
        if below:
            pl, pa = below[-1]
            r = a / pa
            ff.append(f'{fn} er større enn {pl}.' if r < 2 else f'{fn} er over {int(r)} ganger så stor som {pl}.')
        share_a = a / S['0'][f'ArealKm2{YEAR}'] * 100
        share_p = fpop[fid] / P * 100
        ff.append(f'{fn} dekker {nb(share_a, 1 if share_a < 10 else 0)} % av Norges areal, og {nb(share_p, 1 if share_p < 10 else 0)} % av nordmenn bor her.')
        ff.append(f'Omtrent hver {nb(round_sig(P / fpop[fid]))}. nordmann bor i {fn}.')
        sh_most = pop[most] / fpop[fid] * 100
        ff.append(f'Flest bor i {name[most]}: {nb(sh_most, 0)} % av innbyggerne i fylket.')
        ff.append(f'Den største kommunen er {name[big]} på {nb(area[big])} km². Den minste er {name[small]} på {nb(area[small])} km².')
        ff.append(f'{name[least]} har færrest innbyggere i fylket, bare {nb(pop[least])}.')
        d = f['p'] / max(f['la'], 1)
        x = d / (P / LA)
        if x >= 1.5:
            ff.append(f'Det bor {nb(round_sig(d))} innbyggere per km² land, {nb(x, 1 if x < 10 else 0)} ganger så tett som snittet i Norge.')
        elif x <= 0.67:
            ff.append(f'Det bor bare {nb(d, 1 if d < 10 else 0)} innbyggere per km² land, mot {nb(P / LA, 1)} i snitt i Norge.')
        ncount = sorted(fids, key=lambda x: -len(by_f[x]))
        if fid == ncount[0]:
            ff.append(f'{fn} har flest kommuner av alle fylkene: {len(kids)}.')
        elif fid == ncount[-1]:
            ff.append(f'{fn} har færrest kommuner av fylkene, bare {len(kids)}.')
        others = {b[:2] for x in kids for b in K[x]['nb']} - {fid}
        if others:
            lst = ", ".join(sorted(FYLKER[o] for o in others))
            ff.append(f'{fn} grenser bare til ett annet fylke på land: {lst}.' if len(others) == 1 else f'{fn} grenser til {len(others)} andre fylker på land: {lst}.')
        if p0:
            g = (fpop[fid] / p0 - 1) * 100
            if abs(g) >= 0.2:
                ff.append(f'Folketallet har {"økt" if g > 0 else "gått ned"} med {nb(abs(g), 1)} % siden {YEAR - 2}.')
        if f.get('hp') and f['hp'][1]:
            ff.append(f'Det høyeste punktet er {f["hp"][0]}, {nb(f["hp"][1])} meter over havet.')
        f['ff'] = ff
        out['f' + fid] = f

    meta = {'aar': YEAR, 'p': P, 'kilder': {
        'ssb': f'SSB, tabell 11342 (befolkning og areal 1. januar {YEAR}), NLOD',
        'wikidata': 'Wikidata (CC0)', 'wikipedia': 'Wikipedia på bokmål (CC BY-SA 4.0)',
        'commons': 'Wikimedia Commons (lisens per bilde)', 'kart': 'Kartverket (CC BY 4.0)'}}
    with open(os.path.join(ROOT, 'fakta.json'), 'w', encoding='utf-8') as fh:
        json.dump({'_': meta, **out}, fh, ensure_ascii=False, separators=(',', ':'))
    print(f'Skrev fakta.json: {len(fids)} fylker og {len(nrs)} kommuner, {os.path.getsize(os.path.join(ROOT, "fakta.json")) // 1024} KB')




def write_points():
    """Points per kommune for the game, stored in kart.json: rarer (fewer inhabitants) gives more.
    Tiers by population rank: top 10 % → 1, next 20 % → 2, next 30 % → 3, next 25 % → 4, smallest 15 % → 5."""
    kp = os.path.join(ROOT, 'kart.json')
    kart = json.load(open(kp, encoding='utf-8'))
    facts = json.load(open(os.path.join(ROOT, 'fakta.json'), encoding='utf-8'))
    ks = sorted(kart['kommuner'], key=lambda k: -(facts.get(k['nr'], {}).get('p') or 0))
    n = len(ks)
    for i, k in enumerate(ks):
        q = i / n
        k['pt'] = 1 if q < .10 else 2 if q < .30 else 3 if q < .60 else 4 if q < .85 else 5
    json.dump(kart, open(kp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('Poeng skrevet til kart.json:', collections.Counter(k['pt'] for k in kart['kommuner']))


if __name__ == '__main__':
    if '--points-only' not in sys.argv:
        main()
    write_points()
