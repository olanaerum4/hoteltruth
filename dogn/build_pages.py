"""Build the deployable site for døgn.no into dist/.

- dist/index.html     the game (index.html wrapped in a full HTML document)
- dist/kart.json      map data
- dist/<slug>/index.html  one static, indexable page per kommune (e.g. /lom)
- dist/sitemap.xml, dist/robots.txt
- api/ is picked up by Vercel as serverless functions (leaderboard)

Run: python3 build_pages.py  [--site https://døgn.no]
"""
import html, json, os, re, shutil, sys, unicodedata, urllib.parse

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


def nb(n, d=0):
    return f"{n:,.{d}f}".replace(',', '\u00a0').replace('.', ',')


def load_facts():
    p = os.path.join(ROOT, 'fakta.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def union(bs):
    return [min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)]


def sq_view(b, pad=.05):
    w, h = b[2] - b[0], b[3] - b[1]
    m = max(w, h) * pad
    s = max(w, h) + 2 * m
    return f"{b[0] - m - (s - w - 2 * m) / 2:.0f} {b[1] - m - (s - h - 2 * m) / 2:.0f} {s:.0f} {s:.0f}"


OG_IMG = SITE + '/og.png'

HEAD = '''<!doctype html><html lang="nb"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..900&display=swap" rel="stylesheet">
<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png"><link rel="manifest" href="/site.webmanifest">'''

PAGE_CSS = '''<style>
:root{color-scheme:light dark;--bg:light-dark(#e4f1fd,#0a1828);--sea:light-dark(#cfe6fb,#0c1d31);--card:light-dark(#fff,#13263f);--ink:light-dark(#0d2643,#eaf2fb);--muted:light-dark(#4d6683,#9fb5cd);--edge:light-dark(#cfe0f1,#24405f);--gold:light-dark(#ffd23f,#f2c437);--gold-hot:light-dark(#ffab00,#ffd866);--gold-soft:light-dark(#fff4c7,#3a3418);--silk:light-dark(#bdd9f3,#2e4a6d);--fline:light-dark(#2d6cb6,#86b8ef);--blue:light-dark(#1d62b5,#79b2f2)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Archivo,system-ui,sans-serif}
main{max-width:1100px;margin:0 auto;padding:20px max(5vw,16px) 48px}
.cond{font-stretch:72%;font-weight:800}.top{display:flex;justify-content:space-between;align-items:center;margin-bottom:22px}
.logo{display:flex;align-items:center;gap:8px;font-size:34px;font-stretch:80%;font-weight:900;color:var(--ink);text-decoration:none}
.grid{display:grid;gap:22px}@media(min-width:860px){.grid{grid-template-columns:minmax(0,1.1fr) minmax(0,.9fr);align-items:start}}
.kicker{font-weight:700;color:var(--blue);font-size:14px}h1{font-size:clamp(44px,7vw,72px);line-height:.95;margin:4px 0 8px}
.facts{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:16px 0}.facts div{background:var(--card);border:1.5px solid var(--edge);border-radius:16px;padding:12px 14px}
.facts b{display:block;font-size:30px;line-height:1.1}.facts small{color:var(--muted);font-size:14px}
.links{display:flex;flex-wrap:wrap;gap:6px}.links a{font-size:14px;font-weight:650;border:1.5px solid var(--edge);background:var(--card);border-radius:99px;padding:4px 11px;color:var(--ink);text-decoration:none}
.btn{display:inline-flex;align-items:center;min-height:46px;padding:0 18px;border-radius:12px;font-weight:650;text-decoration:none;border:1.5px solid var(--edge);background:var(--card);color:var(--ink)}
.btn.gold{background:var(--gold);border-color:transparent;color:#3a2a00}.cta{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}
svg.map{display:block;width:100%;height:auto;background:var(--sea);border-radius:20px}.k{fill:var(--silk);stroke:var(--bg);stroke-width:.6px;vector-effect:non-scaling-stroke}.k.nb{fill:var(--gold-soft)}.k.me{fill:var(--gold-hot)}
.mf{fill:none;stroke:var(--fline);stroke-width:1.5px;vector-effect:non-scaling-stroke}.muted{color:var(--muted);font-size:14px}
a{color:var(--blue)}.btn.sm{min-height:38px;padding:0 14px;font-size:14px}
.topnav{display:flex;align-items:center;gap:14px}.topnav>a:not(.btn){font-weight:650;color:var(--ink);text-decoration:none;font-size:15px}
.crumbs{font-size:14px;color:var(--muted);margin:-8px 0 14px}.crumbs a{color:var(--muted);text-decoration:none;font-weight:600}.crumbs a:hover{color:var(--blue)}
.khead{display:flex;gap:16px;align-items:center}.vap{width:64px;height:auto;flex:none;filter:drop-shadow(0 2px 6px rgb(13 38 67/.18))}.alt{margin:0}
.lead{font-size:18px;line-height:1.5;margin:10px 0 0;max-width:60ch}
.facts{grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}.facts b{font-size:26px;overflow-wrap:break-word;hyphens:auto}.facts b.t{font-size:21px;line-height:1.15;padding-top:4px}
.card{background:var(--card);border:1.5px solid var(--edge);border-radius:20px;padding:18px 20px;margin-top:22px}.card h2{font-size:28px;line-height:1;margin:0 0 12px}
.ff ul{list-style:none;margin:0;padding:0;display:grid;gap:10px}.ff li{position:relative;padding-left:30px;font-size:17px;line-height:1.45}
.ff li::before{content:"";position:absolute;left:2px;top:5px;width:16px;height:16px;border-radius:50%;background:var(--gold);box-shadow:0 0 0 4px var(--gold-soft)}
.ff{background:linear-gradient(160deg,var(--gold-soft),var(--card) 55%)}
.side{display:grid;gap:16px}@media(min-width:860px){.side{position:sticky;top:20px}}
.photo{margin:0;border-radius:20px;overflow:hidden;background:var(--card);border:1.5px solid var(--edge)}.photo img{display:block;width:100%;height:auto;max-height:420px;object-fit:cover}
.photo figcaption{font-size:12px;color:var(--muted);padding:7px 12px;overflow-wrap:anywhere}.photo figcaption a{color:inherit}
.about p{max-width:72ch;margin:0 0 10px}.links a[aria-current]{background:var(--gold);border-color:transparent}
.tops{display:grid;gap:0 16px;grid-template-columns:repeat(auto-fit,minmax(230px,1fr))}.tops ol{margin:0;padding-left:22px;display:grid;gap:4px}.tops a{font-weight:650;color:var(--ink);text-decoration:none}
.filter{margin:18px 0 0}.filter input{width:100%;max-width:440px;min-height:50px;border-radius:14px;border:1.5px solid var(--edge);background:var(--card);color:var(--ink);font:inherit;font-size:17px;padding:0 16px}
.filter input:focus{outline:3px solid var(--gold);border-color:var(--gold-hot)}
.fy h2 small{font-family:Archivo,system-ui,sans-serif;font-stretch:100%;font-weight:500;font-size:15px}.klist{list-style:none;margin:0 0 14px;padding:0;columns:200px;column-gap:24px}
.klist li{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px solid var(--edge);break-inside:avoid}.klist a{font-weight:650;color:var(--ink);text-decoration:none}.klist a:hover,.tops a:hover{color:var(--blue)}.klist span{color:var(--muted);font-variant-numeric:tabular-nums;font-size:14px}
.hl{color:inherit;text-decoration:none}.hl:hover{color:var(--blue)}
.fmap a path{cursor:pointer;transition:fill .15s}.fmap a:hover path,.fmap a:focus path{fill:var(--gold-hot)}.maphint{margin:-6px 0 0;text-align:center}
.tw{overflow-x:auto}.ktab{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}.ktab th{text-align:left;font-size:13px;color:var(--muted);font-weight:700;padding:6px 8px;border-bottom:1.5px solid var(--edge);cursor:pointer;user-select:none;white-space:nowrap}
.ktab th[data-d="1"]::after{content:" ↓"}.ktab th[data-d="0"]::after{content:" ↑"}.ktab td{padding:7px 8px;border-bottom:1px solid var(--edge)}.ktab td:not(:first-child),.ktab th:not(:first-child){text-align:right}.ktab a{font-weight:650;color:var(--ink);text-decoration:none}.ktab a:hover{color:var(--blue)}
[hidden]{display:none!important}.foot{margin-top:32px;color:var(--muted);font-size:13px;line-height:1.5}
@media(max-width:520px){.klist{columns:2;column-gap:16px}.klist span{display:none}.topnav>a:not(.btn){display:none}h1{font-size:44px}.vap{width:52px}.card{padding:16px}}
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
    shutil.copy(os.path.join(ROOT, 'steder.json'), DIST)
    for f in ('favicon.ico', 'favicon.svg', 'favicon-32.png', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png', 'site.webmanifest', 'og.png'):
        shutil.copy(os.path.join(ROOT, 'icons', f), DIST)
    if os.path.exists(os.path.join(ROOT, 'fakta.json')):
        shutil.copy(os.path.join(ROOT, 'fakta.json'), DIST)
    url, key = os.environ.get('SUPABASE_URL', ''), os.environ.get('SUPABASE_ANON_KEY', '')
    if url and key:
        prov = [p.strip() for p in os.environ.get('DOGN_PROVIDERS', 'google').split(',') if p.strip()]
        with open(os.path.join(DIST, 'config.js'), 'w', encoding='utf-8') as fh:
            fh.write('window.DOGN = ' + json.dumps({'supabaseUrl': url, 'supabaseAnonKey': key, 'providers': prov}) + ';\n')
    else:
        shutil.copy(os.path.join(ROOT, 'config.js'), DIST)
    game = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    # Head tags meant for the standalone artifact; the page shell below supplies its own
    for tag in ('<title>Døgn</title>\n', '<link rel="artifact-thumbnail" href="thumb.png">\n'):
        assert tag in game, tag
        game = game.replace(tag, '', 1)
    game = re.sub(r'<meta name="description"[^>]*>\n', '', game, count=1)
    # The game lives at /spill, so its data files are loaded from the site root
    for a, b in (('fetch("kart.json")', 'fetch("/kart.json")'), ('fetch("fakta.json")', 'fetch("/fakta.json")'),
                 ('<script src="config.js">', '<script src="/config.js">'), ('fetch("steder.json")', 'fetch("/steder.json")')):
        assert a in game, a
        game = game.replace(a, b)
    og = (f'<title>Spill døgn – kan du alle kommunene i Norge?</title><link rel="canonical" href="{SITE}/spill">'
          '<meta name="description" content="Skriv inn alle fylker og kommuner i Norge og se kartet fylles. Ny utfordring hvert døgn.">'
          '<meta property="og:title" content="døgn – kan du alle kommunene i Norge?"><meta property="og:description" content="Skriv inn alle fylker og kommuner og se kartet fylles. Ny utfordring hvert døgn."><meta property="og:type" content="website">'
          f'<meta property="og:url" content="{SITE}/spill"><meta property="og:locale" content="nb_NO"><meta property="og:image" content="{OG_IMG}"><meta name="twitter:card" content="summary_large_image">')
    os.makedirs(os.path.join(DIST, 'spill'))
    with open(os.path.join(DIST, 'spill', 'index.html'), 'w', encoding='utf-8') as f:
        f.write(HEAD + og + '<style>body{margin:0}</style></head><body>' + game + '</body></html>')

    urls = [SITE + '/', SITE + '/spill', SITE + '/kommuner']
    fpath = lambda fid: '/oslo' if fid == '03' else '/fylke/' + slugify(FYLKER[fid])
    e = html.escape
    FK = load_facts()
    meta = FK.get('_', {})
    year = meta.get('aar')

    def kpop(k):
        return FK.get(k['nr'], {}).get('p', 0)

    def page_shell(title, desc, url, body, og_img=None, ld=None):
        og_img = og_img or OG_IMG
        lds = ''.join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False).replace('<', '\\u003c') + '</script>' for x in (ld or []))
        img = f'<meta property="og:image" content="{e(og_img)}"><meta name="twitter:card" content="summary_large_image">' if og_img else ''
        return f'''{HEAD}<title>{e(title)}</title><meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:type" content="article"><meta property="og:url" content="{url}"><meta property="og:locale" content="nb_NO">{img}
{lds}{PAGE_CSS}</head><body><main>
<header class="top"><a class="logo cond" href="/">{SUN}døgn</a><nav class="topnav"><a href="/kommuner">Alle kommuner</a><a class="btn gold" href="/spill">Spill</a></nav></header>
{body}
<footer class="foot">Fakta: {e(", ".join(meta.get("kilder", {}).values()))}. Folketall og areal per 1. januar {year}. Funfacts er regnet ut fra disse tallene og kartet. <a href="/kommuner">Alle kommuner</a> · <a href="/spill">Spill døgn</a></footer>
</main></body></html>'''

    for k in K:
        f = k['sub']
        fx = FK.get(k['nr'], {})
        kids = sorted(by_f[k['f']], key=lambda x: x['name'])
        nbs = sorted((KM[i] for i in k['nb']), key=lambda x: x['name'])
        alt = [n for n in k['navn'] if n != k['name']]
        shapes = {x['nr']: x for x in kids + nbs}
        svg = ''.join(f'<path class="k{" me" if x is k else " nb" if x["nr"] in k["nb"] else ""}" d="{x["d"]}" fill-rule="evenodd"/>' for x in shapes.values())
        view = sq_view(union([x['b'] for x in shapes.values()]))
        url = f"{SITE}/{k['slug']}"
        urls.append(url)
        p, ar = fx.get('p'), fx.get('ar', k['a'])
        ff = fx.get('ff', [])
        sen = fx.get('sen')
        hp = fx.get('hp')

        lead = (f"{k['name']} er en kommune i {f}" + (f" med {nb(p)} innbyggere" if p else '') + f" og et areal på {nb(ar)} km². "
                + (f"Administrasjonssenteret er {sen}. " if sen and sen != k['name'] else ''))
        desc = (f"{k['name']} i {f}: " + (f"{nb(p)} innbyggere, " if p else '') + f"{nb(ar)} km². "
                + (ff[0] + ' ' if ff else '') + "Se kart, nabokommuner og flere funfacts.")
        title = f"{k['name']} kommune – fakta, kart og innbyggere | døgn"

        cards = []
        if p:
            cards.append((nb(p), f"innbyggere · nr. {fx['rp']} av 357"))
        cards.append((f"{nb(ar)} km²", f"areal · nr. {fx.get('ra', k['rn'])} av 357"))
        if p:
            d = p / max(fx.get('la') or ar, 1)
            cards.append((nb(d, 1 if d < 10 else 0), "innbyggere per km² land"))
        if sen:
            cards.append((e(sen), "administrasjonssenter", 1))
        if hp:
            cards.append((e(hp[0]), f"høyeste punkt{f', {nb(hp[1])} moh.' if hp[1] else ''}", 1))
        cards.append((str(len(nbs)), "nabokommune på land" if len(nbs) == 1 else "nabokommuner på land"))
        cards.append((f"{k.get('pt', 1)} poeng", "i døgn: sjelden kommune!" if k.get('pt', 1) >= 4 else "i døgn-spillet"))
        cards_html = ''.join(f'<div><b class="cond{" t" if len(c) > 2 else ""}">{c[0]}</b><small>{e(c[1])}</small></div>' for c in cards)

        img = fx.get('img')
        fig = ''
        if img:
            by = f"Foto: {e(img['by'])}, " if img.get('by') else 'Foto: '
            fig = (f'<figure class="photo"><img src="{e(img["u"])}" alt="{e(k["name"])}" width="{img.get("w") or 960}" height="{img.get("h") or 640}" loading="eager" decoding="async" referrerpolicy="no-referrer">'
                   f'<figcaption>{by}<a href="{e(img["src"])}" rel="nofollow">{e(img["lic"])}</a>, via Wikimedia Commons</figcaption></figure>')
        vap = f'<img class="vap" src="{e(fx["vap"])}" alt="Kommunevåpenet til {e(k["name"])}" width="64" height="76" referrerpolicy="no-referrer">' if fx.get('vap') else ''
        wp = fx.get('wp')
        about = ''
        if wp:
            wurl = 'https://no.wikipedia.org/wiki/' + urllib.parse.quote(wp['t'].replace(' ', '_'))
            web = f' <a href="{e(fx["web"])}" rel="nofollow">Kommunens nettside</a>' if fx.get('web') else ''
            about = (f'<section class="card about"><h2 class="cond">Om {e(k["name"])}</h2>' + ''.join(f'<p>{e(x)}</p>' for x in wp['x'].split('\n'))
                     + f'<p class="muted">Utdrag fra <a href="{wurl}">Wikipedia</a> (CC BY-SA 4.0).{web}</p></section>')
        ffl = (f'<section class="card ff"><h2 class="cond">Visste du?</h2><ul>' + ''.join(f'<li>{e(x)}</li>' for x in ff) + '</ul></section>') if ff else ''
        nbl = (f'<div class="links">' + ''.join(f'<a href="/{n["slug"]}">{e(n["name"])}{" (" + e(n["sub"]) + ")" if n["f"] != k["f"] else ""}</a>' for n in nbs) + '</div>') if nbs \
            else f'<p class="muted">{e(k["name"])} har ingen landegrense mot andre kommuner.</p>'
        cur = ' aria-current="page"'
        others = ''.join(f'<a href="/{x["slug"]}"{cur if x is k else ""}>{e(x["name"])}</a>' for x in kids)

        ld = [{"@context": "https://schema.org", "@type": "AdministrativeArea", "name": k["name"] + " kommune", "alternateName": alt or None,
               "description": lead.strip(), "url": url, "image": img['u'] if img else None,
               "containedInPlace": {"@type": "AdministrativeArea", "name": f, "containedInPlace": {"@type": "Country", "name": "Norge"}},
               "sameAs": [x for x in ['https://no.wikipedia.org/wiki/' + urllib.parse.quote(wp['t'].replace(' ', '_')) if wp else None, fx.get('web')] if x] or None},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "Kommuner", "item": SITE + "/kommuner"},
                  {"@type": "ListItem", "position": 2, "name": f, "item": SITE + fpath(k['f'])},
                  {"@type": "ListItem", "position": 3, "name": k["name"], "item": url}]}]
        ld = [{a: b for a, b in x.items() if b is not None} for x in ld]

        body = f'''<nav class="crumbs" aria-label="Brødsmuler"><a href="/kommuner">Kommuner</a> › <a href="{fpath(k['f'])}">{e(f)}</a> › <span>{e(k['name'])}</span></nav>
<div class="grid"><div class="col">
<div class="khead">{vap}<div><div class="kicker">Kommune i {e(f)} · nr. {e(k['nr'])}</div><h1 class="cond">{e(k['name'])}</h1>{f'<p class="muted alt">Også: {e(", ".join(alt))}</p>' if alt else ''}</div></div>
<p class="lead">{e(lead)}</p>
<div class="facts">{cards_html}</div>
{ffl}
<div class="cta"><a class="btn gold" href="/spill#fylke-{k['f']}">Kan du alle kommunene i {e(f)}?</a><a class="btn" href="/spill#kommuner">Alle 357 kommunene</a></div>
</div><div class="col side">{fig}<svg class="map" viewBox="{view}" role="img" aria-label="Kart over {e(f)} med {e(k['name'])} markert">{svg}</svg></div></div>
{about}
<section class="card"><h2 class="cond">Nabokommuner</h2>{nbl}</section>
<section class="card"><h2 class="cond"><a class="hl" href="{fpath(k['f'])}">Alle kommunene i {e(f)}</a></h2><div class="links">{others}</div></section>'''
        os.makedirs(os.path.join(DIST, k['slug']))
        with open(os.path.join(DIST, k['slug'], 'index.html'), 'w', encoding='utf-8') as fh:
            fh.write(page_shell(title, desc, url, body, img['u'] if img else None, ld))

    # ---- fylke pages: /fylke/<slug> ----
    fchips = ''.join(f'<a href="{fpath(fid)}">{e(FYLKER[fid])}</a>' for fid in FYLKER)
    for fid, fname in FYLKER.items():
        if fid == '03':
            continue
        fx = FK.get('f' + fid, {})
        kids = sorted(by_f[fid], key=lambda x: x['name'])
        url = SITE + fpath(fid)
        urls.append(url)
        view = sq_view(union([x['b'] for x in kids]), .03)
        svg = ''.join(f'<a href="/{x["slug"]}"><title>{e(x["name"])}</title><path class="k" d="{x["d"]}" fill-rule="evenodd"/></a>' for x in kids)
        p, ar = fx.get('p'), fx.get('ar')
        top = fx.get('top', {})
        nm = lambda nr: KM[nr]['name'] if nr in KM else ''
        cards = []
        if p:
            cards.append((nb(p), f"innbyggere · nr. {fx['rp']} av 15 fylker"))
        if ar:
            cards.append((f"{nb(ar)} km²", f"areal · nr. {fx['ra']} av 15 fylker"))
        cards.append((str(len(kids)), "kommuner"))
        if fx.get('sen'):
            cards.append((e(fx['sen']), "administrasjonssenter", 1))
        if top.get('most'):
            cards.append((e(nm(top['most'])), "flest innbyggere", 1))
        if top.get('big'):
            cards.append((e(nm(top['big'])), "største kommune", 1))
        cards_html = ''.join(f'<div><b class="cond{" t" if len(c) > 2 else ""}">{c[0]}</b><small>{e(c[1])}</small></div>' for c in cards)
        ff = fx.get('ff', [])
        img = fx.get('img')
        fig = ''
        if img:
            by = f"Foto: {e(img['by'])}, " if img.get('by') else 'Foto: '
            fig = (f'<figure class="photo"><img src="{e(img["u"])}" alt="{e(fname)}" width="{img.get("w") or 960}" height="{img.get("h") or 640}" decoding="async" referrerpolicy="no-referrer">'
                   f'<figcaption>{by}<a href="{e(img["src"])}" rel="nofollow">{e(img["lic"])}</a>, via Wikimedia Commons</figcaption></figure>')
        vap = f'<img class="vap" src="{e(fx["vap"])}" alt="Fylkesvåpenet til {e(fname)}" width="64" height="76" referrerpolicy="no-referrer">' if fx.get('vap') else ''
        wp = fx.get('wp')
        about = ''
        if wp:
            wurl = 'https://no.wikipedia.org/wiki/' + urllib.parse.quote(wp['t'].replace(' ', '_'))
            about = (f'<section class="card about"><h2 class="cond">Om {e(fname)}</h2>' + ''.join(f'<p>{e(x)}</p>' for x in wp['x'].split('\n'))
                     + f'<p class="muted">Utdrag fra <a href="{wurl}">Wikipedia</a> (CC BY-SA 4.0).</p></section>')
        ffl = (f'<section class="card ff"><h2 class="cond">Visste du?</h2><ul>' + ''.join(f'<li>{e(x)}</li>' for x in ff) + '</ul></section>') if ff else ''
        rows = ''.join(f'<tr><td><a href="/{x["slug"]}">{e(x["name"])}</a></td><td>{nb(kpop(x))}</td><td>{nb(FK.get(x["nr"], {}).get("ar", x["a"]))}</td></tr>' for x in kids)
        lead = f"{fname} er et fylke med {len(kids)} kommuner" + (f" og {nb(p)} innbyggere" if p else '') + (f" på {nb(ar)} km²" if ar else '') + "."
        desc = lead + ' ' + (ff[0] + ' ' if ff else '') + 'Se kart og alle kommunene.'
        ld = [{"@context": "https://schema.org", "@type": "AdministrativeArea", "name": fname, "description": lead, "url": url,
               **({"image": img['u']} if img else {}), "containedInPlace": {"@type": "Country", "name": "Norge"}},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "Kommuner", "item": SITE + "/kommuner"},
                  {"@type": "ListItem", "position": 2, "name": fname, "item": url}]}]
        body = f'''<nav class="crumbs" aria-label="Brødsmuler"><a href="/kommuner">Kommuner</a> › <span>{e(fname)}</span></nav>
<div class="grid"><div class="col">
<div class="khead">{vap}<div><div class="kicker">Fylke · nr. {fid}</div><h1 class="cond">{e(fname)}</h1></div></div>
<p class="lead">{e(lead)}</p>
<div class="facts">{cards_html}</div>
{ffl}
<div class="cta"><a class="btn gold" href="/spill#fylke-{fid}">Kan du alle {len(kids)} kommunene?</a><a class="btn" href="/kommuner">Alle fylker og kommuner</a></div>
</div><div class="col side"><svg class="map fmap" viewBox="{view}" role="img" aria-label="Kart over {e(fname)}. Trykk på en kommune for å lese om den.">{svg}</svg><p class="muted maphint">Trykk på en kommune i kartet for å lese om den.</p>{fig}</div></div>
<section class="card"><h2 class="cond">Kommunene i {e(fname)}</h2><p class="muted">Trykk på en overskrift for å sortere.</p><div class="tw"><table class="ktab"><thead><tr><th>Kommune</th><th>Innbyggere</th><th>km²</th></tr></thead><tbody>{rows}</tbody></table></div></section>
{about}
<section class="card"><h2 class="cond">Andre fylker</h2><div class="links">{fchips}</div></section>
<script>document.querySelectorAll(".ktab th").forEach((th,i)=>th.addEventListener("click",()=>{{const tb=th.closest("table").tBodies[0],rows=[...tb.rows],num=i>0,dir=th.dataset.d==="1"?-1:1;th.closest("tr").querySelectorAll("th").forEach(x=>delete x.dataset.d);th.dataset.d=dir===1?"1":"0";const v=r=>num?+r.cells[i].textContent.replace(/[^0-9]/g,""):r.cells[i].textContent;rows.sort((a,b)=>(num?(v(b)-v(a)):v(a).localeCompare(v(b),"nb"))*dir);rows.forEach(r=>tb.appendChild(r))}}))</script>'''
        os.makedirs(os.path.join(DIST, 'fylke', slugify(fname)), exist_ok=True)
        with open(os.path.join(DIST, 'fylke', slugify(fname), 'index.html'), 'w', encoding='utf-8') as fh:
            fh.write(page_shell(f"{fname} fylke – kart, kommuner og fakta | døgn", desc, url, body, img['u'] if img else None, ld))

    # ---- hub page: /kommuner ----
    fy_order = sorted(by_f, key=lambda fid: list(FYLKER).index(fid))
    def top(key, rev=True, n=5, fmt=lambda k: ''):
        return ''.join(f'<li><a href="/{k["slug"]}">{e(k["name"])}</a> <span class="muted">{fmt(k)}</span></li>' for k in sorted(K, key=key, reverse=rev)[:n])
    ar_of = lambda k: FK.get(k['nr'], {}).get('ar', k['a'])
    tops = (f'<div class="tops"><section class="card"><h2 class="cond">Flest innbyggere</h2><ol>{top(kpop, fmt=lambda k: nb(kpop(k)))}</ol></section>'
            f'<section class="card"><h2 class="cond">Størst areal</h2><ol>{top(ar_of, fmt=lambda k: nb(ar_of(k)) + " km²")}</ol></section>'
            f'<section class="card"><h2 class="cond">Færrest innbyggere</h2><ol>{top(kpop, rev=False, fmt=lambda k: nb(kpop(k)))}</ol></section>'
            f'<section class="card"><h2 class="cond">Minst areal</h2><ol>{top(ar_of, rev=False, fmt=lambda k: nb(ar_of(k)) + " km²")}</ol></section></div>')
    secs = ''
    for fid in fy_order:
        kids = sorted(by_f[fid], key=lambda x: x['name'])
        fp = sum(kpop(x) for x in kids)
        secs += (f'<section class="card fy" id="fylke-{fid}"><h2 class="cond"><a class="hl" href="{fpath(fid)}">{e(FYLKER[fid])}</a> <small class="muted">{len(kids)} {"kommune" if len(kids) == 1 else "kommuner"}'
                 + (f' · {nb(fp)} innbyggere' if fp else '') + '</small></h2><ul class="klist">'
                 + ''.join(f'<li data-n="{e(" ".join(x["navn"]).lower())}"><a href="/{x["slug"]}">{e(x["name"])}</a><span>{nb(kpop(x)) if kpop(x) else ""}</span></li>' for x in kids)
                 + '</ul>' + (f'<a class="btn sm" href="/spill#fylke-{fid}">Spill {e(FYLKER[fid])}</a>' if len(kids) > 1 else '') + '</section>')
    hub_body = f'''<h1 class="cond">Alle Norges 357 kommuner</h1>
<p class="lead">Fakta, kart og funfacts om hver eneste kommune i Norge, fra Lindesnes i sør til Nordkapp i nord. Folketall per 1. januar {year}. Trykk på en kommune for å lese mer, eller test deg selv i spillet.</p>
<form class="filter" role="search" onsubmit="return false"><input id="q" type="search" placeholder="Finn en kommune …" autocomplete="off" aria-label="Finn en kommune"></form>
<div class="kicker" style="margin:18px 0 8px">Velg et fylke</div><div class="links fchips">{fchips}</div>
{tops}{secs}
<script>document.getElementById("q").addEventListener("input",e=>{{const v=e.target.value.trim().toLowerCase();document.querySelectorAll(".klist li").forEach(li=>li.hidden=!!v&&!li.dataset.n.includes(v));document.querySelectorAll(".fy").forEach(s=>s.hidden=!!v&&!s.querySelector("li:not([hidden])"));document.querySelector(".tops").hidden=!!v;document.querySelector(".fchips").hidden=!!v}})</script>'''
    hub_desc = f"Oversikt over alle {len(K)} kommuner i Norge, ordnet etter fylke, med folketall {year}, areal, kart og funfacts. Hvor mange kan du?"
    os.makedirs(os.path.join(DIST, 'kommuner'))
    hub_ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": "Alle Norges kommuner", "url": SITE + "/kommuner", "description": hub_desc}]
    with open(os.path.join(DIST, 'kommuner', 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write(page_shell("Alle Norges 357 kommuner – liste med fakta og kart | døgn", hub_desc, SITE + '/kommuner', hub_body, None, hub_ld))

    from landing import build_landing
    with open(os.path.join(DIST, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write(build_landing(K=K, KM=KM, FK=FK, by_f=by_f, FYLKER=FYLKER, fpath=fpath, SITE=SITE, HEAD=HEAD, SUN=SUN, nb=nb))

    with open(os.path.join(DIST, 'sitemap.xml'), 'w', encoding='utf-8') as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                 + ''.join(f'<url><loc>{u}</loc></url>\n' for u in urls) + '</urlset>\n')
    with open(os.path.join(DIST, 'robots.txt'), 'w') as fh:
        fh.write(f'User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n')
    print(f'Bygget {len(K)} kommunesider i {DIST}')


if __name__ == '__main__':
    main()
