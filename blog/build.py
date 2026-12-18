#!/usr/bin/env python3
"""Gerador do blog de brunobernardes.com.br.

Uso:
  python3 blog/build.py --mode test  --out site/blog-teste   # teste (noindex)
  python3 blog/build.py --mode final --out public            # versão final (raiz do domínio)

Lê blog/posts/*.md (front matter + Markdown) e blog/images/, escreve HTML estático.
"""
import argparse, glob, html, json, os, re, shutil, sys
from datetime import datetime
from email.utils import format_datetime
import yaml
from markdown_it import MarkdownIt

HERE = os.path.dirname(os.path.abspath(__file__))
PER_PAGE = 12
DOMAIN = "https://www.brunobernardes.com.br"
PIXEL_ID = "1051400768998712"
GTAG_ID = "GT-P828W48G"
CLARITY_ID = ""  # preencher com o ID do Microsoft Clarity do site
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]

ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["test", "final"], default="test")
ap.add_argument("--out", required=True)
args = ap.parse_args()
TEST = args.mode == "test"
OUT = os.path.abspath(args.out)
# Em teste, tudo mora em /blog-teste e os links do menu apontam para o site real.
BASE = "/blog-teste" if TEST else ""
SITE = DOMAIN if TEST else ""


def slugify(s):
    s = s.lower()
    for a, b in zip("áàâãäéèêëíìîïóòôõöúùûüç", "aaaaaeeeeiiiiooooouuuuc"):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def pt_date(d):
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def esc(s):
    return html.escape(str(s), quote=True)


# ---------- leitura dos posts ----------
md = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
posts = []
for f in glob.glob(os.path.join(HERE, "posts", "*.md")):
    t = open(f, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---\n(.*)", t, re.S)
    fm = yaml.safe_load(m.group(1))
    fm["date"] = datetime.strptime(str(fm["date"]), "%Y-%m-%d")
    fm["updated"] = datetime.strptime(str(fm.get("updated") or fm["date"].date()), "%Y-%m-%d")
    fm["body"] = m.group(2)
    fm["cats"] = fm.get("categories") or []
    posts.append(fm)
posts.sort(key=lambda p: p["date"], reverse=True)
slugs = {p["slug"] for p in posts}

# categorias
cats = {}
for p in posts:
    for c in p["cats"]:
        cats.setdefault(slugify(c), {"name": c, "posts": []})["posts"].append(p)

# ---------- links internos ----------
KNOWN = {"", "rolfing", "cursos", "blog", "sobre-bruno-bernardes", "yogaterapia",
         "mapadafascia", "jornada", "kuruntha", "transforme"}
# páginas antigas cujo conteúdo agora vive na landing /rolfing/
MOVED = {"depoimentos-rolfing", "o-que-e-rolfing", "perguntas-e-respostas-sobre-rolfing", "rolfing-tecnicas-e-metodo"}
broken_links = {}


def fix_links(body, slug):
    def rep(m):
        url = m.group(1)
        mm = re.match(r"https?://(?:www\.)?(?:brunobernardes|rolfingcombruno)\.com\.br/([^?#]*)(.*)", url)
        if not mm:
            return m.group(0)
        path = mm.group(1).strip("/")
        tail = mm.group(2)
        if path.startswith("blog/images/") or path.startswith("pages/"):
            return m.group(0)
        if path in slugs:
            return m.group(0).replace(url, f"{BASE}/{path}/{tail}")
        if path in MOVED:
            return m.group(0).replace(url, f"{SITE}/rolfing/")
        if path in KNOWN:
            return m.group(0).replace(url, f"{SITE}/{path}/{tail}" if path else f"{SITE}/{tail}")
        broken_links.setdefault(slug, set()).add(url)
        return m.group(0)
    body = re.sub(r'(?<=\]\()(https?://[^)\s]+)', lambda m: rep(m), body)
    body = re.sub(r'(?<=href=")(https?://[^"]+)', lambda m: rep(m), body)
    return body


# ---------- modelo de página ----------
CSS = """
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:#FFF1EA;color:#463A2E;font-family:"Raleway",system-ui,sans-serif;line-height:1.7;font-size:18px}
a{color:#BF4751;text-underline-offset:3px}
a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid #BF4751;outline-offset:3px}
.top{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid #DFC5A4}
.top-in{max-width:1440px;margin:0 auto;padding:16px clamp(24px,6.67vw,96px);display:flex;align-items:center;justify-content:space-between;gap:24px;flex-wrap:wrap}
.brand{display:flex;flex-direction:column;gap:2px;text-decoration:none;color:#463A2E}
.brand b{font-size:22px;font-weight:800;line-height:1.1}
.brand span{font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:#625E39}
.menu{display:flex;gap:28px;align-items:center;flex-wrap:wrap;font-size:16px;font-weight:600}
.menu a{color:#463A2E;text-decoration:none}
.menu a:hover,.menu a[aria-current]{color:#BF4751}
main{max-width:760px;margin:0 auto;padding:48px 24px 64px}
main.wide{max-width:1040px}
h1,h2,h3,h4{font-weight:800;line-height:1.2;color:#463A2E}
h1{font-size:clamp(32px,5vw,46px);margin:0 0 12px}
h2{font-size:30px;margin:2em 0 .5em}
h3{font-size:23px;margin:1.6em 0 .4em}
h4{font-size:19px;margin:1.4em 0 .3em}
.meta{font-size:15px;color:#625E39;font-weight:600;margin:0 0 32px}
.meta a{color:#625E39}
article img{max-width:100%;height:auto;border-radius:8px}
article iframe,article video{max-width:100%;border:0;border-radius:8px}
article iframe[src*="youtube"]{width:100%;aspect-ratio:16/9;height:auto}
article blockquote{margin:1.5em 0;padding:4px 0 4px 20px;border-left:4px solid #DFC5A4;color:#625E39}
article table{border-collapse:collapse;width:100%;font-size:16px}
article td,article th{border:1px solid #DFC5A4;padding:8px 10px;text-align:left}
article figure{margin:1.5em 0}
article figcaption{font-size:14px;color:#625E39}
.cards{display:grid;gap:20px;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));margin:32px 0}
.card{background:#fff;border:1px solid #DFC5A4;border-radius:12px;padding:22px 24px;text-decoration:none;color:#463A2E;display:flex;flex-direction:column;gap:8px}
.card:hover{border-color:#BF4751}
.card h2{font-size:21px;margin:0}
.card p{margin:0;font-size:16px;line-height:1.55}
.card small{font-size:13px;font-weight:700;color:#625E39;letter-spacing:.04em}
.cats{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 8px}
.cats a{font-size:14px;font-weight:700;color:#625E39;text-decoration:none;border:1px solid #DFC5A4;border-radius:999px;padding:4px 14px;background:#fff}
.cats a:hover,.cats a[aria-current]{background:#625E39;color:#FFF1EA;border-color:#625E39}
.pager{display:flex;gap:12px;justify-content:center;flex-wrap:wrap;margin:24px 0}
.pager a,.pager span{min-width:44px;min-height:44px;display:inline-flex;align-items:center;justify-content:center;padding:0 14px;border-radius:999px;border:1px solid #DFC5A4;background:#fff;color:#463A2E;text-decoration:none;font-weight:700;font-size:16px}
.pager span{background:#625E39;color:#FFF1EA;border-color:#625E39}
.search{margin:48px 0 0;padding-top:32px;border-top:1px solid #DFC5A4}
.search h2{margin:0 0 12px;font-size:22px}
.search input{width:100%;min-height:48px;border:1px solid #DFC5A4;border-radius:999px;padding:0 20px;font:inherit;font-size:17px;background:#fff;color:#463A2E}
.search ul{list-style:none;padding:0;margin:16px 0 0;display:grid;gap:10px}
.search li a{font-weight:700}
.search li small{display:block;color:#625E39;font-size:14px;font-weight:600}
.cta{margin:48px 0 0;background:#625E39;color:#FFF1EA;border-radius:16px;padding:28px 28px}
.cta h2{color:#FFF1EA;margin:0 0 8px;font-size:24px}
.cta p{margin:0 0 16px}
.btn{display:inline-flex;align-items:center;min-height:44px;padding:0 24px;background:#BF4751;color:#FFF1EA;font-weight:700;border-radius:999px;text-decoration:none}
.btn:hover{background:#993941;color:#FFF1EA}
footer{background:#463A2E;color:#FFF1EA;font-size:15px}
.foot-in{max-width:1440px;margin:0 auto;padding:32px clamp(24px,6.67vw,96px);display:flex;gap:24px;justify-content:space-between;flex-wrap:wrap}
footer a{color:#FFF1EA}
@media (max-width:640px){body{font-size:17px}.menu{gap:18px}}
"""

SEARCH_JS = """
(function(){var i=document.getElementById('q'),o=document.getElementById('res'),d=null;
function norm(s){return s.toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'')}
function run(){var q=norm(i.value.trim());o.innerHTML='';if(q.length<2)return;
var w=q.split(/\\s+/),r=d.filter(function(p){var h=norm(p.t+' '+p.d);return w.every(function(x){return h.indexOf(x)>-1})}).slice(0,20);
if(!r.length){o.innerHTML='<li>Nenhum texto encontrado.</li>';return}
r.forEach(function(p){var li=document.createElement('li'),a=document.createElement('a');a.href=p.u;a.textContent=p.t;var s=document.createElement('small');s.textContent=p.c;li.appendChild(a);li.appendChild(s);o.appendChild(li)})}
i.addEventListener('input',function(){if(d){run();return}
fetch('%BASE%/blog/search.json').then(function(r){return r.json()}).then(function(j){d=j;run()})});})();
"""


def head_tags():
    tags = f"""<script async src="https://www.googletagmanager.com/gtag/js?id={GTAG_ID}"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','{GTAG_ID}');</script>
<script>!function(f,b,e,v,n,t,s){{if(f.fbq)return;n=f.fbq=function(){{n.callMethod?n.callMethod.apply(n,arguments):n.queue.push(arguments)}};if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}}(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');fbq('init','{PIXEL_ID}');fbq('track','PageView');</script>"""
    if CLARITY_ID:
        tags += f"""
<script>(function(c,l,a,r,i,t,y){{c[a]=c[a]||function(){{(c[a].q=c[a].q||[]).push(arguments)}};t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y)}})(window,document,"clarity","script","{CLARITY_ID}");</script>"""
    return tags


def page(title, desc, path, body, *, og_image=None, kind="website", nav_blog=True, extra_head=""):
    canon = f"{DOMAIN}{path}"
    robots = '<meta name="robots" content="noindex,nofollow">' if TEST else ""
    img = f'<meta property="og:image" content="{esc(DOMAIN + og_image)}">' if og_image else ""
    nav = f"""<a href="{SITE}/">Início</a>
<a href="{SITE}/rolfing/">Atendimento</a>
<a href="{SITE}/cursos/">Cursos</a>
<a href="{BASE}/blog/" {'aria-current="page"' if nav_blog else ''}>Conteúdo</a>
<a href="{SITE}/sobre-bruno-bernardes/">Sobre</a>"""
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{robots}
<link rel="canonical" href="{esc(canon)}">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="{kind}"><meta property="og:url" content="{esc(canon)}"><meta property="og:locale" content="pt_BR">{img}
<link rel="alternate" type="application/rss+xml" title="Bruno Bernardes" href="{BASE}/feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Raleway:wght@500;600;700;800&display=swap" rel="stylesheet">
<style>{CSS}</style>
{head_tags()}
{extra_head}
</head><body>
<header class="top"><div class="top-in">
<a class="brand" href="{SITE}/"><b>Bruno Bernardes</b><span>Rolfing e Motricidade Humana</span></a>
<nav class="menu" aria-label="Menu do site">{nav}</nav>
</div></header>
{body}
<footer><div class="foot-in">
<div><b>Bruno Bernardes</b><br>Rolfing e Motricidade Humana</div>
<div><a href="https://www.instagram.com/brunobernardes.mov">Instagram @brunobernardes.mov</a><br>
<a href="https://www.youtube.com/@brunobernardes-mov">YouTube @brunobernardes-mov</a></div>
</div></footer>
</body></html>"""


def search_box():
    return f"""<section class="search" aria-labelledby="busca"><h2 id="busca">Buscar nos textos</h2>
<label for="q" class="sr" style="position:absolute;left:-9999px">Buscar</label>
<input id="q" type="search" placeholder="Digite um assunto, como joelho, postura ou respiração" autocomplete="off">
<ul id="res" aria-live="polite"></ul></section>
<script>{SEARCH_JS.replace('%BASE%', BASE)}</script>"""


def cat_chips(current=None):
    items = [f'<a href="{BASE}/blog/" {"aria-current=page" if current is None else ""}>Todos</a>']
    for s, c in sorted(cats.items(), key=lambda kv: -len(kv[1]["posts"])):
        items.append(f'<a href="{BASE}/blog/categoria/{s}/" {"aria-current=page" if current == s else ""}>{esc(c["name"])}</a>')
    return '<div class="cats">' + "".join(items) + "</div>"


def card(p):
    d = (p.get("description") or "").strip()
    return f"""<a class="card" href="{BASE}/{p['slug']}/"><small>{pt_date(p['date'])} · {esc(', '.join(p['cats']))}</small><h2>{esc(p['title'])}</h2><p>{esc(d)}</p></a>"""


def write(path, content):
    if BASE and path.startswith(BASE + "/"):
        path = path[len(BASE):]
    full = os.path.join(OUT, path.lstrip("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w", encoding="utf-8").write(content)


# ---------- limpar saída ----------
if os.path.isdir(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)
shutil.copytree(os.path.join(HERE, "images"), os.path.join(OUT, "blog", "images"))

# ---------- listas ----------
def paginate(items, url_of, title, desc, head, current=None):
    n = max(1, -(-len(items) // PER_PAGE))
    for i in range(1, n + 1):
        chunk = items[(i - 1) * PER_PAGE: i * PER_PAGE]
        pager = ""
        if n > 1:
            links = []
            for j in range(1, n + 1):
                links.append(f'<span aria-current="page">{j}</span>' if j == i else f'<a href="{url_of(j)}">{j}</a>')
            pager = '<nav class="pager" aria-label="Páginas">' + "".join(links) + "</nav>"
        body = f"""<main class="wide"><h1>{esc(head)}</h1>{cat_chips(current)}
<div class="cards">{''.join(card(p) for p in chunk)}</div>{pager}{search_box()}</main>"""
        t = title + (f" — página {i}" if i > 1 else "")
        path = url_of(i)
        write(path + "index.html", page(t, desc, path, body))


paginate(posts, lambda j: f"{BASE}/blog/" if j == 1 else f"{BASE}/blog/pagina/{j}/",
         "Conteúdo | Bruno Bernardes", "Textos de Bruno Bernardes sobre Rolfing, movimento, postura e yoga.",
         "Conteúdo")
for s, c in cats.items():
    paginate(c["posts"], lambda j, s=s: f"{BASE}/blog/categoria/{s}/" if j == 1 else f"{BASE}/blog/categoria/{s}/pagina/{j}/",
             f"{c['name']} | Bruno Bernardes", f"Textos sobre {c['name']} de Bruno Bernardes.", c["name"], current=s)

# ---------- posts ----------
for p in posts:
    body_md = fix_links(p["body"], p["slug"])
    content = md.render(body_md)
    cat_links = ", ".join(f'<a href="{BASE}/blog/categoria/{slugify(c)}/">{esc(c)}</a>' for c in p["cats"])
    upd = f" · atualizado em {pt_date(p['updated'])}" if p["updated"].date() > p["date"].date() else ""
    desc = (p.get("description") or "").strip()
    cover = (f'<img src="{BASE}{p["image"]}" alt="" style="width:100%;margin:0 0 32px">'
             if p.get("image") and str(p["image"]).startswith("/") else "")
    art = f"""<main><article><h1>{esc(p['title'])}</h1>
<p class="meta">{pt_date(p['date'])}{upd} · {cat_links}</p>
{cover}{content}</article>
<aside class="cta"><h2>Quer conversar sobre o seu caso?</h2><p>Conheça como são as sessões de Rolfing em São Paulo.</p><a class="btn" href="{SITE}/rolfing/">Ver o atendimento</a></aside>
{search_box()}</main>"""
    ld = json.dumps({"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
                     "datePublished": p["date"].strftime("%Y-%m-%d"), "dateModified": p["updated"].strftime("%Y-%m-%d"),
                     "author": {"@type": "Person", "name": "Bruno Bernardes"}}, ensure_ascii=False)
    og = p["image"] if p.get("image") and str(p["image"]).startswith("/") else None
    if og:
        og = BASE + og
    write(f"{BASE}/{p['slug']}/index.html",
          page(f"{p['title']} | Bruno Bernardes", desc, f"{BASE}/{p['slug']}/", art, og_image=og, kind="article",
               nav_blog=True, extra_head=f'<script type="application/ld+json">{ld}</script>'))

# ---------- busca, sitemap, feed, robots ----------
write("blog/search.json", json.dumps([{"t": p["title"], "d": p.get("description") or "", "u": f"{BASE}/{p['slug']}/",
                                       "c": pt_date(p["date"])} for p in posts], ensure_ascii=False))
urls = [f"{DOMAIN}{BASE}/blog/"] + [f"{DOMAIN}{BASE}/blog/categoria/{s}/" for s in cats] + \
       [f"{DOMAIN}{BASE}/{p['slug']}/" for p in posts]
write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
      "\n".join(f"<url><loc>{u}</loc></url>" for u in urls) + "\n</urlset>")
items = "".join(f"<item><title>{esc(p['title'])}</title><link>{DOMAIN}{BASE}/{p['slug']}/</link>"
                f"<guid>{DOMAIN}{BASE}/{p['slug']}/</guid><pubDate>{format_datetime(p['date'].replace(hour=12))}</pubDate>"
                f"<description>{esc(p.get('description') or '')}</description></item>" for p in posts[:30])
write("feed.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Bruno Bernardes</title>'
      f"<link>{DOMAIN}{BASE}/blog/</link><description>Rolfing e Motricidade Humana</description><language>pt-BR</language>{items}</channel></rss>")
write("robots.txt", "User-agent: *\nDisallow: /\n" if TEST else f"User-agent: *\nAllow: /\nSitemap: {DOMAIN}/sitemap.xml\n")

print(f"{len(posts)} posts, {len(cats)} categorias -> {OUT}")
if broken_links:
    print("Links internos para textos que não existem mais:")
    for s, u in sorted(broken_links.items()):
        for x in sorted(u):
            print(f"  {s}: {x}")
