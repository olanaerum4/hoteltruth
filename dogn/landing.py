"""Landing page for døgn.no (dist/index.html). The game itself lives at /spill.

Called from build_pages.py. Draws a lightweight hero map of Norway by simplifying the
kommune paths from kart.json, so the page stays small and loads without the game data.
"""
import html, json, math, random, re

e = html.escape


def parse_rings(d):
    """'M x y l dx dy … z' (possibly several subpaths) -> list of absolute point rings."""
    rings = []
    for sub in re.findall(r'M[^M]*', d):
        nums = [int(v) for v in re.findall(r'-?\d+', sub)]
        if len(nums) < 4:
            continue
        x, y = nums[0], nums[1]
        pts = [(x, y)]
        for i in range(2, len(nums) - 1, 2):
            x += nums[i]; y += nums[i + 1]
            pts.append((x, y))
        rings.append(pts)
    return rings


def dp(pts, tol):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (x1, y1), (x2, y2) = pts[i], pts[j]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1e-9
        best, bi = -1, -1
        for k in range(i + 1, j):
            x, y = pts[k]
            dd = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / L
            if dd > best:
                best, bi = dd, k
        if best > tol:
            keep[bi] = True
            stack += [(i, bi), (bi, j)]
    return [p for p, k in zip(pts, keep) if k]


def area(pts):
    return abs(sum(pts[k][0] * pts[k + 1][1] - pts[k + 1][0] * pts[k][1] for k in range(len(pts) - 1)) / 2)


def simple_path(d, tol=14, min_area=9000, q=4):
    out = []
    rings = parse_rings(d)
    big = max((area(r + r[:1]) for r in rings), default=0)
    for r in rings:
        a = area(r + r[:1])
        if a < min_area and a != big:
            continue
        far = max(range(len(r)), key=lambda i: (r[i][0] - r[0][0]) ** 2 + (r[i][1] - r[0][1]) ** 2)
        s = dp(r[:far + 1], tol)[:-1] + dp(r[far:] + r[:1], tol)[:-1]
        if len(s) < 3:
            continue
        s = [(round(x / q), round(y / q)) for x, y in s]
        seg = f'M{s[0][0]} {s[0][1]}l' + ' '.join(f'{s[k][0] - s[k - 1][0]} {s[k][1] - s[k - 1][1]}' for k in range(1, len(s))) + 'z'
        out.append(seg)
    return ''.join(out)


CSS = '''<style>
:root{color-scheme:light dark;--bg:light-dark(#e4f1fd,#0a1828);--sea:light-dark(#cfe6fb,#0c1d31);--card:light-dark(#fff,#13263f);--ink:light-dark(#0d2643,#eaf2fb);--muted:light-dark(#4d6683,#9fb5cd);--edge:light-dark(#cfe0f1,#24405f);--gold:light-dark(#ffd23f,#f2c437);--gold-hot:light-dark(#ffab00,#ffd866);--gold-soft:light-dark(#fff4c7,#3a3418);--silk:light-dark(#bdd9f3,#2e4a6d);--blue:light-dark(#1d62b5,#79b2f2);--deep:light-dark(#0d2643,#071322)}
*{box-sizing:border-box;min-width:0}html{scroll-behavior:smooth}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 Archivo,system-ui,sans-serif;overflow-x:hidden}
a{color:var(--blue)}.wrap{max-width:1140px;margin:0 auto;padding-inline:max(5vw,16px)}.cond{font-stretch:72%;font-weight:800}
.top{display:flex;justify-content:space-between;align-items:center;padding-block:18px}.logo{display:flex;align-items:center;gap:8px;font-size:34px;font-stretch:80%;font-weight:900;color:var(--ink);text-decoration:none}
.nav{display:flex;align-items:center;gap:18px}.nav a:not(.btn){font-weight:650;color:var(--ink);text-decoration:none;font-size:15px}.nav a:not(.btn):hover{color:var(--blue)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:50px;padding:0 22px;border-radius:14px;font-weight:700;text-decoration:none;border:1.5px solid var(--edge);background:var(--card);color:var(--ink);font-size:17px;transition:transform .12s,box-shadow .2s}
.btn:hover{transform:translateY(-2px)}.btn.gold{background:var(--gold);border-color:transparent;color:#3a2a00;box-shadow:0 8px 24px rgb(255 171 0/.32)}.btn.sm{min-height:42px;padding:0 16px;font-size:15px}.btn.big{min-height:60px;padding:0 30px;font-size:19px;border-radius:16px}
.hero{display:grid;gap:28px;align-items:center;padding-block:18px 40px}@media(min-width:900px){.hero{grid-template-columns:1.05fr .95fr;padding-block:30px 56px}}
.kicker{display:inline-flex;align-items:center;gap:8px;font-weight:700;color:var(--blue);font-size:14px;letter-spacing:.02em;text-transform:uppercase}
.kicker i{width:8px;height:8px;border-radius:50%;background:var(--gold-hot);box-shadow:0 0 0 4px var(--gold-soft)}
h1{font-size:clamp(46px,7.4vw,80px);line-height:.92;margin:14px 0 18px;letter-spacing:-.01em}h1 em{font-style:normal;background:linear-gradient(transparent 62%,var(--gold) 62%,var(--gold) 92%,transparent 92%)}
.lead{font-size:clamp(18px,2.2vw,21px);color:var(--muted);max-width:34ch;margin:0 0 26px}.ctas{display:flex;flex-wrap:wrap;gap:10px}
.trust{display:flex;flex-wrap:wrap;gap:8px 18px;margin-top:20px;color:var(--muted);font-size:15px;font-weight:600}.trust span{display:inline-flex;align-items:center;gap:7px}.trust span::before{content:"";width:16px;height:16px;border-radius:50%;background:var(--gold) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M4.5 8.3l2.2 2.2 4.8-5' fill='none' stroke='%233a2a00' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/100% no-repeat}
.mapcard{position:relative;background:var(--sea);border-radius:28px;padding:14px;aspect-ratio:1/1.04;overflow:hidden;box-shadow:inset 0 0 0 1.5px var(--edge)}
.mapcard svg{position:absolute;inset:14px;width:calc(100% - 28px);height:calc(100% - 28px)}.hk{fill:var(--silk);stroke:var(--sea);stroke-width:1.2;stroke-linejoin:round;animation:fill 9s ease-in-out infinite;animation-delay:var(--d)}
@keyframes fill{0%,8%{fill:var(--silk)}14%,72%{fill:var(--gold)}80%,100%{fill:var(--silk)}}
.hk.hot{animation-name:hot}@keyframes hot{0%,8%{fill:var(--silk)}12%{fill:var(--gold-hot)}20%,72%{fill:var(--gold)}80%,100%{fill:var(--silk)}}
.typing{position:absolute;left:18px;top:18px;right:18px;max-width:260px;display:flex;align-items:center;gap:10px;background:var(--card);border:1.5px solid var(--edge);border-radius:16px;padding:12px 14px;box-shadow:0 10px 30px rgb(13 38 67/.15);font-weight:700;font-size:18px}
.typing b{color:var(--muted);font-weight:600;font-size:14px;margin-left:auto;font-variant-numeric:tabular-nums}.caret{display:inline-block;width:2px;height:1.1em;background:var(--blue);vertical-align:-3px;margin-left:2px;animation:blink 1s steps(1) infinite}@keyframes blink{50%{opacity:0}}
section{padding-block:46px}h2{font-size:clamp(34px,5vw,52px);line-height:1;margin:0 0 10px}.sub{color:var(--muted);margin:0 0 26px;max-width:56ch}
.daily{display:grid;gap:22px;align-items:center;background:linear-gradient(135deg,var(--gold-soft),var(--card) 60%);border:1.5px solid var(--edge);border-radius:26px;padding:26px}@media(min-width:760px){.daily{grid-template-columns:1fr auto}}
.daily h3{font-size:clamp(30px,4.4vw,44px);line-height:1;margin:6px 0 6px}.daily p{margin:0;color:var(--muted)}.clock{font-variant-numeric:tabular-nums;font-weight:700;color:var(--ink)}
.steps{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));counter-reset:s}.step{background:var(--card);border:1.5px solid var(--edge);border-radius:22px;padding:22px}
.step::before{counter-increment:s;content:counter(s);display:grid;place-items:center;width:42px;height:42px;border-radius:50%;background:var(--gold);color:#3a2a00;font-weight:900;font-size:20px;margin-bottom:12px}.step h3{margin:0 0 6px;font-size:21px}.step p{margin:0;color:var(--muted);font-size:16px}
.modes{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(250px,1fr))}.mode{display:grid;grid-template-columns:auto 1fr;gap:2px 14px;align-items:center;background:var(--card);border:1.5px solid var(--edge);border-radius:20px;padding:18px;text-decoration:none;color:var(--ink);transition:transform .12s,border-color .2s}
.mode:hover{transform:translateY(-3px);border-color:var(--blue)}.mode .n{grid-row:span 2;font-size:40px;line-height:1;color:var(--blue);min-width:2.2ch;text-align:center}.mode b{font-size:19px}.mode small{color:var(--muted);font-size:15px}
.feats{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(230px,1fr))}.feat{background:var(--card);border:1.5px solid var(--edge);border-radius:20px;padding:20px}.feat svg{width:34px;height:34px;margin-bottom:8px}.feat h3{margin:0 0 4px;font-size:19px}.feat p{margin:0;color:var(--muted);font-size:15.5px}
.facts{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}.fact{display:block;background:var(--card);border:1.5px solid var(--edge);border-radius:20px;padding:18px 20px;text-decoration:none;color:var(--ink);transition:border-color .2s}.fact:hover{border-color:var(--blue)}
.fact small{display:block;color:var(--blue);font-weight:700;font-size:13px;margin-bottom:4px;text-transform:uppercase;letter-spacing:.02em}.fact p{margin:0;font-size:18px;line-height:1.4;font-weight:600}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}.chips a{font-size:15px;font-weight:650;border:1.5px solid var(--edge);background:var(--card);border-radius:99px;padding:7px 14px;color:var(--ink);text-decoration:none}.chips a:hover{border-color:var(--blue)}
.tiktok{display:grid;gap:22px;align-items:center;background:var(--deep);color:#fff;border-radius:28px;padding:30px}@media(min-width:760px){.tiktok{grid-template-columns:1fr auto}}.tiktok h2{color:#fff}.tiktok p{color:#c3d5ea;margin:0;max-width:52ch}
.tiktok .btn{background:#fff;color:#0d2643;border-color:transparent}
.faq{max-width:780px}.faq details{background:var(--card);border:1.5px solid var(--edge);border-radius:16px;margin-bottom:10px;padding:0 18px}.faq summary{cursor:pointer;font-weight:700;font-size:18px;padding:16px 0;list-style:none;display:flex;justify-content:space-between;gap:12px}
.faq summary::after{content:"+";font-size:24px;line-height:1;color:var(--blue)}.faq details[open] summary::after{content:"−"}.faq summary::-webkit-details-marker{display:none}.faq p{margin:0 0 16px;color:var(--muted)}
.final{text-align:center;padding-block:56px 64px}.final h2{margin-bottom:18px}
footer{border-top:1.5px solid var(--edge);padding:26px 0 40px;color:var(--muted);font-size:14px}footer .wrap{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px}footer a{color:var(--muted)}
@media(max-width:560px){.nav a:not(.btn){display:none}.mapcard{aspect-ratio:1/1.08}.typing{font-size:16px}.btn.big{width:100%}.ctas .btn{flex:1 1 auto}}
@media(prefers-reduced-motion:reduce){.hk{animation:none;fill:var(--gold)}.caret{animation:none}html{scroll-behavior:auto}}
</style>'''

ICONS = {
    'top': '<svg viewBox="0 0 34 34" fill="none" stroke="var(--blue)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10 6h14v6a7 7 0 0 1-14 0zM10 9H5c0 5 3 7 6 7M24 9h5c0 5-3 7-6 7M17 19v5M12 29h10l-1-5h-8z"/></svg>',
    'badge': '<svg viewBox="0 0 34 34"><circle cx="17" cy="17" r="15" fill="var(--gold-soft)"/><g stroke="var(--gold-hot)" stroke-width="2.4" stroke-linecap="round"><path d="M17 3v3M17 28v3M3 17h3M28 17h3M7 7l2 2M25 25l2 2M7 27l2-2M25 9l2-2"/></g><circle cx="17" cy="17" r="6.5" fill="var(--gold)"/></svg>',
    'share': '<svg viewBox="0 0 34 34" fill="none" stroke="var(--blue)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="4" width="16" height="26" rx="3"/><path d="M17 11v9M13 15l4-4 4 4"/></svg>',
    'cloud': '<svg viewBox="0 0 34 34" fill="none" stroke="var(--blue)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10 25h15a6 6 0 0 0 0-12 8 8 0 0 0-15 2 5 5 0 0 0 0 10z"/><path d="M17 15v7M14 19l3 3 3-3"/></svg>',
    'brain': '<svg viewBox="0 0 34 34" fill="none" stroke="var(--blue)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M17 7v20M17 7a5 5 0 0 0-9 3 5 5 0 0 0-2 8 5 5 0 0 0 5 8 4 4 0 0 0 6 1M17 7a5 5 0 0 1 9 3 5 5 0 0 1 2 8 5 5 0 0 1-5 8 4 4 0 0 1-6 1"/></svg>',
    'map': '<svg viewBox="0 0 34 34" fill="none" stroke="var(--blue)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8l8-3 10 3 8-3v21l-8 3-10-3-8 3z"/><path d="M12 5v21M22 8v21"/></svg>',
}


def build_landing(*, K, KM, FK, by_f, FYLKER, fpath, SITE, HEAD, SUN, nb):
    year = FK.get('_', {}).get('aar', '')
    # ---- hero map ----
    rnd = random.Random(357)
    order = sorted(K, key=lambda k: k['c'][1])  # north to south
    paths = []
    xs, ys = [], []
    for k in K:
        d = simple_path(k['d'])
        if not d:
            continue
        b = k['b']
        xs += [b[0] / 4, b[2] / 4]; ys += [b[1] / 4, b[3] / 4]
        rank = order.index(k) / len(order)
        delay = -(9 * (1 - rank * .55 - rnd.random() * .25))
        hot = ' hot' if rnd.random() < .12 else ''
        paths.append(f'<path class="hk{hot}" style="--d:{delay:.2f}s" d="{d}"/>')
    pad = 20
    vb = f'{min(xs) - pad:.0f} {min(ys) - pad:.0f} {max(xs) - min(xs) + 2 * pad:.0f} {max(ys) - min(ys) + 2 * pad:.0f}'
    hero_map = f'<svg viewBox="{vb}" role="img" aria-label="Norgeskart der kommunene fylles med gult etter hvert som de blir funnet">{"".join(paths)}</svg>'

    # ---- daily challenge data (same rotation as the game) ----
    # Same order as FYLKER in the game (an array, since JS sorts integer-like object keys)
    fyl = [[fid, name, len(by_f[fid])] for fid, name in FYLKER.items()]

    # ---- fun facts: one striking fact from a spread of kommuner ----
    picks = ['5612', '0301', '1151', '3434', '5626', '4601', '1871', '5001', '1520', '3201', '1804', '4204']
    facts = ''
    for nr in picks:
        k = KM.get(nr); fx = FK.get(nr)
        if not k or not fx or not fx.get('ff'):
            continue
        ff = fx['ff']
        txt = next((t for t in ff if 'større enn' in t or 'nordligste' in t or 'hver' in t), ff[0])
        facts += f'<a class="fact" href="/{k["slug"]}"><small>{e(k["name"])} · {e(k["sub"])}</small><p>{e(txt)}</p></a>'
        if facts.count('class="fact"') >= 6:
            break
    chips = ''.join(f'<a href="{fpath(fid)}">{e(name)}</a>' for fid, name in FYLKER.items())

    faq = [
        ("Hvor mange kommuner er det i Norge?", f"Norge har 357 kommuner og 15 fylker etter regionreformen i 2024. I døgn kan du prøve å skrive inn alle sammen, eller ta ett fylke om gangen."),
        ("Er døgn gratis?", "Ja. døgn er gratis å spille, og du trenger ikke lage konto."),
        ("Trenger jeg en konto?", "Nei. Du kan spille med en gang uten konto. Lager du en gratis profil, kommer du med navnet ditt på topplistene, og fremgangen følger deg på mobil og PC."),
        ("Hva er døgnets utfordring?", "Hver dag får alle det samme fylket. Skriv inn så mange kommuner du kan, og se hvor du havner på dagens toppliste. Utfordringen byttes ved midnatt."),
        ("Hvordan lærer jeg meg alle kommunene?", "Start med ett fylke om gangen. døgn husker hvilke kommuner du glemmer, og «Øv smart» gir deg akkurat de du trenger å repetere."),
        ("Hvor kommer kartet og faktaene fra?", f"Kartet er fra Kartverket. Folketall og areal er fra SSB per 1. januar {year}, og øvrige fakta fra Wikidata og Wikipedia."),
    ]
    faq_html = ''.join(f'<details><summary>{e(q)}</summary><p>{e(a)}</p></details>' for q, a in faq)
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": "døgn", "url": SITE + "/", "inLanguage": "nb",
           "description": "Geografispill om Norges 357 kommuner og 15 fylker, med ny utfordring hvert døgn."},
          {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
              {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}]
    lds = ''.join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False).replace('<', '\\u003c') + '</script>' for x in ld)

    title = "døgn – kan du alle 357 kommunene i Norge? Gratis geografispill"
    desc = "Skriv inn alle Norges kommuner og fylker og se kartet fylles. Ny utfordring hvert døgn, toppliste og fakta om hver kommune. Gratis, uten konto."
    modes = [
        ('#dagens', '1', 'Døgnets utfordring', 'Samme fylke for alle i dag'),
        ('#fylker', '15', 'Fylkene', 'Den perfekte oppvarmingen'),
        ('#kommuner', '357', 'Alle kommunene', 'Den ultimate testen'),
        ('', '46', 'Ett fylke om gangen', 'Fra Oslo til Finnmark'),
        ('#tettsteder', '60', 'Tettstedene', 'De største byene og tettstedene'),
        ('#fjell', '50', 'Fjellene', 'Fra Galdhøpiggen til Stetind'),
        ('#innsjoer', '50', 'Innsjøene', 'Fra Mjøsa og nedover'),
        ('#oyer', '50', 'Øyene', 'Fra Hinnøya og nedover'),
        ('#party', '2+', 'Spill med venner', 'Lag et rom og konkurrer live'),
    ]
    modes_html = ''.join(f'<a class="mode" href="/spill{h}"><span class="n cond">{n}</span><b>{e(t)}</b><small>{e(s)}</small></a>' for h, n, t, s in modes)
    feats = [
        ('brain', 'Øv smart', 'døgn husker hvilke kommuner du glemmer, og gir deg dem igjen til de sitter.'),
        ('top', 'Topplister og poeng', 'Sjeldne kommuner gir mest poeng. Klatre på dagens, ukens og fylkets topplister.'),
        ('badge', 'Merker og ranger', 'Fra «Turist» til «Hele Norge». Hold døgnstreaken i live.'),
        ('share', 'Del resultatet', 'Ferdig 9:16-bilde til TikTok, Instagram og Snap.'),
        ('map', 'Fakta om alle kommunene', 'Kart, folketall og funfacts om hver kommune og hvert fylke.'),
        ('cloud', 'Lagre fremgangen', 'Spill på mobil og PC. Fremgangen følger deg med e-post.'),
    ]
    feats_html = ''.join(f'<div class="feat">{ICONS[i]}<h3>{e(t)}</h3><p>{e(p)}</p></div>' for i, t, p in feats)

    body = f'''<header class="wrap top"><a class="logo cond" href="/">{SUN}døgn</a><nav class="nav"><a href="#slik">Slik spiller du</a><a href="/kommuner">Kommuner</a><a href="#faq">Spørsmål</a><a class="btn gold sm" href="/spill">Spill nå</a></nav></header>
<main>
<div class="wrap hero">
  <div>
    <div class="kicker"><i></i>Gratis geografispill</div>
    <h1 class="cond">Kan du alle <em>357</em> kommunene i Norge?</h1>
    <p class="lead">Skriv inn navnene og se Norgeskartet fylles. Ny utfordring hvert døgn.</p>
    <div class="ctas"><a class="btn gold big" href="/spill">Spill gratis nå</a><a class="btn big" href="/spill#dagens">Døgnets utfordring</a></div>
    <div class="trust"><span>Ingen konto</span><span>Gratis</span><span>Mobil og PC</span></div>
  </div>
  <div class="mapcard">{hero_map}<div class="typing" aria-hidden="true"><span id="tw">Lom</span><span class="caret"></span><b id="tc">47 / 357</b></div></div>
</div>

<section class="wrap" id="dagens">
  <div class="daily"><div><div class="kicker"><i></i>Døgnets utfordring</div><h3 class="cond" id="dname">Et nytt fylke hver dag</h3><p id="dtxt">Alle får det samme fylket. Hvor mange kommuner klarer du?</p></div>
  <a class="btn gold big" href="/spill#dagens">Ta dagens utfordring</a></div>
</section>

<section class="wrap" id="slik">
  <h2 class="cond">Slik spiller du</h2><p class="sub">Det tar to minutter å komme i gang, og det er vanskelig å stoppe.</p>
  <div class="steps"><div class="step"><h3>Skriv et navn</h3><p>Ingen alternativer å velge mellom. Du må huske kommunen selv, men skrivefeil er lov.</p></div>
  <div class="step"><h3>Se kartet fylles</h3><p>Hver riktig kommune lyser gult på Norgeskartet. Glemte du noen? De vises til slutt.</p></div>
  <div class="step"><h3>Slå deg selv</h3><p>Prøv på tid, slå rekorden og klatre på topplista. Kom tilbake i morgen for et nytt fylke.</p></div></div>
</section>

<section class="wrap">
  <h2 class="cond">Velg utfordring</h2><p class="sub">Kommuner og fylker, eller tettsteder, fjell, innsjøer og øyer. Start rolig, eller gå rett på alle 357.</p>
  <div class="modes">{modes_html}</div>
</section>

<section class="wrap">
  <h2 class="cond">Mer enn et quiz</h2><p class="sub">Laget for å få deg til å lære, ikke bare gjette.</p>
  <div class="feats">{feats_html}</div>
</section>

<section class="wrap">
  <h2 class="cond">Visste du?</h2><p class="sub">Hver kommune har sin egen side med kart og funfacts.</p>
  <div class="facts">{facts}</div>
  <div class="chips">{chips}</div>
</section>

<section class="wrap">
  <div class="tiktok"><div><h2 class="cond">Norge i tall, på 60 sekunder</h2><p>døgn er laget av @tallenesnorge på TikTok, som lager grafiske faktavideoer om Norge. Følg for nye fakta, og test deg selv her.</p></div>
  <a class="btn big" href="https://www.tiktok.com/@tallenesnorge" rel="noopener">Følg @tallenesnorge</a></div>
</section>

<section class="wrap faq" id="faq"><h2 class="cond">Spørsmål og svar</h2>{faq_html}</section>

<section class="wrap final"><h2 class="cond">Hvor mange kan du?</h2><a class="btn gold big" href="/spill">Start spillet</a></section>
</main>
<footer><div class="wrap"><span>døgn · Kart: Kartverket (CC BY 4.0) · Fakta: SSB, Wikidata, Wikipedia</span><span><a href="/kommuner">Alle kommuner</a> · <a href="/spill#personvern">Personvern</a></span></div></footer>
<script>
(()=>{{
const R=["dagens","fylker","kommuner","personvern","ovelse","tettsteder","fjell","innsjoer","oyer","profil","topp","party"];
const toGame=()=>{{const h=decodeURIComponent(location.hash.slice(1));if(h&&(R.includes(h)||/^(k|f|fylke|u|topp|party)-/.test(h))){{location.replace("/spill#"+encodeURIComponent(h));return true}}return false}};
addEventListener("hashchange",toGame);if(toGame())return;
const F={json.dumps(fyl, ensure_ascii=False)};
const EPOCH=new Date(2026,11,1),dayNo=()=>Math.floor((new Date(new Date().toDateString())-EPOCH)/864e5)+1;
function dailyFylke(){{const c=F.map(f=>f[0]).filter(f=>f!=="03");const n=dayNo()-1,cyc=Math.floor(n/c.length);let s=(cyc+1)*9973%2147483647||1;for(let i=c.length-1;i>0;i--){{s=s*16807%2147483647;const j=s%(i+1);[c[i],c[j]]=[c[j],c[i]]}}return c[((n%c.length)+c.length)%c.length]}}
try{{const id=dailyFylke(),f=F.find(x=>x[0]===id);document.getElementById("dname").textContent=f[1];
const tick=()=>{{const t=new Date();t.setHours(24,0,0,0);const m=Math.max(0,Math.round((t-new Date())/6e4));document.getElementById("dtxt").innerHTML=`${{f[2]}} kommuner. Hvor mange klarer du? Nytt fylke om <span class="clock">${{Math.floor(m/60)}} t ${{m%60}} min</span>.`}};tick();setInterval(tick,30000)}}catch(e){{}}
if(matchMedia("(prefers-reduced-motion: reduce)").matches)return;
const names=["Lom","Kautokeino","Bergen","Utsira","Bodø","Røros","Tromsø","Vågå","Gamvik","Lillehammer","Træna","Ålesund"];let i=0,n=47;const w=document.getElementById("tw"),c=document.getElementById("tc");
setInterval(()=>{{i=(i+1)%names.length;n=n>=356?47:n+1;let s=names[i],k=0;w.textContent="";const t=setInterval(()=>{{w.textContent=s.slice(0,++k);if(k>=s.length){{clearInterval(t);c.textContent=n+" / 357"}}}},70)}},1800);
}})();
</script>'''
    og = (f'<link rel="canonical" href="{SITE}/"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">'
          f'<meta property="og:type" content="website"><meta property="og:url" content="{SITE}/"><meta property="og:locale" content="nb_NO"><meta property="og:image" content="{SITE}/og.png"><meta name="twitter:card" content="summary_large_image"><meta name="theme-color" content="#e4f1fd">')
    return f'{HEAD}<title>{e(title)}</title><meta name="description" content="{e(desc)}">{og}{lds}{CSS}</head><body>{body}</body></html>'
