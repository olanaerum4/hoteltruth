"""Build the deployable site for døgn.no into dist/.

- dist/index.html     the game (index.html wrapped in a full HTML document)
- dist/kart.json      map data
- dist/<slug>/index.html  one static, indexable page per kommune (e.g. /lom)
- dist/sitemap.xml, dist/robots.txt
- api/ is picked up by Vercel as serverless functions (leaderboard)

Run: python3 build_pages.py  [--site https://døgn.no]
"""
import html, json, os, re, shutil, sys, unicodedata

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, 'dist')
SITE = sys.argv[sys.argv.index('--site') + 1] if '--site' in sys.argv else 'https://xn--dgn-0na.no'

FYLKER = {"03": "Oslo", "31": "Østfold", "32": "Akershus", "33": "Buskerud", "34": "Innlandet", "39": "Vestfold",
          "40": "Telemark", "42": "Agder", "11": "Rogaland", "46": "Vestland", "15": "Møre og Romsdal",
          "50": "Trøndelag", "18": "Nordland", "55": "Troms", "56": "Finnmark"}
SAMI_FIRST = {"Hábmer", "Raarvihke", "Unjárga", "Rosse", "Loabák", "Aarborte", "Snåase", "Kárášjohka",
              "Gáivuotna", "Deatnu", "Guovdageaidnu", "Dielddanuorri"}


def slugify(s):  # mirrors slugify() in index.html
    s = s.lower().replace('æ', 'ae').replace('ø', 'o').replace('å', 'a')
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if not unicodedata.combining(c))
    s = s.replace('ŋ', 'n').replace('đ', 'd').replace('ŧ', 't')
    return re.sub(r'^-|-$', '', re.sub(r'[^a-z0-9]+', '-', s)) or 'x'


def nb(n):
    return f"{n:,}".replace(',', '\u00a0')


def union(bs):
    return [min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)]


def sq_view(b, pad=.05):
    w, h = b[2] - b[0], b[3] - b[1]
    m = max(w, h) * pad
    s = max(w, h) + 2 * m
    return f"{b[0] - m - (s - w - 2 * m) / 2:.0f} {b[1] - m - (s - h - 2 * m) / 2:.0f} {s:.0f} {s:.0f}"


HEAD = '''<!doctype html><html lang="nb"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..900&display=swap" rel="stylesheet">'''

PAGE_CSS = '''<style>
:root{color-scheme:light dark;--bg:light-dark(#e4f1fd,#0a1828);--sea:light-dark(#cfe6fb,#0c1d31);--card:light-dark(#fff,#13263f);--ink:light-dark(#0d2643,#eaf2fb);--muted:light-dark(#4d6683,#9fb5cd);--edge:light-dark(#cfe0f1,#24405f);--gold:light-dark(#ffd23f,#f2c437);--gold-hot:light-dark(#ffab00,#ffd866);--gold-soft:light-dark(#fff4c7,#3a3418);--silk:light-dark(#bdd9f3,#2e4a6d);--fline:light-dark(#2d6cb6,#86b8ef);--blue:light-dark(#1d62b5,#79b2f2)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Archivo,system-ui,sans-serif}
main{max-width:1100px;margin:0 auto;padding:20px max(5vw,16px) 48px}
.cond{font-stretch:72%;font-weight:800}.top{display:flex;justify-content:space-between;align-items:center;margin-bottom:22px}
.logo{display:flex;align-items:center;gap:8px;font-size:34px;font-stretch:80%;font-weight:900;color:var(--ink);text-decoration:none}
.grid{display:grid;gap:22px}@media(min-width:860px){.grid{grid-template-columns:1fr 1fr;align-items:start}}
.kicker{font-weight:700;color:var(--blue);font-size:14px}h1{font-size:clamp(44px,7vw,72px);line-height:.95;margin:4px 0 8px}
.facts{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:16px 0}.facts div{background:var(--card);border:1.5px solid var(--edge);border-radius:16px;padding:12px 14px}
.facts b{display:block;font-size:30px;line-height:1.1}.facts small{color:var(--muted);font-size:14px}
.links{display:flex;flex-wrap:wrap;gap:6px}.links a{font-size:14px;font-weight:650;border:1.5px solid var(--edge);background:var(--card);border-radius:99px;padding:4px 11px;color:var(--ink);text-decoration:none}
.btn{display:inline-flex;align-items:center;min-height:46px;padding:0 18px;border-radius:12px;font-weight:650;text-decoration:none;border:1.5px solid var(--edge);background:var(--card);color:var(--ink)}
.btn.gold{background:var(--gold);border-color:transparent;color:#3a2a00}.cta{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}
svg.map{display:block;width:100%;height:auto;background:var(--sea);border-radius:20px}.k{fill:var(--silk);stroke:var(--bg);stroke-width:.6px;vector-effect:non-scaling-stroke}.k.nb{fill:var(--gold-soft)}.k.me{fill:var(--gold-hot)}
.mf{fill:none;stroke:var(--fline);stroke-width:1.5px;vector-effect:non-scaling-stroke}.muted{color:var(--muted);font-size:14px}
</style>'''

SUN = '<svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="9" fill="#ffd23f"/><g stroke="#ffab00" stroke-width="2.4" stroke-linecap="round"><path d="M15 1.5v3M15 25.5v3M1.5 15h3M25.5 15h3M5.5 5.5l2 2M22.5 22.5l2 2M5.5 24.5l2-2M22.5 7.5l2-2"/></g></svg>'


def main():
    data = json.load(open(os.path.join(ROOT, 'kart.json'), encoding='utf-8'))
    K = []
    for k in data['kommuner']:
        name = next((n for n in k['navn'] if n not in SAMI_FIRST), k['navn'][0])
        K.append(dict(k, name=name, f=k['nr'][:2], sub=FYLKER[k['nr'][:2]]))
    KM = {k['nr']: k for k in K}
    cnt = {}
    for k in K:
        cnt[slugify(k['name'])] = cnt.get(slugify(k['name']), 0) + 1
    for k in K:
        s = slugify(k['name'])
        k['slug'] = s + '-' + slugify(k['sub']) if cnt[s] > 1 else s
    for i, k in enumerate(sorted(K, key=lambda x: -x['a'])):
        k['rn'] = i + 1
    by_f = {}
    for k in K:
        by_f.setdefault(k['f'], []).append(k)
    for kids in by_f.values():
        for i, k in enumerate(sorted(kids, key=lambda x: -x['a'])):
            k['rf'] = i + 1

    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST)
    shutil.copy(os.path.join(ROOT, 'kart.json'), DIST)
    url, key = os.environ.get('SUPABASE_URL', ''), os.environ.get('SUPABASE_ANON_KEY', '')
    if url and key:
        prov = [p.strip() for p in os.environ.get('DOGN_PROVIDERS', 'google').split(',') if p.strip()]
        with open(os.path.join(DIST, 'config.js'), 'w', encoding='utf-8') as fh:
            fh.write('window.DOGN = ' + json.dumps({'supabaseUrl': url, 'supabaseAnonKey': key, 'providers': prov}) + ';\n')
    else:
        shutil.copy(os.path.join(ROOT, 'config.js'), DIST)
    game = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    og = f'<link rel="canonical" href="{SITE}/"><meta property="og:title" content="døgn – kan du alle kommunene i Norge?"><meta property="og:description" content="Skriv inn alle fylker og kommuner og se kartet fylles. Ny utfordring hvert døgn."><meta property="og:type" content="website">'
    with open(os.path.join(DIST, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(HEAD + og + '<style>body{margin:0}</style></head><body>' + game + '</body></html>')

    urls = [SITE + '/']
    e = html.escape
    for k in K:
        f = k['sub']
        kids = by_f[k['f']]
        nbs = sorted((KM[i] for i in k['nb']), key=lambda x: x['name'])
        ratio = k['a'] / 453
        cmp = (f"ca. {str(round(ratio, 1)).replace('.', ',')} ganger så stor som Oslo" if ratio >= 1.5
               else "omtrent like stor som Oslo" if ratio >= .67 else f"ca. {max(1, round(ratio * 100))} % av Oslos areal")
        alt = [n for n in k['navn'] if n != k['name']]
        shapes = {x['nr']: x for x in kids + nbs}
        svg = ''.join(f'<path class="k{" me" if x is k else " nb" if x["nr"] in k["nb"] else ""}" d="{x["d"]}" fill-rule="evenodd"/>' for x in shapes.values())
        view = sq_view(union([x['b'] for x in shapes.values()]))
        desc = (f"{k['name']} er en kommune i {f} på {nb(k['a'])} km², nr. {k['rn']} av 357 i størrelse. "
                + (f"Grenser til {', '.join(n['name'] for n in nbs[:6])}{' m.fl.' if len(nbs) > 6 else ''}. " if nbs else '')
                + "Test deg selv: kan du alle kommunene i Norge?")
        title = f"{k['name']} kommune: kart, areal og nabokommuner | døgn"
        url = f"{SITE}/{k['slug']}"
        urls.append(url)
        page = f'''{HEAD}<title>{e(title)}</title><meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:type" content="article">
<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@type": "Place", "name": k["name"] + " kommune", "alternateName": alt or None, "containedInPlace": {"@type": "AdministrativeArea", "name": f}, "url": url}, ensure_ascii=False).replace("<", "\\u003c")}</script>
{PAGE_CSS}</head><body><main>
<header class="top"><a class="logo cond" href="/">{SUN}døgn</a><a class="btn" href="/">Spill</a></header>
<div class="grid"><div>
<div class="kicker">Kommune i {e(f)} · nr. {e(k['nr'])}</div><h1 class="cond">{e(k['name'])}</h1>{f'<p class="muted">Også: {e(", ".join(alt))}</p>' if alt else ''}
<div class="facts"><div><b class="cond">{nb(k['a'])} km²</b><small>Areal, {e(cmp)}</small></div><div><b class="cond">Nr. {k['rn']}</b><small>av 357 etter størrelse i Norge</small></div>
<div><b class="cond">Nr. {k['rf']}</b><small>av {len(kids)} i {e(f)}</small></div><div><b class="cond">{len(nbs)}</b><small>{"nabokommune" if len(nbs) == 1 else "nabokommuner"} på land</small></div></div>
{('<div class="kicker" style="margin-bottom:8px">Grenser til</div><div class="links">' + ''.join(f'<a href="/{n["slug"]}">{e(n["name"])}{" (" + e(n["sub"]) + ")" if n["f"] != k["f"] else ""}</a>' for n in nbs) + '</div>') if nbs else f'<p class="muted">{e(k["name"])} har ingen landegrense mot andre kommuner. Den er omgitt av sjø.</p>'}
<div class="cta"><a class="btn gold" href="/#fylke-{k['f']}">Kan du alle kommunene i {e(f)}?</a><a class="btn" href="/#kommuner">Alle 357 kommunene</a></div>
<p class="muted">Areal er regnet ut fra Kartverkets kart (CC BY 4.0) og kan avvike litt fra offisielle tall. Nabokommuner er de som deler grense på land.</p>
</div><svg class="map" viewBox="{view}" role="img" aria-label="Kart over {e(f)} med {e(k['name'])} markert">{svg}</svg></div>
</main></body></html>'''
        os.makedirs(os.path.join(DIST, k['slug']))
        with open(os.path.join(DIST, k['slug'], 'index.html'), 'w', encoding='utf-8') as fh:
            fh.write(page)

    with open(os.path.join(DIST, 'sitemap.xml'), 'w', encoding='utf-8') as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                 + ''.join(f'<url><loc>{u}</loc></url>\n' for u in urls) + '</urlset>\n')
    with open(os.path.join(DIST, 'robots.txt'), 'w') as fh:
        fh.write(f'User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n')
    print(f'Bygget {len(K)} kommunesider i {DIST}')


if __name__ == '__main__':
    main()
