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
ROOT = BASE  # onde moram Início, Cursos e Sobre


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
CAT_DESC = {"rolfing": "Textos sobre Rolfing de Bruno Bernardes: o que é o método, como são as sessões, para quem é indicado, postura, dor e movimento.", "yoga": "Textos sobre Yoga de Bruno Bernardes: prática, estudos científicos, yoga terapêutico e a relação do yoga com o corpo e o movimento."}
cats = {}
for p in posts:
    for c in p["cats"]:
        cats.setdefault(slugify(c), {"name": c, "posts": []})["posts"].append(p)

# ---------- links internos ----------
KNOWN = {"", "rolfing", "cursos", "blog", "sobre-bruno-bernardes", "yogaterapia",
         "mapadafascia", "jornada", "kuruntha", "transforme"}
# páginas antigas cujo conteúdo agora vive na landing /rolfing/
MOVED = {"depoimentos-rolfing", "perguntas-e-respostas-sobre-rolfing", "rolfing-tecnicas-e-metodo"}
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
        if path in MOVED and path not in slugs:
            return m.group(0).replace(url, f"{SITE}/rolfing/")
        if path in KNOWN:
            return m.group(0).replace(url, f"{SITE}/{path}/{tail}" if path else f"{SITE}/{tail}")
        broken_links.setdefault(slug, set()).add(url)
        return m.group(0)
    body = re.sub(r'(?<=\]\()(https?://[^)\s]+)', lambda m: rep(m), body)
    body = re.sub(r'(?<=href=")(https?://[^"]+)', lambda m: rep(m), body)
    return body


# ---------- dados estruturados: quem é o autor ----------
PERSON_ID = "https://www.brunobernardes.com.br/#bruno"
PERSON_URL = "https://www.brunobernardes.com.br/sobre-bruno-bernardes/"
SAME_AS = ["https://www.instagram.com/brunobernardes.mov",
           "https://www.youtube.com/@brunobernardes-mov",
           "https://br.linkedin.com/in/brunobernardes-mov",
           "https://www.doctoralia.com.br/perfil/bruno-bernardes-2",
           "https://rolfing.com.br/rolfista/bruno-bernardes-rolfing-estrutural-e-movimento/",
           "https://rolfing.com.br/rolfista/bruno-bernardes-rolfing-estrutural-e-movimento-2/",
           "https://rolfing.com.br/rolfista/bruno-bernardes-rolfing-estrutural-e-movimento-2-2/"]


def org(name, url=None):
    return {"@type": "Organization", "name": name, **({"url": url} if url else {})}


def credential(name, by, year=None):
    c = {"@type": "EducationalOccupationalCredential", "name": name, "recognizedBy": org(by)}
    if year:
        c["dateCreated"] = year
    return c


# referência curta (posts) e ficha completa (/sobre-bruno-bernardes/ e /rolfing/)
AUTHOR = {"@type": "Person", "@id": PERSON_ID, "name": "Bruno Bernardes", "url": PERSON_URL,
          "jobTitle": "Rolfista", "sameAs": SAME_AS}
PERSON = {**AUTHOR,
          "image": "https://www.brunobernardes.com.br/img/bruno-retrato.jpg",
          "description": "Rolfista em São Paulo, especialista em Fisiologia e Biomecânica do aparelho locomotor e educador do movimento há mais de 15 anos.",
          "knowsLanguage": "pt-BR",
          "knowsAbout": ["Rolfing", "Integração Estrutural", "Fáscia", "Postura", "Biomecânica", "Educação do movimento",
                         "Motricidade Humana", "Yoga"],
          "hasCredential": [
              credential("Certificação em Rolfing Estrutural e Movimento", "Rolf Institute", "2017"),
              credential("Especialização em Fisiologia e Biomecânica do Aparelho Locomotor",
                         "Instituto de Ortopedia e Traumatologia do Hospital das Clínicas da FMUSP", "2013")],
          "memberOf": org("Associação Brasileira de Rolfing", "https://rolfing.com.br/"),
          "workLocation": [{"@id": f"https://www.brunobernardes.com.br/rolfing/#{u}"}
                           for u in ("market-place", "moema", "vila-madalena")]}


def ld_script(obj):
    return ('<script type="application/ld+json">'
            + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + "</script>")


def post_ld(p, desc, url, image):
    """Textos de outra pessoa levam autor: no cabeçalho do .md; o Bruno entra como tradutor quando for o caso."""
    d = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"], "url": url,
         "mainEntityOfPage": url, "inLanguage": "pt-BR",
         "datePublished": p["date"].strftime("%Y-%m-%d"), "dateModified": p["updated"].strftime("%Y-%m-%d")}
    if desc:
        d["description"] = desc
    if image:
        d["image"] = image
    other = p.get("autor")
    if other:
        d["author"] = {"@type": p.get("autor_tipo") or "Person", "name": other}
        if p.get("traducao"):
            d["translator"] = AUTHOR
    else:
        d["author"] = AUTHOR
    d["publisher"] = AUTHOR
    return d


# ---------- modelo de página ----------
CSS = """
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{--bbp:max(clamp(24px,6.67vw,96px),calc((100% - 1440px)/2 + clamp(24px,6.67vw,96px)));margin:0;background:#FFF1EA;color:#463A2E;font-family:"Raleway",system-ui,sans-serif;line-height:1.7;font-size:18px}
a{color:#BF4751;text-underline-offset:3px}
a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid #BF4751;outline-offset:3px}
.bb-top{background:#fff;display:flex;flex-wrap:wrap;gap:16px 40px;align-items:center;justify-content:space-between;padding:48px var(--bbp) 28px}
.bb-brand{display:flex;flex-direction:column;gap:2px}
.bb-brand a{font-size:22px;font-weight:700;color:#463A2E;text-decoration:none}
.bb-brand span{font-size:14px;font-weight:600;color:#204959}
.bb-nav{display:flex;flex-wrap:wrap;gap:12px 32px;font-size:17px;font-weight:600}
.bb-nav a{color:#463A2E;text-decoration:none}
.bb-nav a:hover,.bb-brand a:hover{opacity:.7}
.bb-nav a.on{color:#BF4751;font-weight:800}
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
.backs{margin:0 0 20px;font-size:16px;font-weight:700}.backs a{color:#BF4751;text-decoration:none}.backs a:hover{text-decoration:underline}.backs.top{margin:8px 0 24px}
.postnav{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:48px 0 20px}
.pn{display:flex;flex-direction:column;gap:6px;padding:18px 22px;background:#fff;border:1px solid #DFC5A4;border-radius:12px;text-decoration:none;color:#463A2E}
.pn:hover{border-color:#BF4751}.pn small{font-size:13px;font-weight:700;color:#BF4751}.pn span{font-size:17px;font-weight:700;line-height:1.35}.pn-r{text-align:right}
@media(max-width:640px){.postnav{grid-template-columns:1fr}.pn-r{text-align:left}}
.card{padding:0 0 28px;overflow:hidden}.card>*:not(.th){margin-left:24px;margin-right:24px}.card>small{margin-top:6px}
.card .th{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;background:#FFF1EA}
.card .th.ph{display:flex;align-items:center;justify-content:center;color:#BF4751;font-weight:800;font-size:20px;text-align:center;padding:16px}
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


def site_nav(current):
    items = [("inicio", f"{ROOT}/", "Início"), ("atendimento", f"{SITE}/rolfing/", "Atendimento"),
             ("cursos", f"{ROOT}/cursos/", "Cursos"), ("conteudo", f"{BASE}/blog/", "Conteúdos"),
             ("sobre", f"{ROOT}/sobre-bruno-bernardes/", "Sobre")]
    return "".join(f'<a href="{u}"{" class=on" if k == current else ""}>{t}</a>' for k, u, t in items)


ICON = (f'<link rel="icon" type="image/png" sizes="32x32" href="{BASE}/img/favicon-32.png">'
        f'<link rel="icon" type="image/png" sizes="512x512" href="{BASE}/img/icone.png">'
        f'<link rel="apple-touch-icon" href="{BASE}/img/apple-touch-icon.png">')


def page(title, desc, path, body, *, og_image=None, kind="website", nav_blog=True, extra_head="", current="conteudo"):
    canon = f"{DOMAIN}{path}"
    robots = '<meta name="robots" content="noindex,nofollow">' if TEST else ""
    img = f'<meta property="og:image" content="{esc(DOMAIN + og_image)}">' if og_image else ""
    nav = site_nav(current)
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{robots}
{ICON}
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
<header class="bb-top"><div class="bb-brand"><a href="{ROOT}/">Bruno Bernardes</a><span>Rolfing e Motricidade Humana</span></div>
<nav class="bb-nav" aria-label="Menu do site">{nav}</nav></header>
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
    im = p.get("image")
    if im and str(im).startswith("/"):
        th = f'<img class="th" src="{BASE}{im}" alt="" loading="lazy">'
    else:
        th = f'<span class="th ph">{esc(p["cats"][0] if p["cats"] else "Bruno Bernardes")}</span>'
    return f"""<a class="card" href="{BASE}/{p['slug']}/">{th}<small>{pt_date(p['date'])} · {esc(', '.join(p['cats']))}</small><h2>{esc(p['title'])}</h2><p>{esc(d)}</p></a>"""


YT_IFRAME = re.compile(r'<iframe\b[^>]*?src="https://www\.youtube\.com/embed/([A-Za-z0-9_-]+)[^"]*"[^>]*>', re.I)
VIDEO_FALLBACK_DATE = "2026-12-18"  # data de publicação do site; ajustar se souber a data real do upload no YouTube


def add_video_ld(content):
    """Dados estruturados VideoObject (com thumbnailUrl) para cada vídeo do YouTube incorporado na página.
    Sem isso o Search Console avisa 'Nenhum URL de miniatura enviado'."""
    if "</head>" not in content:
        return content
    vids, seen = [], set()
    for m in YT_IFRAME.finditer(content):
        vid = m.group(1)
        if vid in seen:
            continue
        seen.add(vid)
        t = re.search(r'title="([^"]*)"', m.group(0))
        name = html.unescape(t.group(1)) if t else "Vídeo"
        dp = re.search(r'"datePublished":\s*"(\d{4}-\d{2}-\d{2})"', content)
        vids.append({"@context": "https://schema.org", "@type": "VideoObject", "name": name,
                     "description": name + " – Bruno Bernardes.",
                     "thumbnailUrl": [f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"],
                     "uploadDate": dp.group(1) if dp else VIDEO_FALLBACK_DATE,
                     "embedUrl": f"https://www.youtube.com/embed/{vid}",
                     "contentUrl": f"https://www.youtube.com/watch?v={vid}"})
    if not vids:
        return content
    tags = "".join('<script type="application/ld+json">' + json.dumps(v, ensure_ascii=False) + "</script>" for v in vids)
    return content.replace("</head>", tags + "</head>", 1)


def write(path, content):
    content = add_video_ld(content)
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
        write(path + "index.html", page(t, desc, path, body, og_image="/img/bruno-ensaio.jpg"))


paginate(posts, lambda j: f"{BASE}/blog/" if j == 1 else f"{BASE}/blog/pagina/{j}/",
         "Conteúdos | Bruno Bernardes", "Textos de Bruno Bernardes sobre Rolfing, postura, dor, movimento e yoga: como o método funciona, quantas sessões são necessárias e para quem é indicado.",
         "Conteúdos")
for s, c in cats.items():
    paginate(c["posts"], lambda j, s=s: f"{BASE}/blog/categoria/{s}/" if j == 1 else f"{BASE}/blog/categoria/{s}/pagina/{j}/",
             f"{c['name']} | Bruno Bernardes", CAT_DESC.get(s, f"Textos sobre {c['name']} de Bruno Bernardes."), c["name"], current=s)

# ---------- posts ----------
def post_nav(p):
    c0 = slugify(p["cats"][0]) if p["cats"] else None
    lst = cats[c0]["posts"] if c0 in cats else posts
    i = next(k for k, q in enumerate(lst) if q["slug"] == p["slug"])
    newer = lst[i - 1] if i > 0 else None
    older = lst[i + 1] if i + 1 < len(lst) else None
    cname = cats[c0]["name"] if c0 in cats else "Conteúdos"
    def box(q, lab, cls):
        return (f'<a class="pn {cls}" href="{BASE}/{q["slug"]}/"><small>{lab}</small><span>{esc(q["title"])}</span></a>' if q else '<span></span>')
    return (f'<nav class="postnav" aria-label="Outros textos">{box(newer, "← Mais recente em " + cname, "pn-l")}{box(older, "Mais antigo em " + cname + " →", "pn-r")}</nav>'
            f'<p class="backs"><a href="{BASE}/blog/categoria/{c0}/">← Todos os textos de {esc(cname)}</a> · <a href="{BASE}/blog/">Todos os conteúdos</a></p>')


for p in posts:
    body_md = fix_links(p["body"], p["slug"])
    content = md.render(body_md)
    cat_links = ", ".join(f'<a href="{BASE}/blog/categoria/{slugify(c)}/">{esc(c)}</a>' for c in p["cats"])
    upd = f" · atualizado em {pt_date(p['updated'])}" if p["updated"].date() > p["date"].date() else ""
    desc = (p.get("description") or "").strip()
    cover = (f'<img src="{BASE}{p["image"]}" alt="" style="width:100%;margin:0 0 32px">'
             if p.get("image") and str(p["image"]).startswith("/") else "")
    art = f"""<main><p class="backs top"><a href="{BASE}/blog/">← Voltar aos textos</a></p><article><h1>{esc(p['title'])}</h1>
<p class="meta">{pt_date(p['date'])}{upd} · {cat_links}</p>
{cover}{content}</article>
{post_nav(p)}
<aside class="cta"><h2>Quer conversar sobre o seu caso?</h2><p>Conheça como são as sessões de Rolfing em São Paulo.</p><a class="btn" href="{SITE}/rolfing/">Ver o atendimento</a></aside>
{search_box()}</main>"""
    og = p["image"] if p.get("image") and str(p["image"]).startswith("/") else None
    if og:
        og = BASE + og
    write(f"{BASE}/{p['slug']}/index.html",
          page(f"{p['title']} | Bruno Bernardes", desc, f"{BASE}/{p['slug']}/", art, og_image=og, kind="article",
               nav_blog=True, extra_head=ld_script(post_ld(p, desc, f"{DOMAIN}{BASE}/{p['slug']}/", DOMAIN + og if og else None))))

# ---------- páginas: Início, Cursos, Sobre ----------
PAGES_CSS = """
.bb{color:#463A2E}
.bb a.bb-btn{align-self:flex-start;display:inline-block;padding:14px 26px;border-radius:999px;background:#FFF1EA;color:#463A2E;font-size:17px;font-weight:700;text-decoration:none}
.bb a.bb-btn:hover{opacity:.92;color:#463A2E}
.bb-sec{padding:56px var(--bbp) 24px}
.bb-label{margin:0 0 20px;font-size:14px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:#204959}
.bb-h1{margin:0 0 20px;font-size:clamp(40px,6vw,66px);line-height:1.05;font-weight:800;color:#463A2E;max-width:880px}
.bb-lead{margin:0;max-width:620px;font-size:22px;line-height:1.5;font-weight:500}
.bb-cards{display:flex;flex-wrap:wrap;gap:24px}
.bb-card{flex:1 1 420px;min-height:300px;padding:40px;border-radius:16px;background:#BF4751;color:#FFF1EA;display:flex;flex-direction:column;justify-content:space-between;gap:28px}
.bb-card .l{margin:0 0 14px;font-size:13px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:#FFF1EA}
.bb-card h2{margin:0 0 14px;font-size:36px;line-height:1.1;font-weight:800;color:#DFC5A4}
.bb-card p.t{margin:0;max-width:440px;font-size:19px;line-height:1.5;font-weight:500;color:#FFF1EA}
.bb-courses{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:24px}
.bb-courses .bb-card{grid-column:span 2;flex:none;padding:32px}
.bb-courses .bb-card:nth-child(n+4){grid-column:span 3}
.bb-courses .bb-card h2{font-size:clamp(26px,2.6vw,32px)}
@media(max-width:900px){.bb-courses .bb-card,.bb-courses .bb-card:nth-child(n+4){grid-column:span 3}}
@media(max-width:640px){.bb-courses .bb-card,.bb-courses .bb-card:nth-child(n+4){grid-column:1/-1}}
.bb-box{padding:48px;border-radius:16px;background:#204959;color:#FFF1EA;display:flex;flex-wrap:wrap;gap:24px 48px;align-items:center;justify-content:space-between}
.bb-box h2{margin:0 0 12px;font-size:34px;line-height:1.15;font-weight:800;color:#FFF1EA;max-width:600px}
.bb-box p{margin:0;font-size:20px;line-height:1.5;font-weight:500;color:#FFF1EA}
.bb-box .bb-btn{padding:16px 28px!important;font-size:18px!important}
.bb-box .bb-btns{display:flex;flex-wrap:wrap;gap:16px}
.bb-hero{display:flex;flex-wrap:wrap;gap:40px 72px;align-items:center}
.bb-hero .a{flex:1 1 480px}
.bb-hero img{flex:1 1 340px;max-width:440px;width:100%;height:440px;object-fit:cover;border-radius:16px}
.bb-text{max-width:820px;font-size:20px;line-height:1.65;font-weight:500}
.bb-text h2{margin:0 0 24px;font-size:32px;line-height:1.2;font-weight:800}
.bb-text p{margin:0 0 24px}
.bb-text strong{font-weight:800}
.bb-text img{border-radius:12px;height:auto;max-width:100%}
.bb-text img.r{float:right;width:260px;margin:6px 0 16px 32px}
.bb-text img.lf{float:left;width:210px;margin:6px 32px 16px 0}
.bb-text:after{content:"";display:table;clear:both}
.bb-home-cards .bb-card{min-height:340px;padding:44px}
.bb-home-cards .bb-card-a{background:#204959}
.bb-home-cards .bb-card h2{font-size:clamp(30px,4vw,44px);color:#FFF1EA}
.bb-home-cards .bb-card p.t{font-size:20px}
.bb-recent-head{padding:0 var(--bbp);display:flex;flex-wrap:wrap;gap:12px 24px;align-items:baseline;justify-content:space-between;margin:40px 0 24px}
.bb-recent-head h2{font-size:36px;line-height:1.1;font-weight:800;margin:0}
.bb-recent-head a{font-size:18px;font-weight:700;color:#204959;text-decoration:none}
.bb-recent-head a:hover{text-decoration:underline}
.bb-recent{list-style:none;padding:0 var(--bbp) 56px;margin:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:32px 24px}
@media(max-width:900px){.bb-recent{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){.bb-recent{grid-template-columns:minmax(0,1fr)}}
.bb-recent a{text-decoration:none;color:#463A2E;font-weight:700;font-size:20px;line-height:1.25}
.bb-recent a:hover span{text-decoration:underline}
.bb-recent img{width:100%;height:220px;object-fit:cover;border-radius:12px;display:block;margin:0 0 14px}
@media(max-width:640px){.bb-card{padding:28px}.bb-card h2{font-size:30px}.bb-box{padding:28px}.bb-text img.r,.bb-text img.lf{float:none;display:block;margin:0 0 20px;width:100%}.bb-hero img{height:320px}}
"""


def site_page(title, desc, path, body, current, og_image=None, extra_head=""):
    return page(title, desc, path, f'<div class="bb"><style>{PAGES_CSS}</style>{body}</div>', current=current, og_image=og_image, extra_head=extra_head)


def course_link(slug):
    return f"{SITE}/{slug}/"


latest = [p for p in posts if p.get("image") and str(p["image"]).startswith("/")][:6]
recent = "".join(
    f'<li><a href="{BASE}/{p["slug"]}/"><img src="{BASE}{p["image"]}" alt="" loading="lazy"><span>{esc(p["title"])}</span></a></li>'
    for p in latest)
home = f"""<div style="background:#FFF1EA;padding:56px var(--bbp) 40px">
<p class="bb-label">Rolfing® e Motricidade Humana</p>
<h1 class="bb-h1">Mais autonomia para o seu corpo.</h1>
<p class="bb-lead" style="margin-bottom:40px">Atendimento presencial em São Paulo e cursos online.<br>Por onde você quer começar?</p>
<div class="bb-cards bb-home-cards">
<div class="bb-card bb-card-a"><div><p class="l">Atendimento</p><h2>Quero atendimento em São Paulo</h2><p class="t">Sessões presenciais no Brooklin, Moema e na Vila Madalena.</p></div><a class="bb-btn" href="{SITE}/rolfing/">Ver como funciona →</a></div>
<div class="bb-card"><div><p class="l">Cursos</p><h2>Quero estudar com você</h2><p class="t">Cursos online sobre fáscia e educação do movimento.</p></div><a class="bb-btn" href="{ROOT}/cursos/">Conhecer os cursos →</a></div>
</div></div>
<div class="bb-recent-head"><h2>Textos recentes</h2><a href="{BASE}/blog/">Ver todos os artigos →</a></div>
<ul class="bb-recent">{recent}</ul>"""
write(f"{ROOT}/index.html", site_page("Bruno Bernardes | Rolfing e Motricidade Humana",
      "Atendimento de Rolfing em São Paulo (Brooklin, Moema e Vila Madalena) e cursos online sobre fáscia, yoga e educação do movimento com Bruno Bernardes.", f"{ROOT}/", home, "inicio", og_image="/img/bruno-atendimento.jpg"))

COURSES = [("Para profissionais do movimento", "O Mapa da Fáscia", "Um panorama para entender a fáscia em um único curso.", "mapadafascia"),
           ("Para praticantes e professores de yoga", "Yogaterapia Fascial", "O corpo explorado pela ciência do tecido fascial.", "yogaterapia"),
           ("Para praticantes e professores de yoga", "Yoga Kuruntha", "Mais de 40 aulas para praticar e ensinar com segurança, com Adriana Camargo.", "kuruntha"),
           ("Para profissionais da saúde", "Jornada do Paciente", "Crescimento sustentável para o seu consultório.", "jornada"),
           ("Para professores de yoga", "Transforme Suas Aulas", "Mais repertório, métodos criativos e base teórica para as suas aulas.", "transforme")]
cards = "".join(f'<article class="bb-card"><div><p class="l">{l}</p><h2>{n}</h2><p class="t">{t}</p></div><a class="bb-btn" href="{course_link(sl)}">Saber mais →</a></article>'
                for l, n, t, sl in COURSES)
cursos = f"""<section class="bb-sec" style="padding-top:56px"><p class="bb-label">Cursos online</p><h1 class="bb-h1">Estude o corpo em movimento.</h1><p class="bb-lead">Cinco cursos sobre fáscia, yoga e o cuidado com as pessoas. Escolha o que combina com o seu trabalho.</p></section>
<section class="bb-sec"><div class="bb-courses">{cards}</div></section>
<section class="bb-sec" style="padding-bottom:48px"><div class="bb-box"><div><h2>Mora em São Paulo?</h2><p>Atendo presencialmente no Brooklin, Moema e na Vila Madalena.</p></div><a class="bb-btn" href="{SITE}/rolfing/">Conhecer o atendimento →</a></div></section>"""
write(f"{ROOT}/cursos/index.html", site_page("Cursos online | Bruno Bernardes", "Cinco cursos online com Bruno Bernardes sobre fáscia, yoga e o cuidado com as pessoas, para profissionais do movimento, da saúde e praticantes de yoga.", f"{ROOT}/cursos/", cursos, "cursos", og_image="/img/bruno-ensaio.jpg"))

sobre_txt = open(os.path.join(HERE, "sobre.html"), encoding="utf-8").read().replace("{ROOT}", ROOT)
sobre = f"""<section class="bb-sec" style="padding-top:56px"><div class="bb-hero"><div class="a"><p class="bb-label">Sobre</p><h1 class="bb-h1">Bruno Bernardes</h1></div><img src="{ROOT}/img/bruno-retrato.jpg" alt="Bruno Bernardes"></div></section>
<section class="bb-sec"><div class="bb-text">{sobre_txt}</div></section>
<section class="bb-sec" style="padding-bottom:48px"><div class="bb-box"><h2>Quer conversar sobre o seu caso ou estudar comigo?</h2><div class="bb-btns"><a class="bb-btn" href="{SITE}/rolfing/">Atendimento →</a><a class="bb-btn" href="{ROOT}/cursos/">Cursos →</a></div></div></section>"""
write(f"{ROOT}/sobre-bruno-bernardes/index.html", site_page("Sobre Bruno Bernardes | Rolfing e Motricidade Humana",
      "Bruno Bernardes é rolfista em São Paulo, especialista em Fisiologia e Biomecânica do aparelho locomotor e educador do movimento há mais de 15 anos.", f"{ROOT}/sobre-bruno-bernardes/", sobre, "sobre", og_image="/img/bruno-retrato.jpg",
      extra_head=ld_script({"@context": "https://schema.org", "@type": "ProfilePage", "url": PERSON_URL,
                            "inLanguage": "pt-BR", "mainEntity": PERSON})))
shutil.copytree(os.path.join(HERE, "..", "site-src", "img"), os.path.join(OUT, "img"))

# ---------- landings (HTML pronto), agendar, redirecionamentos, 404 ----------
SRC = os.path.join(HERE, "..", "site-src")
NOINDEX = '<meta name="robots" content="noindex,nofollow">'


def put_html(path, html_text):
    if 'rel="icon"' not in html_text and "<head" in html_text.lower():
        html_text = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + ICON, html_text, count=1, flags=re.I)
    if TEST and "noindex" not in html_text:
        html_text = re.sub(r"(<head[^>]*>)", r"\1" + NOINDEX, html_text, count=1, flags=re.I) if "<head" in html_text.lower() \
            else NOINDEX + html_text
    write(path, html_text)


LANDINGS = ["rolfing", "mapadafascia", "jornada", "yogaterapia", "kuruntha", "transforme"]
for lp in LANDINGS:
    t = open(os.path.join(SRC, "pages", lp + ".html"), encoding="utf-8").read()
    if lp == "rolfing":
        t, n = re.subn(r'(<script type="application/ld\+json">)(.*?)(</script>)', lambda m: ld_script(
            {**(g := json.loads(m.group(2))),
             "@graph": [PERSON if x.get("@id") == PERSON_ID else x for x in g["@graph"]]}), t, count=1, flags=re.S)
        assert n == 1, "JSON-LD da /rolfing/ não encontrado"
    put_html(f"{ROOT}/{lp}/index.html", t)
    asd = os.path.join(SRC, "pages-assets", lp)
    if os.path.isdir(asd):
        shutil.copytree(asd, os.path.join(OUT, lp, "assets"), dirs_exist_ok=True)

bv = open(os.path.join(SRC, "pages", "pages_boasvindas.html"), encoding="utf-8").read()
if "<html" not in bv.lower():
    bv = ('<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>Boas-vindas | Bruno Bernardes</title><meta name="robots" content="noindex">'
          '<style>body{margin:0}</style></head><body>\n' + bv + "\n</body></html>")
put_html(f"{ROOT}/pages/boasvindas/index.html", bv)


def redirect(frm, to):
    write(f"{ROOT}{frm}index.html", f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
          f'<title>Redirecionando…</title><meta name="robots" content="noindex">'
          f'<link rel="canonical" href="{to}"><meta http-equiv="refresh" content="0;url={to}"></head>'
          f'<body><p><a href="{to}">Continuar</a></p></body></html>')


redirect("/boasvindas/", f"{SITE}/pages/boasvindas/")
redirect("/biblioteca/", "https://materiais.brunobernardes.com.br/biblioteca/")
redirect("/pages/biblioteca/", "https://materiais.brunobernardes.com.br/biblioteca/")

AG_URL = ("https://brunobernardes-izv.healthoffices.com.br/agendamento?ajs_aid=a2d4e457-8d71-473a-a0d9-c7155b5e1d9a"
          "&codUsuario=10589&utm_campaign=7gXRiU&utm_content=link_agendamento_campanha&utm_medium=compartilhamento")
agendar = f"""<main class="wide"><h1>Agendar</h1>
<p>Para agendar nossa <strong>primeira consulta online</strong>, selecione <strong>consultório virtual</strong> e escolha a primeira consulta.</p>
<p><strong>Se já nos conhecemos</strong>, selecione o <strong>local para nossa sessão</strong> e escolha as opções de horário!</p>
<p>Caso precise de mais informações, <a href="{SITE}/rolfing/">clique aqui</a>.</p>
<iframe src="{esc(AG_URL)}" title="Agenda" width="100%" height="700" style="border:0;border-radius:12px;background:#fff" loading="lazy"></iframe></main>"""
write(f"{ROOT}/agendar/index.html", page("Agendar | Bruno Bernardes", "Agende sua primeira consulta de Rolfing com Bruno Bernardes: online para começar e presencial em Brooklin, Moema e Vila Madalena, em São Paulo.", f"{ROOT}/agendar/", agendar, current="atendimento"))

nf = '<main><h1>Página não encontrada</h1><p>O endereço que você abriu não existe mais. Veja os textos do blog ou volte ao início.</p><p><a class="btn" href="%s/blog/">Ver os textos</a></p></main>' % BASE
write("404.html", page("Página não encontrada | Bruno Bernardes", "Página não encontrada.", "/404.html", nf, current="conteudo"))
# endereços do WordPress que saíram em 18/12/2026 -> conteúdo mais próximo (301)
OLD_REDIRECTS = {
# acessos com 404 vistos no GA4 em 27/12/2026
"contato": "/sobre-bruno-bernardes/",
"muito-prazer-meu-nome-e-bruno-bernardes": "/sobre-bruno-bernardes/",
"videos-hatha-yoga-kuruntha": "/kuruntha/",
"pes-bobos": "/pes-bobos-a-importancia-dos-pes-no-rolfing/",
"2017/08/23/exercicio-para-pes-mais-espertos": "/pes-bobos-a-importancia-dos-pes-no-rolfing/",
"blog-teste": "/blog/",
"blog-teste/agendar": "/blog/",
"categoria-produto/ebooks": "/cursos/",
"2013/08/05/tratamento-de-fibromialgia-com-yoga": "/blog/categoria/yoga/",
"teoria-polivagal-como-cuidar-do-seu-cliente-ou-paciente-em-tempos-de-inseguranca": "/blog/categoria/yoga/",
"parvattasana": "/blog/",
"rolfing/screenshot-2": "/rolfing/",
"www.yogamarga.com.br": "/blog/",
"R105165323K": "/yogaterapia/",
"thanks": "/",
# posts fundidos em 18/12/2026
"como-o-rolfing-modifica-postura-2": "/como-o-rolfing-modifica-postura/",
"rolfing-para-adolescentes": "/rolfing-e-bom-para-criancas/",
"rolfing-adolescentes-e-postura": "/rolfing-e-bom-para-criancas/",
"fortalecimento-ou-coordenacao-e-percepcao": "/postura-e-fortalecimento/",
"por-que-o-rolinho-nao-e-liberacao-miofascial": "/massageador-fascia-liberacao-miofascial/",
"exercicio-para-pes-mais-espertos": "/pes-bobos-a-importancia-dos-pes-no-rolfing/",
"o-rolfing-me-ajuda-no-esporte": "/beneficios-do-rolfing-para-atletas-e-alta-performance/",

"rolfing-nao-e-sobre-fascia-e-sobre-a-pessoa": "/o-que-e-rolfing/",
"o-rolfing-e-os-padroes-corporais": "/o-que-e-rolfing/",
"rolfing-tecnicas-e-metodo": "/o-que-e-rolfing/",
"ida-rolf": "/o-que-e-rolfing/",
"integracao-estrutural": "/o-que-e-rolfing/",
"depois-das-sessoes-de-rolfing": "/resultado-duradouro-do-rolfing/",
"mudanca-proporcionada-pelo-rolfing-e-duradoura": "/resultado-duradouro-do-rolfing/",
"um-corpo-melhor-percebido-reconhece-melhor-suas-emocoes": "/postura-corporal-e-presenca/",
"rolfing-e-autonomia": "/rolfing/",
"o-corpo-como-obstaculo": "/rolfing/",
"ainda-da-tempo-de-se-cuidar-para-comecar-o-ano-bem": "/rolfing/",
"perguntas-e-respostas-sobre-rolfing-integracao-estrutural": "/rolfing/",
"postura": "/o-que-e-postura-para-voce/",
"corpo-organizado-com-rolfing-nao-desperdica-energia": "/beneficios-do-rolfing/",
"o-rolfing-funciona-para-tratar-dores": "/para-que-o-rolfing-e-indicado/",
"observando-meninos-e-meninas": "/rolfing-e-bom-para-criancas/",
"exercicios-respiratorios-respiracao-solar": "/padrao-respiratorio-inspiracao-e-expiracao/",
"liberacao-miofascial": "/o-que-e-fascia-e-porque-ela-importa/",
"video-um-pouco-sofre-fascia-rolfing-liberacao-miofascial": "/o-que-e-fascia-e-porque-ela-importa/",
"miofascia-nossa-roupa-de-mergulhador": "/o-que-e-fascia-e-porque-ela-importa/",
"o-que-e-educacao-do-movimento": "/o-yoga-como-educacao-do-movimento/",
"yoga-para-corredores": "/yoga-para-atletas/",
"kuruntha-trabalhando-como-marionete": "/kuruntha/",
"cursos-online": "/cursos/",
"teoria-polivagal-como-cuidar-do-seu-cliente": "/blog/",
"videos-teoria-polivagal": "/blog/",
"teoria-polivagal-a-capacidade-de-sentir-se-seguro": "/blog/",
"promovendo-ilusoes-e-frustracoes": "/blog/",
"voce-ja-tomou-banho-no-escuro": "/blog/",
"superando-traumas": "/blog/",
"qualidade-de-vida": "/blog/",
"questionario": "https://cadastro.brunobernardes.com.br/",
"ebooks": "/cursos/",
"ssp-para-terapeutas": "/cursos/",
"supervisao-para-professores-de-yoga": "/cursos/",
"podcast-pilulas-de-movimento": "/blog/",
"videos-movimento": "/blog/",
"loja": "/cursos/",
"carrinho": "/cursos/",
"finalizar-compra": "/cursos/",
"minha-conta": "/cursos/",
"conteudo": "/blog/",
"yoga-um-guia-em-animacao-para-entender": "/blog/categoria/yoga/",
"google-faz-homenagem-a-bks-iyengar-em-seu-aniversario-de-97-anos": "/blog/categoria/yoga/",
"estudo-de-harvard-descobre-que-yoga-e-meditacao-reduz-o-custo-de-cuidados-de-saude-em-43": "/blog/categoria/yoga/",
"yoga-no-escritorio": "/blog/categoria/yoga/",
"yoga-e-para-os-fortes": "/blog/categoria/yoga/",
"yoga-para-emagrecer": "/blog/categoria/yoga/",
"yoga-e-doacao-dia-22-e-2308": "/blog/categoria/yoga/",
"video-o-que-e-yoga-em-espanhol": "/blog/categoria/yoga/",
"fadiga-em-pacientes-em-tratamento-cancer-melhora-com-pranayama": "/blog/categoria/yoga/",
"yoga-no-periodo-menstrual-pode-ou-nao": "/blog/categoria/yoga/",
"controle-da-obesidade-em-mulheres-utilizando-saudacao-ao-sol-suryanamaskar": "/blog/categoria/yoga/",
"yoga-avc": "/blog/categoria/yoga/",
"doenca-de-parkinson": "/blog/categoria/yoga/",
"tratar-dores-com-yoga-e-melhor": "/blog/categoria/yoga/",
"pressao-alta-melhora-com-pranayamas": "/blog/categoria/yoga/",
"efeitos-no-relaxamento-de-jovens-utilizando-saudacao-ao-sol": "/blog/categoria/yoga/",
"com-yoga-e-meditacao-na-escola-alunos-tiram-ate-notas-mais-altas": "/blog/categoria/yoga/",
"5-dicas-para-comecar-nas-aulas-de-yoga": "/blog/categoria/yoga/",
"relatos-de-portadores-de-transtorno-bipolar": "/blog/categoria/yoga/",
"yoga-qual-o-seu-maior-desejo": "/blog/categoria/yoga/",
"cientistas-parecem-ter-localizado-o-mecanismo-de-desligamento-da-consciencia-cerebro": "/blog/categoria/yoga/",
"yoga-para-insonia-6-posturas-para-lhe-ajudar-dormir": "/blog/categoria/yoga/",
"como-o-yoga-modifica-estrutura-cerebral": "/blog/categoria/yoga/",
"reducao-nos-niveis-de-estresse-em-ciclistas-utilizando-yoga": "/blog/categoria/yoga/",
"yoga-reduz-pressao-arterial-em-adolescentes-pre-hipertensos": "/blog/categoria/yoga/",
"yoga-para-osteoartrite": "/blog/categoria/yoga/",
"quem-pratica-yoga-e-mais-saudavel": "/blog/categoria/yoga/",
"iyengar-e-menudi-menuhin": "/blog/categoria/yoga/",
"sadhaka-vida-de-bks-iyengar": "/blog/categoria/yoga/",
"yoga-nao-melhora-condicionamento-cardiovascular-como-outras-atividades": "/blog/categoria/yoga/",
"pesquisa-recem-publicada-na-noruega-sugere-que-um-programa-de-yoga-produz-mudancas-em-nivel-molecular-os-resultados-ajudam-a-explicar-os-beneficios-bem-documentados-de-saude-desta-pratica-antiga": "/blog/categoria/yoga/",
"os-beneficios-do-pilates-e-do-yoga": "/blog/categoria/yoga/",
"tratamento-de-fibromialgia-com-yoga": "/blog/categoria/yoga/",
"fatos-comprovados-que-fazem-o-yoga-impressionante": "/blog/categoria/yoga/",
"yoga-na-prisao": "/blog/categoria/yoga/",
"10-motivos-para-levar-sua-namorada-para-o-yoga": "/blog/categoria/yoga/",
"amizades-e-verdade": "/blog/categoria/yoga/",
"yoga-echarpe-azul-e-a-iluminacao": "/blog/categoria/yoga/",
"os-beneficios-do-yoga": "/blog/categoria/yoga/",
"asana-exercicio-e-atencao": "/blog/categoria/yoga/",
"pratica-da-ioga-traz-beneficios-afetivos-e-cognitivos-aponta-estudo-brasileiro": "/blog/categoria/yoga/",
"reverencia-a-patanjali": "/blog/categoria/yoga/",
"yoga-e-pilates-qual-escolher": "/blog/categoria/yoga/"
}

if not TEST:
    write(".htaccess", """# Site estático de brunobernardes.com.br (gerado por blog/build.py)
DirectoryIndex index.html index.php
ErrorDocument 404 /404.html
Options -Indexes
RewriteEngine On
RewriteCond %{HTTP_HOST} ^(www\\.)?rolfingcombruno\\.com\\.br$ [NC]
RewriteRule ^(.*)$ https://www.brunobernardes.com.br/$1 [R=301,L]
RewriteCond %{HTTP_HOST} ^brunobernardes\\.com\\.br$ [NC]
RewriteRule ^(.*)$ https://www.brunobernardes.com.br/$1 [R=301,L]
RewriteCond %{HTTPS} !=on
RewriteCond %{HTTP:X-Forwarded-Proto} !https
RewriteCond %{HTTP_HOST} ^www\\.brunobernardes\\.com\\.br$ [NC]
RewriteRule ^(.*)$ https://www.brunobernardes.com.br/$1 [R=301,L]
RewriteRule ^feed/?$ /feed.xml? [R=301,L]
RewriteRule ^page/[0-9]+/?$ /blog/? [R=301,L]
RewriteCond %{QUERY_STRING} (^|&)(attachment_id|nocache|jet_blog_ajax|elementor_library|huajax|s)= [NC]
RewriteRule ^(.*)$ /$1? [R=301,L]
RewriteRule ^blog/categoria/yoga-(e-filosofia|ciencia-e-saude)/?$ /blog/categoria/yoga/ [R=301,L]
RewriteRule ^category/ /blog/ [R=301,L]
RewriteRule ^tag/ /blog/ [R=301,L]
RewriteRule ^depoimentos-rolfing/?$ /rolfing/ [R=301,L]
RewriteRule ^perguntas-e-respostas-sobre-rolfing/?$ /rolfing/ [R=301,L]
RewriteRule ^(rolfing-antiga|mapadafascia-antiga|yogaterapia-antiga|jornada-antiga|transforme-antiga)/?$ /cursos/ [R=301,L]
RewriteRule ^blog/page/[0-9]+/?$ /blog/ [R=301,L]
RewriteRule ^author/ /blog/ [R=301,L]
RewriteRule ^cursos/transforme/?$ /transforme/ [R=301,L]
RewriteRule ^([^/]+)(/.*)?/feed/?$ /$1/ [R=301,L]
RewriteRule ^((post|page|category|post_tag)-sitemap[0-9]*|sitemap_index)\\.xml$ /sitemap.xml [R=301,L]
""" + "".join(f"RewriteRule ^{re.escape(s)}/?$ {d} [R=301,L]\n" for s, d in OLD_REDIRECTS.items()))


# ---------- busca, sitemap, feed, robots ----------
write("blog/search.json", json.dumps([{"t": p["title"], "d": p.get("description") or "", "u": f"{BASE}/{p['slug']}/",
                                       "c": pt_date(p["date"])} for p in posts], ensure_ascii=False))
urls = [f"{DOMAIN}{ROOT}/{x}/" for x in LANDINGS + ["agendar"]] + [f"{DOMAIN}{ROOT}/", f"{DOMAIN}{ROOT}/cursos/", f"{DOMAIN}{ROOT}/sobre-bruno-bernardes/", f"{DOMAIN}{BASE}/blog/"] + [f"{DOMAIN}{BASE}/blog/categoria/{s}/" for s in cats] + \
       [f"{DOMAIN}{BASE}/{p['slug']}/" for p in posts]
write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
      "\n".join(f"<url><loc>{u}</loc></url>" for u in urls) + "\n</urlset>")
items = "".join(f"<item><title>{esc(p['title'])}</title><link>{DOMAIN}{BASE}/{p['slug']}/</link>"
                f"<guid>{DOMAIN}{BASE}/{p['slug']}/</guid><pubDate>{format_datetime(p['date'].replace(hour=12))}</pubDate>"
                f"<description>{esc(p.get('description') or '')}</description></item>" for p in posts[:30])
write("feed.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Bruno Bernardes</title>'
      f"<link>{DOMAIN}{BASE}/blog/</link><description>Rolfing e Motricidade Humana</description><language>pt-BR</language>{items}</channel></rss>")
write("robots.txt", "User-agent: *\nDisallow: /\n" if TEST else f"User-agent: *\nAllow: /\nSitemap: {DOMAIN}/sitemap.xml\n")

# verificação de propriedade no Google Search Console (não remover: o Google confere de tempos em tempos)
if not TEST:
    write("googlee68ce64a40fd19ee.html", "google-site-verification: googlee68ce64a40fd19ee.html")

print(f"{len(posts)} posts, {len(cats)} categorias -> {OUT}")
if broken_links:
    print("Links internos para textos que não existem mais:")
    for s, u in sorted(broken_links.items()):
        for x in sorted(u):
            print(f"  {s}: {x}")
