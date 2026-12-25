"""Build michaelorlov.com into _site/.

No dependencies beyond the standard library. Content lives in content/,
static files in static/, and every page is wrapped by templates/base.html,
which carries the Google Analytics tag.

    python3 build.py              # writes _site/
    python3 build.py --serve      # builds, then serves _site on :8000
    python3 build.py --locales=es,fr   # only those two languages this time

Every page is built once, in English. Each language in content/locales.json is
then a pass over that finished page (see i18n/), published under /<code>/ as
soon as content/i18n/<code>.json covers its text. The build never calls a
translation API: tools/translate.py does that and commits the result, so this
stays offline and deterministic. Hebrew is excluded by request, and i18n/
refuses to build it.
"""
import datetime as dt
import html
import json
import pathlib
import re
import shutil
import struct
import sys
import urllib.parse

from i18n import locales, memory, segments
from i18n import pages as l10n

ROOT = pathlib.Path(__file__).resolve().parent
CONTENT = ROOT / "content"
STATIC = ROOT / "static"
OUT = ROOT / "_site"

SITE = "https://michaelorlov.com"
GA_ID = "G-NS1LGN6P3Y"  # GA4 account WEB → property michaelorlov.com → web stream "michaelorlov.com"
STUDIO = "Orlov Games"
AUTHOR = "Michael Orlov"
EMAIL = "admin@michaelorlov.com"
DEFAULT_OG = "/img/og-studio.png"
FEED = "/feed.xml"

# A search result cuts a title near 60 characters and a description near 160, so
# the studio suffix is only appended while it still fits, and tools/check.py
# enforces both limits. A page whose own title or description is longer than the
# limit carries "seo_title" / "seo_description" in its front matter.
BRAND = f" — {STUDIO}"
TITLE_MAX = 60
DESC_MAX = 160

# Stable @id values, so the studio and the author stay one entity across pages.
# English is built first and lives at the root; every other language is a
# prefix under it. A language appears only once its translations are committed.
DEFAULT_LOCALE, LANGUAGES = locales.load()
PAGES = {}  # site path -> the finished English page, in build order
# content/seo.json adds FAQs, sharper titles and related links to chosen pages.
# BASE_PAGES keeps those pages without the extras, so a language that has not
# translated them yet still publishes the page instead of losing it.
SEO = {}
BASE_PAGES = {}  # path -> older versions to fall back to, newest first
# English-only guide link blocks (home page, blackjack posts and app pages) come
# in a last pass of their own, so a language that has the SEO extras but not
# these blocks keeps the extras rather than dropping back to the bare page.
LINKS = False
TITLES = {}  # post/guide url -> title, for the related-link lists
# Offered to search (sitemap, hreflang, no noindex): English except /skills/,
# these languages' blackjack posts, and every path in content/search-console-keep.txt
# (pages that already had Search Console impressions, plus 4 GA4 landing pages).
KEEP = frozenset((CONTENT / "search-console-keep.txt").read_text().split())
INDEXED_LOCALES = ("de", "es")
BLACKJACK_APPS = ("Blackjack21", "BlackjackCoach")
LOCALES_MARKER = "@@LOCALES@@"

# The strings the site shows that are on no page, so the walk over the built
# HTML cannot find them. tools/translate.py reads this list, which is why it
# lives here beside the code that prints them.
FEED_TITLE = f"{STUDIO} blog"
FEED_DESCRIPTION = ("Notes from " + STUDIO + " on how the games work underneath: "
                    "paytables, odds, strategy and the maths.")
PICKER_LABEL = "Language"
CHROME = (FEED_TITLE, FEED_DESCRIPTION, PICKER_LABEL)

ORG_ID = SITE + "/#organization"
PERSON_ID = SITE + "/#michael"
SITE_ID = SITE + "/#website"

PLAY_ICON = (
    '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3.6 2.2a1 1 0 0 0-.6.9v17.8a1 1 0 0 0 '
    '.6.9l9.5-9.8zM14.4 12.9l2.9 3L5.4 22.6zM5.4 1.4l11.9 6.7-2.9 3zM18.6 8.9l2.7 1.5a1.2 1.2 0 0 1 0 2.2l-2.7 '
    '1.5-3.2-3.1z"/></svg>'
)

esc = html.escape


# ---------------------------------------------------------------- loading


def read_front(path):
    """Split a content file into (meta dict, body) — meta is a JSON object in a leading HTML comment."""
    text = path.read_text()
    m = re.match(r"<!--\s*(\{.*?\})\s*-->\s*", text, re.S)
    if not m:
        raise SystemExit(f"{path}: missing JSON front matter")
    return json.loads(m.group(1)), text[m.end():]


def load_apps():
    apps = json.loads((CONTENT / "apps.json").read_text())
    for app in apps:
        play = json.loads((CONTENT / "play" / f"{app['slug']}.json").read_text())
        app["description"] = play["description"]
        app["screenshots"] = play["screenshots"]
        app["play_url"] = f"https://play.google.com/store/apps/details?id={app['package']}"
        # The buttons on the app's own page tell Play, and so GA, where an install came from.
        referrer = f"utm_source=michaelorlov.com&utm_medium=app_page&utm_campaign={app['slug']}"
        app["page_play_url"] = app["play_url"] + "&referrer=" + urllib.parse.quote(referrer, safe="")
        app["url"] = f"/{app['slug']}/"
        app["icon"] = f"/img/apps/{app['slug']}/icon.jpg"
        app["short_name"], _, app["sub_name"] = (s.strip() for s in app["name"].partition(":"))
    return apps


def load_posts(apps_by_slug):
    posts = []
    for path in sorted((CONTENT / "posts").glob("*.html")):
        meta, body = read_front(path)
        if meta["app"] not in apps_by_slug:
            raise SystemExit(f"{path}: unknown app {meta['app']!r}")
        meta.update(slug=path.stem, body=body, url=f"/blog/{path.stem}.html")
        meta.setdefault("modified", meta["date"])
        meta.setdefault("summary", meta["description"])
        meta.setdefault("seo_title", re.sub("<[^>]+>", "", meta["title"]))
        meta.setdefault("seo_description", meta["description"])
        meta["words"] = len(re.sub("<[^>]+>", " ", body).split())
        posts.append(meta)
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts


def load_skills():
    """Skill notes: the same front matter as a blog post, without an app.

    Drop a file in content/skills/ and the index, sitemap and previous/next
    links pick it up. New prose stays English until tools/translate.py has it.
    """
    skills = []
    folder = CONTENT / "skills"
    if not folder.is_dir():
        return skills
    required = ("title", "date", "description", "standfirst")
    for path in sorted(folder.glob("*.html")):
        meta, body = read_front(path)
        missing = [field for field in required if not meta.get(field)]
        if missing:
            raise SystemExit(f"{path}: missing {', '.join(missing)}")
        meta.update(slug=path.stem, body=body, url=f"/skills/{path.stem}.html")
        meta.setdefault("modified", meta["date"])
        meta.setdefault("summary", meta["description"])
        meta.setdefault("seo_title", re.sub("<[^>]+>", "", meta["title"]))
        meta.setdefault("seo_description", meta["description"])
        meta["words"] = len(re.sub("<[^>]+>", " ", body).split())
        skills.append(meta)
    # Same calendar day keeps filename order.
    skills.sort(key=lambda p: p["date"], reverse=True)
    return skills


def load_guides():
    """Evergreen guides: rules and strategy pages that point at one game on Google Play.

    Same front matter as a skill note, plus app_name and package (the game need not
    be in apps.json) and an optional app slug for a link to its page here.
    """
    guides = []
    folder = CONTENT / "guides"
    if not folder.is_dir():
        return guides
    required = ("title", "date", "description", "standfirst", "app_name", "package")
    for path in sorted(folder.glob("*.html")):
        meta, body = read_front(path)
        missing = [field for field in required if not meta.get(field)]
        if missing:
            raise SystemExit(f"{path}: missing {', '.join(missing)}")
        meta.update(slug=path.stem, body=body, url=f"/guides/{path.stem}.html")
        meta.setdefault("modified", meta["date"])
        meta.setdefault("summary", meta["description"])
        meta.setdefault("seo_title", re.sub("<[^>]+>", "", meta["title"]))
        meta.setdefault("seo_description", meta["description"])
        meta["words"] = len(re.sub("<[^>]+>", " ", body).split())
        store = f"https://play.google.com/store/apps/details?id={meta['package']}"
        referrer = f"utm_source=michaelorlov.com&utm_medium=guide&utm_campaign={path.stem}"
        meta["store_url"] = store
        meta["play_url"] = store + "&referrer=" + urllib.parse.quote(referrer, safe="")
        guides.append(meta)
    guides.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return guides


def image_size(path):
    """(width, height) of a JPEG or PNG, read from its header."""
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    i = 2
    while i < len(data):
        marker, length = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + length
    raise ValueError(f"no size in {path}")


# ---------------------------------------------------------------- helpers


def nice_date(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def rfc822(iso):
    """ISO date → the date format RSS 2.0 requires for pubDate."""
    d = dt.date.fromisoformat(iso)
    return f"{d:%a, %d %b %Y} 00:00:00 +0000"


def fit_title(core):
    """Add the studio name to a title only while the result still fits a search result."""
    return core + BRAND if len(core) + len(BRAND) <= TITLE_MAX else core


def play_button(app, small=False, label="Get it on Google Play"):
    cls = "play small" if small else "play"
    text = '<span class="long">Get it on</span> Google Play' if small else f"{PLAY_ICON}\n    {label}"
    return f'<a class="{cls}" href="{app["play_url"]}" data-app="{app["slug"]}">{text}</a>'


def jsonld(obj):
    return '<script type="application/ld+json">\n' + json.dumps(obj, ensure_ascii=False, indent=2) + "\n</script>"


def breadcrumb(*items):
    elements = []
    for pos, (name, url) in enumerate(items, 1):
        el = {"@type": "ListItem", "position": pos, "name": name}
        if url:
            el["item"] = SITE + url
        elements.append(el)
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": elements}


def indexable(path, code, posts):
    """Whether search engines should see this page in this language."""
    if (path if code == "en" else f"/{code}{path}") in KEEP:
        return True
    if path.startswith("/skills/"):
        return False
    if code == "en":
        return True
    return code in INDEXED_LOCALES and any(p["url"] == path and p["app"] in BLACKJACK_APPS for p in posts)


def link_list(urls):
    items = "".join(f'<li><a href="{u}">{TITLES[u]}</a></li>' for u in urls)
    return f"<ul>{items}</ul>"


def link_section(heading, urls, id="popular"):
    if not urls:
        return ""
    return f'''<section class="wrap" id="{id}">
  <h2>{heading}</h2>
  <div class="listing">{link_list(urls)}</div>
</section>'''


def seo_extras(url):
    """(html, schema) for a page's FAQ and related links; empty without an entry."""
    seo = SEO.get(url)
    if not seo:
        return "", []
    qa = "".join(f"\n<h3>{esc(q)}</h3>\n<p>{esc(a)}</p>" for q, a in seo["faq"])
    block = (f"\n<h2>Frequently asked questions</h2>{qa}"
             f"\n<h2>Related reading</h2>\n{link_list(seo['related'])}")
    schema = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
        for q, a in seo["faq"]]}
    return block, [schema]


def top_cta(app):
    """The install button under a quick-win post's standfirst."""
    referrer = f"utm_source=michaelorlov.com&utm_medium=quick_win&utm_campaign={app['slug']}"
    url = esc(app["play_url"] + "&referrer=" + urllib.parse.quote(referrer, safe=""), quote=True)
    return f'''<div class="cta-row">
    {play_button({**app, "play_url": url})}
    <p class="cta-note"><a href="{app['url']}">{esc(app['name'])}</a></p>
  </div>'''


def post_items(posts, apps_by_slug, show_app=True, summary=False):
    rows = []
    for p in posts:
        app = apps_by_slug[p["app"]]
        tag = f'<a class="tag" href="/blog/{app["slug"]}/">{esc(app["short_name"])}</a>' if show_app else ""
        rows.append(
            f"""    <article class="post-item">
      <time datetime="{p['date']}">{nice_date(p['date'])}</time>
      <div>
        <h3><a href="{p['url']}">{p['title']}</a></h3>
        <p>{p['summary'] if summary else p['description']}</p>{tag}
      </div>
    </article>"""
        )
    return '<div class="post-list">\n' + "\n".join(rows) + "\n  </div>"


def app_cards(apps, current=None, big=False):
    cards = []
    for a in apps:
        if a["slug"] == current:
            continue
        state = (
            '<span class="state soon">Coming soon</span>'
            if a["status"] == "testing"
            else '<span class="state">On Google Play</span>'
        )
        sub = f'\n        <span class="card-sub">{esc(a["sub_name"])}</span>' if a.get("sub_name") else ""
        cards.append(
            f"""    <a class="card" href="{a['url']}" data-category="{esc(a['category'], quote=True)}">
      <span class="card-top"><span class="cat">{esc(a['category'])}</span>{state}</span>
      <img src="{a['icon']}" alt="" width="64" height="64" loading="lazy">
      <span class="card-text">
        <strong>{esc(a['short_name'])}</strong>{sub}
        <span class="card-tagline">{esc(a['tagline'])}</span>
      </span>
      <span class="card-go" aria-hidden="true">→</span>
    </a>"""
        )
    return f'<div class="cards{" big" if big else ""}">\n' + "\n".join(cards) + "\n  </div>"


def render_description(text):
    """Play Store description → HTML. ALL-CAPS lines become headings, • lines lists, 1. lines ordered lists."""
    out, para, items, kind = [], [], [], None

    def flush():
        nonlocal para, items, kind
        if para:
            out.append("<p>" + "<br>".join(esc(l) for l in para) + "</p>")
        if items:
            tag = "ol" if kind == "ol" else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{esc(i)}</li>" for i in items) + f"</{tag}>")
        para, items, kind = [], [], None

    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith("•"):
            if para or kind == "ol":
                flush()
            kind = "ul"
            items.append(line.lstrip("• ").strip())
        elif re.match(r"\d+\.\s", line):
            if para or kind == "ul":
                flush()
            kind = "ol"
            items.append(re.sub(r"^\d+\.\s*", "", line))
        elif len(line) < 60 and line == line.upper() and re.search(r"[A-Z]{3}", line):
            flush()
            out.append(f"<h3>{esc(line)}</h3>")
        else:
            if items:
                flush()
            para.append(line)
    flush()
    return "\n".join(out)


# ---------------------------------------------------------------- page shell

BASE = (ROOT / "templates" / "base.html").read_text()


def page(path, *, title, description, body, group, og_title=None, og_description=None, og_image=None,
         og_type="website", schema=(), header_app=None, robots=None, canonical=True, extra_head="",
         pre_head="", published=None, modified=None):
    head = []
    if canonical:
        head.append(f'<link rel="canonical" href="{SITE}{path}">')
    if robots:
        head.append(f'<meta name="robots" content="{robots}">')
    og_image = SITE + (og_image or DEFAULT_OG)
    og_title = esc(og_title or title, quote=True)
    og_description = esc(og_description or description, quote=True)
    head += [
        f'<meta property="og:title" content="{og_title}">',
        f'<meta property="og:description" content="{og_description}">',
        f'<meta property="og:type" content="{og_type}">',
        f'<meta property="og:url" content="{SITE}{path}">',
        f'<meta property="og:image" content="{og_image}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{og_title}">',
        f'<meta name="twitter:description" content="{og_description}">',
        f'<meta name="twitter:image" content="{og_image}">',
    ]
    if published:
        head += [
            f'<meta property="article:published_time" content="{published}">',
            f'<meta property="article:modified_time" content="{modified or published}">',
            f'<meta property="article:author" content="{esc(AUTHOR, quote=True)}">',
        ]
    head += [jsonld(s) for s in schema]
    if extra_head:
        head.append(extra_head)
    cta = play_button(header_app, small=True) if header_app and header_app["status"] == "live" else ""
    body = body.replace("<main", '<main id="main"', 1)
    out = BASE
    # The slot sits above the GA tag, so whatever goes in it decides the page's
    # fate before Analytics counts the page.
    out = out.replace("{{ pre_head }}", pre_head + "\n" if pre_head else "", 1)
    for key, value in {
        "ga_id": GA_ID,
        "content_group": group,
        "title": esc(title),
        "description": esc(description, quote=True),
        "head": "\n".join(head),
        "header_cta": cta,
        "blog_current": ' aria-current="page"' if path.startswith("/blog/") else "",
        "skills_current": ' aria-current="page"' if path.startswith("/skills/") else "",
        "guides_current": ' aria-current="page"' if path.startswith("/guides/") else "",
        "body": body.strip(),
        "email": EMAIL,
        "year": str(dt.date.today().year),
    }.items():
        out = out.replace("{{ " + key + " }}", value)
    write(path, out)


def redirect(path, target):
    write(
        path,
        f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Moved — {STUDIO}</title>
<link rel="canonical" href="{SITE}{target}">
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url={target}">
<script>location.replace('{target}'+location.search+location.hash);</script>
</head>
<body><p>This page has moved to <a href="{target}">{SITE}{target}</a>.</p></body>
</html>
""",
    )


def exists_exact(path):
    """Case-sensitive existence check: macOS is case-insensitive, Pages is not."""
    cur = OUT
    for part in path.relative_to(OUT).parts:
        if not cur.is_dir() or part not in {c.name for c in cur.iterdir()}:
            return False
        cur = cur / part
    return cur.exists()


def write(path, text):
    """Hold a finished English page. emit() writes it, and its translations."""
    PAGES[path] = text


def write_file(path, text):
    dest = OUT / (path.lstrip("/") + ("index.html" if path.endswith("/") else ""))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)


# ---------------------------------------------------------------- languages


def translatable(path, text):
    """Redirect hops and the 404 shell stay English-only.

    A hop is never read, and GitHub Pages serves one 404 for the whole domain,
    so neither is worth seventy copies.
    """
    return 'http-equiv="refresh"' not in text and path != "/404.html"


def localize_site(requested=None):
    """{path: {code: page}} — every page in every language that can carry it.

    A language publishes a page only when its memory covers every segment on
    it. Anything less would be a page of English served from a Spanish URL,
    which is both a worse page and a duplicate competing with the real one.
    """
    wanted = locales.select(requested, memory.translated_languages(LANGUAGES))
    memories = {loc.code: memory.Memory(loc.code) for loc in wanted}
    built = {}
    for path, text in PAGES.items():
        if not translatable(path, text):
            continue
        versions = [(t, segments.extract(t)) for t in (text, *BASE_PAGES.get(path, ()))]
        for loc in wanted:
            mem = memories[loc.code]
            for version, texts in versions:
                if mem.covers(texts):
                    built.setdefault(path, {})[loc.code] = l10n.localize(version, path, loc, mem, SITE, texts)
                    break
    return built, memories, wanted


def noindex(page_html):
    if 'name="robots"' in page_html or 'http-equiv="refresh"' in page_html:
        return page_html
    return page_html.replace('<link rel="canonical"', '<meta name="robots" content="noindex,follow">\n<link rel="canonical"', 1)


def emit(built, memories, wanted, posts):
    """Write every page to disk: English, then each language that has it."""
    by_code = {loc.code: loc for loc in wanted}
    active = json.dumps(sorted({code for page in built.values() for code in page}))
    for path, text in PAGES.items():
        available = [by_code[c] for c in by_code if c in built.get(path, {})]
        available.sort(key=lambda loc: [l.code for l in wanted].index(loc.code))
        # hreflang ties together only the versions search is allowed to index.
        listed = [loc for loc in available if indexable(path, loc.code, posts)]  # English: see finish

        def finish(page_html, loc, label="Language"):
            wanted_here = indexable(path, loc.code, posts) and 'name="robots"' not in page_html
            done = l10n.finish(page_html, path, loc, available, DEFAULT_LOCALE, SITE, label,
                               listed if wanted_here else None, indexable(path, "en", posts))
            return done if indexable(path, loc.code, posts) else noindex(done)

        english = finish(text, DEFAULT_LOCALE)
        write_file(path, english.replace(LOCALES_MARKER, active))
        for loc in available:
            label = memories[loc.code].get(PICKER_LABEL) or PICKER_LABEL
            page_html = finish(built[path][loc.code], loc, label)
            # A link to a page this language has not built (skill notes, an
            # English-only post) points at the English page, not a 404.
            def english_if_missing(m, loc=loc):
                target = m.group(2)
                missing = target in PAGES and loc.code not in built.get(target, {})
                return m.group(1) + target if missing else m.group(0)
            page_html = re.sub(f'(href="(?:{re.escape(SITE)})?){re.escape(loc.prefix)}(/[^"#?]*)',
                               english_if_missing, page_html)
            write_file(loc.path(path), page_html.replace(LOCALES_MARKER, active))


# ---------------------------------------------------------------- pages


def build_home(apps, posts, abs_, skills=(), guides=()):
    live = [a for a in apps if a["status"] == "live"]
    testing = [a for a in apps if a["status"] == "testing"]
    featured = next(a for a in apps if a["featured"])
    # Filter tabs: one per category that has a live app, in the order the apps
    # are listed. Hidden until the script below runs, so with JavaScript off
    # there are no buttons that do nothing.
    cats = []
    for a in live:
        if a["category"] not in cats:
            cats.append(a["category"])
    tabs = ['<button type="button" class="tab" data-filter="" aria-pressed="true">All <span>'
            f'{len(live)}</span></button>']
    for c in cats:
        n = sum(1 for a in live if a["category"] == c)
        tabs.append(f'<button type="button" class="tab" data-filter="{esc(c, quote=True)}" aria-pressed="false">'
                    f'{esc(c)} <span>{n}</span></button>')
    # An empty testing list would otherwise leave a heading over nothing.
    testing_section = ""
    if testing:
        testing_section = f"""
<section class="wrap band" id="testing">
  <p class="hud-kicker"><span class="pip amber" aria-hidden="true"></span>Play Console</p>
  <div class="section-head">
    <h2>In testing <span class="count">{len(testing)}</span></h2>
  </div>
  <p class="section-lede">In closed testing on Google Play, and public as soon as they are ready.</p>
  {app_cards(testing, big=True)}
</section>
"""
    stats = [("#apps", len(live), "Out now"), ("#testing", len(testing), "In testing"),
             ("/blog/", len(posts), "Blog"), ("/skills/", len(skills), "Skills"),
             ("/guides/", len(guides), "Guides")]
    tiles = "\n".join(
        f'      <a class="stat" href="{href}"><span class="stat-num">{n}</span><span class="stat-label">{label}</span></a>'
        for href, n, label in stats if n
    )
    body = f"""
<main>
<div class="hero wrap">
  <div class="hero-grid">
    <div class="hero-copy">
      <p class="hud-chips"><span class="hud-chip"><span class="pip" aria-hidden="true"></span>Michael Orlov</span><span class="hud-chip">Android</span></p>
      <h1>Orlov Games <span class="dash" aria-hidden="true">—</span> <span class="sub">Small games for Android</span></h1>
      <p class="lede">Card tables, casino classics, puzzles and a couple of useful tools, made by Michael Orlov in Israel. The casino games play for chips only: no real money, ever.</p>
      <div class="cta-row">
        <a class="play" href="#apps">See all {len(live)} apps</a>
        <a class="ghost text-link" href="/blog/">Read the blog</a>
      </div>
    </div>
    <div class="stats">
{tiles}
    </div>
  </div>
</div>

<section class="wrap featured" aria-labelledby="featured-title">
  <div class="panel">
    <a class="panel-stage" href="{featured['url']}" tabindex="-1" aria-hidden="true">
      <span class="stage-shots">
        <img src="/img/shot1.jpg" width="480" height="902" alt="" fetchpriority="high" decoding="async">
        <img src="/img/shot2.jpg" width="480" height="902" alt="" loading="lazy">
        <img src="/img/shot3.jpg" width="480" height="902" alt="" loading="lazy">
      </span>
    </a>
    <div class="panel-side">
      <p class="hud-kicker"><span class="pip" aria-hidden="true"></span>Most played</p>
      <div class="panel-title">
        <img src="{featured['icon']}" alt="" width="64" height="64">
        <h2 id="featured-title"><a href="{featured['url']}">{esc(featured['short_name'])}</a><span class="sub">{esc(featured['sub_name'])}</span></h2>
      </div>
      <p class="panel-lede">{esc(featured['tagline'])}</p>
      <ul class="variants">
        <li>Jacks or Better</li><li>Deuces Wild</li><li>Bonus Poker</li><li>Double Bonus</li>
      </ul>
      <div class="paytable mini">
        <table>
          <caption>Jacks or Better — coins bet</caption>
          <thead>
            <tr><th scope="col">Hand</th><th scope="col">1</th><th scope="col">5</th></tr>
          </thead>
          <tbody>
            <tr><th scope="row">Royal flush</th><td>250</td><td>4000</td></tr>
            <tr><th scope="row">Straight flush</th><td>50</td><td>250</td></tr>
            <tr><th scope="row">Four of a kind</th><td>25</td><td>125</td></tr>
            <tr><th scope="row">Full house</th><td>9</td><td>45</td></tr>
            <tr><th scope="row">Flush</th><td>6</td><td>30</td></tr>
            <tr><th scope="row">Straight</th><td>4</td><td>20</td></tr>
          </tbody>
        </table>
      </div>
      <div class="cta-row">
        {play_button(featured)}
      </div>
      <p class="cta-note">Android 10 and up. Free, 18+.</p>
    </div>
  </div>
</section>

<section class="wrap band" id="apps">
  <p class="hud-kicker"><span class="pip" aria-hidden="true"></span>Google Play</p>
  <div class="section-head">
    <h2>Out now <span class="count">{len(live)}</span></h2>
    <div class="tabs" role="group" aria-label="Filter apps by category" hidden>{"".join(tabs)}</div>
  </div>
  <p class="section-lede">{len(live)} apps on Google Play. Tap one for screenshots, details and its privacy policy.</p>
  {app_cards(live)}
</section>
{testing_section}
{link_section("Blackjack guides", [g["url"] for g in guides if g.get("app") == "Blackjack21"] if LINKS else [], "blackjack-guides")}
{link_section("Popular guides", list(SEO))}
<section class="wrap band" id="blog">
  <p class="hud-kicker"><span class="pip" aria-hidden="true"></span><a href="{FEED}">RSS</a></p>
  <div class="section-head">
    <h2>From the blog</h2>
    <p class="more"><a href="/blog/">All {len(posts)} posts</a></p>
  </div>
  <p class="section-lede">How these games work underneath: paytables, odds, strategy and the maths behind the machines.</p>
  {post_items(posts[:6], abs_, summary=True)}
</section>
</main>
<script>
(function () {{
  var bar = document.querySelector('#apps .tabs');
  if (!bar) return;
  var cards = document.querySelectorAll('#apps .card');
  bar.hidden = false;
  bar.addEventListener('click', function (e) {{
    var b = e.target.closest('button');
    if (!b) return;
    var f = b.getAttribute('data-filter');
    bar.querySelectorAll('button').forEach(function (x) {{ x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); }});
    cards.forEach(function (c) {{ c.hidden = !!f && c.getAttribute('data-category') !== f; }});
  }});
}})();
</script>
"""
    schema = [
        {
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": STUDIO,
            "url": SITE + "/",
            "logo": SITE + "/img/mark-512.png",
            "email": EMAIL,
            "@id": ORG_ID,
            "founder": {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR},
            "sameAs": ["https://play.google.com/store/apps/dev?id=6720418432540497347"],
        },
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "@id": SITE_ID,
            "name": STUDIO,
            "url": SITE + "/",
            "inLanguage": "en",
            "publisher": {"@id": ORG_ID},
        },
        {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": f"Apps by {STUDIO}",
            "itemListElement": [
                {"@type": "ListItem", "position": i, "url": SITE + a["url"], "name": a["name"]}
                for i, a in enumerate(apps, 1)
            ],
        },
    ]
    page(
        "/",
        title=f"{STUDIO}: Android games and apps by Michael Orlov",
        description=f"{len(live)} Android games and apps by Michael Orlov: video poker, blackjack, Omaha, slots, dominoes, pool and block puzzles. Most play offline, none for real money.",
        og_title=STUDIO,
        body=body,
        group="Home",
        schema=schema,
    )


def video_embed(app):
    """The app's trailer, if it has one. Its title is the app name, so it adds no text to translate."""
    if not app.get("video"):
        return ""
    return (f'\n  <div class="video"><iframe src="https://www.youtube-nocookie.com/embed/{app["video"]["youtube"]}" '
            f'title="{esc(app["name"])}" loading="lazy" allow="encrypted-media; picture-in-picture; fullscreen" '
            f'allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>')


def app_schema(app, screenshots):
    s = {
        "@context": "https://schema.org",
        "@type": ["SoftwareApplication", "MobileApplication"],
        "name": app["name"],
        "operatingSystem": "Android",
        "applicationCategory": "UtilitiesApplication" if app["category"] in ("Tools", "Video tools") else "GameApplication",
        "description": app["tagline"],
        "url": SITE + app["url"],
        "image": SITE + app["icon"],
        "screenshot": [SITE + s for s in screenshots],
        "inLanguage": "en",
        "author": {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR},
        "publisher": {"@type": "Organization", "@id": ORG_ID, "name": STUDIO, "email": EMAIL},
    }
    if app.get("video"):
        v = app["video"]["youtube"]
        s["video"] = {
            "@type": "VideoObject",
            "name": app["name"],
            "description": app["tagline"],
            "thumbnailUrl": f"https://i.ytimg.com/vi/{v}/hqdefault.jpg",
            "uploadDate": app["video"]["uploaded"],
            "duration": app["video"]["duration"],
            "embedUrl": f"https://www.youtube-nocookie.com/embed/{v}",
            "contentUrl": f"https://www.youtube.com/watch?v={v}",
        }
    if app["status"] == "live":
        # The plain listing URL: own pages hand in a play_url already escaped for HTML.
        store = f"https://play.google.com/store/apps/details?id={app['package']}"
        s["installUrl"] = s["downloadUrl"] = store
        s["isAccessibleForFree"] = True
        s["offers"] = {"@type": "Offer", "price": "0", "priceCurrency": "USD"}
    return s


def app_popular_section(app):
    return link_section("Popular reading", [u for u, s in SEO.items() if s["cta"] == app["slug"]
                                            or (u.startswith("/guides/") and app["slug"] == "Blackjack21")])


def app_posts_section(app, posts, abs_, heading="From the blog"):
    mine = [p for p in posts if p["app"] == app["slug"]]
    if not mine:
        return ""
    more = f'\n  <p class="more"><a href="/blog/{app["slug"]}/">All {len(mine)} {esc(app["short_name"])} posts</a></p>' if len(mine) > 5 else ""
    return f"""<section class="wrap" id="blog">
  <h2>{heading}</h2>
  <p class="section-lede">Notes on how {esc(app['short_name'])} works underneath.</p>
  {post_items(mine[:5], abs_, show_app=False, summary=True)}{more}
</section>"""


def app_guides_section(app, guides):
    blackjack = app["slug"] in BLACKJACK_APPS
    if blackjack and not LINKS:
        return ""  # retitled guides: translated pages fall back to the page without them
    # The blackjack apps share one set of guides, so the coaching app lists them too.
    mine = [g for g in guides if g.get("app") == app["slug"] or (blackjack and g.get("app") in BLACKJACK_APPS)]
    if not mine:
        return ""
    lede = ("How-to guides that go with this app." if app["category"] in ("Tools", "Video tools")
            else "Rules, strategy and how-to guides that go with this game.")
    return f"""<section class="wrap" id="guides">
  <h2>Guides</h2>
  <p class="section-lede">{lede}</p>
  {skill_items(mine, summary=True)}
</section>"""


def more_apps_section(app, apps):
    return f"""<section class="wrap" id="more">
  <h2>More from {STUDIO}</h2>
  <p class="section-lede">Everything else on Google Play, and what is coming next.</p>
  {app_cards(apps, current=app['slug'])}
</section>"""


def build_app(app, apps, posts, abs_, guides=()):
    # Both Play buttons on the app's own page, header and hero, carry the app_page referrer.
    own = {**app, "play_url": esc(app["page_play_url"], quote=True)}
    if (CONTENT / "apps" / f"{app['slug']}.html").exists():
        return build_custom_app(own, apps, posts, abs_)
    shots = []
    for name in app["screenshots"]:
        src = f"/img/apps/{app['slug']}/{name}"
        w, h = image_size(STATIC / src.lstrip("/"))
        shots.append(f'    <img src="{src}" width="{w}" height="{h}" loading="lazy" alt="{esc(app["short_name"])} screenshot">')
    wide = "wide" if shots and image_size(STATIC / f"img/apps/{app['slug']}/{app['screenshots'][0]}")[0] > 600 else ""
    if app["status"] == "live":
        cta = f"""{play_button(own)}
        <p class="cta-note">Free on Google Play. {esc(app['category'])}.</p>"""
    else:
        cta = """<span class="badge-soon">Coming soon</span>
        <p class="cta-note">In closed testing on Google Play. This page will link to the store listing when it goes public.</p>"""
    privacy = (
        f'<a href="{app["privacy_url"]}">Privacy policy</a>'
        if app["privacy_url"]
        else "Privacy policy on request"
    )
    sub = f'<span class="sub">{esc(app["sub_name"])}</span>' if app["sub_name"] else ""
    body = f"""
<main>
<div class="hero wrap app-hero">
  <img class="app-icon" src="{app['icon']}" alt="" width="112" height="112" fetchpriority="high" decoding="async">
  <h1>{esc(app['short_name'])}{sub}</h1>
  <p class="lede">{esc(app['tagline'])}</p>
  <div class="cta-row">
        {cta}
  </div>
</div>

<section class="wrap" id="screens">
  <h2>What it looks like</h2>{video_embed(app)}
  <div class="strip {wide}">
{chr(10).join(shots)}
  </div>
</section>

<section class="wrap" id="about">
  <h2>About the {'app' if app['category'] in ('Tools', 'Video tools') else 'game'}</h2>
  <div class="listing">
{render_description(app['description'])}
  </div>
  <dl class="facts">
    <div class="fact"><dt>Category</dt><dd>{esc(app['category'])}</dd></div>
    <div class="fact"><dt>Status</dt><dd>{'On Google Play' if app['status'] == 'live' else 'Closed testing'}</dd></div>
    <div class="fact"><dt>Package</dt><dd><code>{app['package']}</code></dd></div>
    <div class="fact"><dt>Privacy</dt><dd>{privacy}</dd></div>
    <div class="fact"><dt>Contact</dt><dd><a href="mailto:{EMAIL}">{EMAIL}</a></dd></div>
  </dl>
</section>

{app_guides_section(app, guides)}

{app_popular_section(app)}

{app_posts_section(app, posts, abs_)}

{more_apps_section(app, apps)}
</main>
"""
    shot_urls = [f"/img/apps/{app['slug']}/{n}" for n in app["screenshots"]]
    page(
        app["url"],
        title=fit_title(f"{app['name']} for Android"),
        description=f"{app['tagline']} {'Free on Google Play' if app['status'] == 'live' else 'Coming soon to Google Play'}, from {STUDIO}.",
        og_title=app["name"],
        og_image=shot_urls[0] if wide else None,
        body=body,
        group=app["slug"],
        header_app=own,
        schema=[app_schema(app, shot_urls), breadcrumb(("Home", "/"), (app["short_name"], None))],
    )


def build_custom_app(app, apps, posts, abs_):
    meta, body = read_front(CONTENT / "apps" / f"{app['slug']}.html")
    body = body.replace("<!-- @posts -->", app_popular_section(app) + "\n" + app_posts_section(app, posts, abs_, "How these games work"))
    body = body.replace("<!-- @more-apps -->", more_apps_section(app, apps))
    page(
        app["url"],
        title=meta["title"],
        description=meta["description"],
        og_title=meta.get("og_title"),
        og_description=meta.get("og_description"),
        og_image=meta.get("og_image"),
        body=f"<main>\n{body}\n</main>",
        group=app["slug"],
        header_app=app,
        schema=meta.get("jsonld", []) + [breadcrumb(("Home", "/"), (app["short_name"], None))],
    )


def blog_schema(posts, url, name):
    return {
        "@context": "https://schema.org",
        "@type": "Blog",
        "@id": SITE + url,
        "name": name,
        "publisher": {"@type": "Organization", "name": STUDIO},
        "blogPost": [
            {"@type": "BlogPosting", "headline": re.sub("<[^>]+>", "", p["title"]), "url": SITE + p["url"],
             "datePublished": p["date"], "description": p["description"]}
            for p in posts
        ],
    }


def blog_filters(apps, posts, current=None):
    counts = {}
    for p in posts:
        counts[p["app"]] = counts.get(p["app"], 0) + 1
    chips = [f'<a class="chip{" on" if current is None else ""}" href="/blog/">All <span>{len(posts)}</span></a>']
    for a in apps:
        if a["slug"] in counts:
            on = " on" if a["slug"] == current else ""
            chips.append(f'<a class="chip{on}" href="/blog/{a["slug"]}/">{esc(a["short_name"])} <span>{counts[a["slug"]]}</span></a>')
    return '<nav class="chips" aria-label="Filter posts by app">' + "".join(chips) + "</nav>"


def build_blog(apps, posts, abs_):
    page(
        "/blog/",
        title=fit_title("Blog — how our games work"),
        description="Notes from Orlov Games on how the games work underneath: video poker paytables and strategy, odds, variance, shuffling and the maths behind the machines.",
        og_title=f"{STUDIO} blog",
        body=f"""
<main class="post wrap">
  <div class="post-head">
    <h1>Blog</h1>
    <p class="standfirst">Notes on how these games actually work: paytables, odds, strategy, and the maths underneath.</p>
  </div>
  {blog_filters(apps, posts)}
  {post_items(posts, abs_)}
</main>
""",
        group="Blog",
        schema=[blog_schema(posts, "/blog/", f"{STUDIO} blog"), breadcrumb(("Home", "/"), ("Blog", None))],
    )
    for app in apps:
        mine = [p for p in posts if p["app"] == app["slug"]]
        if not mine:
            continue
        url = f"/blog/{app['slug']}/"
        page(
            url,
            title=fit_title(f"{app['short_name']} blog"),
            description=f"Every {STUDIO} post about {app['short_name']}: {len(mine)} notes on strategy, odds and how the game works.",
            body=f"""
<main class="post wrap">
  <div class="post-head">
    <p class="kicker"><a href="/blog/">Blog</a></p>
    <h1>{esc(app['short_name'])}</h1>
    <p class="standfirst">Posts about <a href="{app['url']}">{esc(app['name'])}</a>, newest first.</p>
  </div>
  {blog_filters(apps, posts, app['slug'])}
  {post_items(mine, abs_, show_app=False)}
</main>
""",
            group="Blog",
            header_app=app,
            schema=[blog_schema(mine, url, f"{app['short_name']} blog"),
                    breadcrumb(("Home", "/"), ("Blog", "/blog/"), (app["short_name"], None))],
        )
    for p in posts:
        build_post(p, posts, abs_)


def post_sequence(older, newer):
    """Previous/next links between posts about the same game, so every post is reachable."""
    links = []
    if older:
        links.append(f'<a class="seq older" href="{older["url"]}"><span>Previous post</span>{older["title"]}</a>')
    if newer:
        links.append(f'<a class="seq newer" href="{newer["url"]}"><span>Next post</span>{newer["title"]}</a>')
    if not links:
        return ""
    return ('<nav class="post-seq wrap-inner" aria-label="More posts about this game">'
            + "".join(links) + "</nav>")


def build_post(p, posts, abs_):
    app = abs_[p["app"]]
    plain = re.sub("<[^>]+>", "", p["title"])
    mine = [q for q in posts if q["app"] == p["app"]]
    i = mine.index(p)
    older = mine[i + 1] if i + 1 < len(mine) else None
    newer = mine[i - 1] if i else None
    related = [q for q in mine if q["slug"] != p["slug"]][:3]
    if len(related) < 3:
        # A game's first posts have nothing of their own to point at, so top the
        # list up with the newest posts about anything else.
        seen = {q["slug"] for q in related} | {p["slug"]}
        related += [q for q in posts if q["slug"] not in seen][: 3 - len(related)]
    same_app = all(q["app"] == p["app"] for q in related)
    more = (
        f"""
  <aside class="related wrap-inner">
    <h2>{'More on ' + esc(app['short_name']) if same_app else 'More from the blog'}</h2>
    {post_items(related, abs_, show_app=not same_app, summary=True)}
  </aside>"""
        if related
        else ""
    )
    seo = SEO.get(p["url"], {})
    extra, faq_schema = seo_extras(p["url"])
    foot = '<div class="post-foot">'
    article = p["body"].strip()
    if extra:
        head, found, tail = article.partition(foot)
        article = head + extra.lstrip() + "\n\n" + found + tail
    cta = "\n    " + top_cta(abs_[seo["cta"]]) if seo else ""
    guides = ""
    if LINKS and p["app"] in BLACKJACK_APPS:
        guides = f"""
  <aside class="related wrap-inner" id="guides">
    <h2>Blackjack guides</h2>
    {link_list(["/guides/blackjack-basic-strategy.html", "/guides/how-to-play-blackjack-rules.html",
                "/guides/best-free-blackjack-app-no-internet.html"])}
  </aside>"""
    page(
        p["url"],
        title=seo.get("title") or fit_title(p["seo_title"]),
        description=seo.get("description") or p["seo_description"],
        og_title=plain,
        og_type="article",
        og_image="/img/og-card.png" if p["app"] == "VideoPoker" else None,
        published=p["date"],
        modified=p["modified"],
        body=f"""
<main class="post wrap">
  <div class="post-head">
    <p class="kicker"><a href="/blog/">Blog</a> · <a href="/blog/{app['slug']}/">{esc(app['short_name'])}</a> · <time datetime="{p['date']}">{nice_date(p['date'])}</time></p>
    <h1>{p['title']}</h1>
    <p class="standfirst">{p['standfirst']}</p>{cta}
  </div>

  <article class="post-body">
{article}
  </article>{guides}
{post_sequence(older, newer)}
{more}
</main>
""",
        group=app["slug"],
        header_app=app,
        schema=[
            {
                "@context": "https://schema.org",
                "@type": "BlogPosting",
                "headline": plain,
                "description": p["description"],
                "datePublished": p["date"],
                "dateModified": p["modified"],
                "inLanguage": "en",
                "wordCount": p["words"],
                "articleSection": app["short_name"],
                "author": {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR},
                "publisher": {"@type": "Organization", "@id": ORG_ID, "name": STUDIO,
                              "logo": {"@type": "ImageObject", "url": SITE + "/img/mark-512.png"}},
                "image": SITE + ("/img/og-card.png" if p["app"] == "VideoPoker" else DEFAULT_OG),
                "mainEntityOfPage": {"@type": "WebPage", "@id": SITE + p["url"]},
                "isPartOf": {"@type": "Blog", "@id": SITE + "/blog/", "name": f"{STUDIO} blog"},
                "about": {"@type": "MobileApplication", "name": app["name"], "url": SITE + app["url"]},
            },
            breadcrumb(("Home", "/"), ("Blog", "/blog/"), (app["short_name"], f"/blog/{app['slug']}/"), (plain, None)),
            *faq_schema,
        ],
    )


def skill_items(skills, summary=False):
    rows = []
    for p in skills:
        rows.append(
            f"""    <article class="post-item">
      <time datetime="{p['date']}">{nice_date(p['date'])}</time>
      <div>
        <h3><a href="{p['url']}">{esc(p['title'])}</a></h3>
        <p>{esc(p['summary'] if summary else p['description'])}</p>
      </div>
    </article>"""
        )
    return '<div class="post-list">\n' + "\n".join(rows) + "\n  </div>"


def skill_schema(skills, url, name):
    return {
        "@context": "https://schema.org",
        "@type": "Blog",
        "@id": SITE + url,
        "name": name,
        "url": SITE + url,
        "publisher": {"@type": "Organization", "@id": ORG_ID, "name": STUDIO},
        "blogPost": [
            {"@type": "BlogPosting", "headline": re.sub("<[^>]+>", "", p["title"]), "url": SITE + p["url"],
             "datePublished": p["date"], "description": p["description"]}
            for p in skills
        ],
    }


def build_skills(skills):
    latest = skills[0]["modified"] if skills else None
    page(
        "/skills/",
        title=fit_title("Skills — notes on AI coding skills"),
        description="Short notes on AI coding-agent skills: what each one is, what it does, and how to install it.",
        og_title=f"{STUDIO} skills",
        body=f"""
<main class="post wrap">
  <div class="post-head">
    <h1>Skills</h1>
    <p class="standfirst">Short notes on AI coding-agent skills: what each one is, what it does, and how to install it.</p>
  </div>
  {skill_items(skills)}
</main>
""",
        group="Skills",
        schema=[skill_schema(skills, "/skills/", f"{STUDIO} skills"), breadcrumb(("Home", "/"), ("Skills", None))],
    )
    for i, p in enumerate(skills):
        older = skills[i + 1] if i + 1 < len(skills) else None
        newer = skills[i - 1] if i else None
        build_skill(p, older, newer, skills)


def build_skill(p, older, newer, skills):
    plain = re.sub("<[^>]+>", "", p["title"])
    links = []
    if older:
        links.append(f'<a class="seq older" href="{older["url"]}"><span>Previous post</span>{esc(older["title"])}</a>')
    if newer:
        links.append(f'<a class="seq newer" href="{newer["url"]}"><span>Next post</span>{esc(newer["title"])}</a>')
    sequence = (
        '<nav class="post-seq wrap-inner" aria-label="More skill notes">' + "".join(links) + "</nav>"
        if links else ""
    )
    others = [q for q in skills if q["slug"] != p["slug"]][:3]
    more = (
        f"""
  <aside class="related wrap-inner">
    <h2>More skills</h2>
    {skill_items(others, summary=True)}
  </aside>"""
        if others else ""
    )
    page(
        p["url"],
        title=fit_title(p["seo_title"]),
        description=p["seo_description"],
        og_title=plain,
        og_type="article",
        published=p["date"],
        modified=p["modified"],
        body=f"""
<main class="post wrap">
  <div class="post-head">
    <p class="kicker"><a href="/skills/">Skills</a> · <time datetime="{p['date']}">{nice_date(p['date'])}</time></p>
    <h1>{esc(p['title'])}</h1>
    <p class="standfirst">{esc(p['standfirst'])}</p>
  </div>

  <article class="post-body">
{p['body'].strip()}
  </article>
{sequence}
{more}
</main>
""",
        group="Skills",
        schema=[
            {
                "@context": "https://schema.org",
                "@type": "BlogPosting",
                "headline": plain,
                "description": p["description"],
                "datePublished": p["date"],
                "dateModified": p["modified"],
                "inLanguage": "en",
                "wordCount": p["words"],
                "articleSection": "Skills",
                "author": {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR},
                "publisher": {"@type": "Organization", "@id": ORG_ID, "name": STUDIO,
                              "logo": {"@type": "ImageObject", "url": SITE + "/img/mark-512.png"}},
                "image": SITE + DEFAULT_OG,
                "mainEntityOfPage": {"@type": "WebPage", "@id": SITE + p["url"]},
                "isPartOf": {"@type": "Blog", "@id": SITE + "/skills/", "name": f"{STUDIO} skills"},
            },
            breadcrumb(("Home", "/"), ("Skills", "/skills/"), (plain, None)),
        ],
    )


def guide_cta(g):
    app = {"play_url": esc(g["play_url"], quote=True), "slug": g.get("app", g["package"])}
    page_link = f' · <a href="/{g["app"]}/">About the game</a>' if g.get("app") else ""
    return f"""<div class="cta-row">
    {play_button(app, label=f"Get {g['app_name']} on Google Play")}
    <p class="cta-note">{esc(g['app_name'])} · free on Android{page_link}</p>
  </div>"""


# The hub groups guides by the game they go with. The last group, apps None, takes the rest.
GUIDE_GROUPS = (
    ("Blackjack guides", BLACKJACK_APPS,
     "Guides for playing blackjack (21) on a phone: the rules, the basic strategy chart, how to find a free "
     "blackjack app that really works offline, and how to make the cards and totals easy to see and hear."),
    ("Video poker and poker guides", ("VideoPoker", "OmahaPoker", "PokerVsDealer", "HoldemCoach"),
     "Strategy charts for video poker, and the rules and hand rankings of poker games such as Omaha."),
    ("Racing and riding guides", ("PinkSlipKings", "DirtBikeFlorida"),
     "Tuning, launch and riding tips for drag racing and dirt bike games, and how to pick one that plays offline."),
    ("Pool guides", ("EightBallsPool",),
     "The rules of 8-ball and 9-ball pool, explained for beginners."),
    ("App how-tos", None,
     "Step-by-step how-tos for our Android tools."),
)


def build_guides(guides):
    sections, placed = [], set()
    for heading, group_apps, intro in GUIDE_GROUPS:
        mine = [g for g in guides if g["slug"] not in placed and (group_apps is None or g.get("app") in group_apps)]
        if not mine:
            continue
        placed.update(g["slug"] for g in mine)
        sections.append(f"""<section>
  <h2>{heading}</h2>
  <p class="section-lede">{intro}</p>
  {skill_items(mine)}
</section>""")
    page(
        "/guides/",
        title=fit_title("Blackjack, poker and game guides for Android"),
        description="Free guides for Android card and casino games: blackjack rules, basic strategy charts, "
                    "offline blackjack apps, video poker strategy and Omaha poker rules.",
        og_title=f"{STUDIO} guides",
        body=f"""
<main class="post wrap">
  <div class="post-head">
    <h1>Guides</h1>
    <p class="standfirst">Rules, strategy charts and how-to guides for the games we make, written to be useful whether or not you play ours.</p>
  </div>
  {chr(10).join(sections)}
</main>
""",
        group="Guides",
        schema=[
            {"@context": "https://schema.org", "@type": "CollectionPage", "@id": SITE + "/guides/",
             "name": f"{STUDIO} guides", "url": SITE + "/guides/",
             "publisher": {"@type": "Organization", "@id": ORG_ID, "name": STUDIO},
             "hasPart": [{"@type": "Article", "headline": re.sub("<[^>]+>", "", g["title"]),
                          "url": SITE + g["url"]} for g in guides]},
            breadcrumb(("Home", "/"), ("Guides", None)),
        ],
    )
    for g in guides:
        build_guide(g, guides)


def build_guide(g, guides):
    plain = re.sub("<[^>]+>", "", g["title"])
    # Guides for the same game first (sorted is stable, so each part keeps date order).
    others = sorted((q for q in guides if q["slug"] != g["slug"]), key=lambda q: q.get("app") != g.get("app"))[:5]
    body = g["body"].strip()
    if g.get("image"):
        w, h = image_size(STATIC / g["image"].lstrip("/"))
        shot = (f'\n<figure class="chart shot"><img src="{g["image"]}" width="{w}" height="{h}" '
                f'alt="{esc(g["image_alt"], quote=True)}" loading="lazy"></figure>')
        body = body.replace("</p>", "</p>" + shot, 1)
    more = (
        f"""
  <aside class="related wrap-inner">
    <h2>More guides</h2>
    {skill_items(others, summary=True)}
  </aside>"""
        if others else ""
    )
    seo = SEO.get(g["url"], {})
    extra, faq_schema = seo_extras(g["url"])
    header_app = {"status": "live", "play_url": esc(g["play_url"], quote=True), "slug": g.get("app", g["package"])}
    page(
        g["url"],
        title=seo.get("title") or fit_title(g["seo_title"]),
        description=seo.get("description") or g["seo_description"],
        og_title=plain,
        og_type="article",
        og_image=g.get("image"),
        published=g["date"],
        modified=g["modified"],
        header_app=header_app,
        body=f"""
<main class="post wrap">
  <div class="post-head">
    <p class="kicker"><a href="/guides/">Guides</a> · <time datetime="{g['modified']}">Updated {nice_date(g['modified'])}</time></p>
    <h1>{esc(g['title'])}</h1>
    <p class="standfirst">{esc(g['standfirst'])}</p>
  {guide_cta(g)}
  </div>

  <article class="post-body">
{body}{extra}
  </article>
  <div class="wrap-inner">
  {guide_cta(g)}
  </div>
{more}
</main>
""",
        group="Guides",
        schema=[
            {
                "@context": "https://schema.org",
                "@type": "Article",
                "headline": plain,
                "description": g["description"],
                "datePublished": g["date"],
                "dateModified": g["modified"],
                "inLanguage": "en",
                "wordCount": g["words"],
                "articleSection": "Guides",
                "author": {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR, "url": SITE + "/"},
                "publisher": {"@type": "Organization", "@id": ORG_ID, "name": STUDIO,
                              "logo": {"@type": "ImageObject", "url": SITE + "/img/mark-512.png"}},
                "image": SITE + (g.get("image") or DEFAULT_OG),
                "mainEntityOfPage": {"@type": "WebPage", "@id": SITE + g["url"]},
                "about": {"@id": g["store_url"]},
            },
            {
                "@context": "https://schema.org",
                "@type": "SoftwareApplication",
                "@id": g["store_url"],
                "name": g["app_name"],
                "operatingSystem": "Android",
                "applicationCategory": "GameApplication",
                "url": g["store_url"],
                **({"image": SITE + f"/img/apps/{g['app']}/icon.jpg"} if g.get("app") else {}),
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
                "author": {"@type": "Organization", "@id": ORG_ID, "name": STUDIO},
            },
            breadcrumb(("Home", "/"), ("Guides", "/guides/"), (plain, None)),
            *faq_schema,
        ],
    )


def build_legal(apps, abs_):
    for path in sorted((CONTENT / "legal").glob("*.html")):
        meta, body = read_front(path)
        policies = "\n".join(
            f'  <li><a href="{a["privacy_url"]}">{esc(a["name"])}</a></li>' if a["privacy_url"]
            else f'  <li>{esc(a["name"])}: write to <a href="mailto:{EMAIL}">{EMAIL}</a></li>'
            for a in apps
        )
        body = body.replace("<!-- @app-policies -->", f"<ul>\n{policies}\n</ul>")
        page(
            meta["path"],
            title=meta["title"],
            description=meta["description"],
            body=f'<main class="doc wrap">\n{body}\n</main>',
            group="Legal",
            header_app=abs_.get(meta.get("app")),
            robots="noindex, follow",
        )


def build_404(apps):
    # GitHub Pages paths are case-sensitive; send /videopoker, /OMAHAPOKER/ etc. to the real page.
    known = {}
    for a in apps:
        known[a["url"].lower()] = a["url"]
        known[f"/blog/{a['slug']}/".lower()] = f"/blog/{a['slug']}/"
    # This runs before the GA tag. A hit that is really a redirect sets the flag
    # and leaves, so it is never counted as a visit to "Page not found"; only a
    # genuine miss reaches gtag.
    # A miss inside a language keeps its language: /es/videopoker goes to
    # /es/VideoPoker/, not to the English page. The locale list is filled in at
    # emit(), once it is known which languages were actually published.
    script = (
        "<script>(function(){var m=" + json.dumps(known) + ",L=" + LOCALES_MARKER + ";"
        "var p=location.pathname.toLowerCase(),pre='';"
        "for(var i=0;i<L.length;i++){var c='/'+L[i].toLowerCase();"
        "if(p===c||p.indexOf(c+'/')===0){pre='/'+L[i];p=p.slice(c.length)||'/';break;}}"
        "if(!p.endsWith('/'))p+='/';"
        "var t=m[p];if(t&&pre+t!==location.pathname){window.__redirecting=true;"
        "location.replace(pre+t+location.search+location.hash);}})();</script>"
    )
    page(
        "/404.html",
        title=fit_title("Page not found"),
        description="This page does not exist.",
        body="""
<main class="doc wrap">
  <h1>Page not found</h1>
  <p>Nothing lives at this address. Try the <a href="/">list of apps</a>, the <a href="/blog/">blog</a>, or <a href="/skills/">skills</a>.</p>
</main>
""",
        group="404",
        robots="noindex",
        canonical=False,
        pre_head=script,
    )


def build_sitemap(apps, posts, built, guides=(), skills=()):
    latest = posts[0]["modified"] if posts else None
    def app_mod(a):
        # An app page lists its own posts and guides, so it genuinely changes when one lands.
        mine = [p["modified"] for p in [*posts, *guides] if p.get("app") == a["slug"]]
        return max(mine) if mine else None

    urls = [("/", latest)] + [(a["url"], app_mod(a)) for a in apps] + [("/blog/", latest)]
    for a in apps:
        mine = [p for p in posts if p["app"] == a["slug"]]
        if mine:
            urls.append((f"/blog/{a['slug']}/", max(p["modified"] for p in mine)))
    urls += [(p["url"], p["modified"]) for p in posts]
    if guides:
        urls.append(("/guides/", max(g["modified"] for g in guides)))
        urls += [(g["url"], g["modified"]) for g in guides]
    if skills:
        urls.append(("/skills/", max(p["modified"] for p in skills)))
        urls += [(p["url"], p["modified"]) for p in skills]
    # Only indexable pages (see indexable()); noindex ones stay out. The hreflang sets are on the pages themselves.
    rows = "\n".join(
        f"  <url><loc>{SITE}{prefix + u}</loc>"
        + (f"<lastmod>{m}</lastmod>" if m else "") + "</url>"
        for u, m in urls
        for prefix, code in [("", "en")] + [(f"/{c}", c) for c in sorted(built.get(u, {}))]
        if indexable(u, code, posts)
    )
    (OUT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}\n</urlset>\n'
    )


def build_feed(posts, abs_, locale, mem=None, built=None):
    """The RSS feed for one language, at /feed.xml or /<code>/feed.xml.

    A language's feed carries only the posts that language actually publishes,
    so a reader is never handed an English article through a Spanish feed. A
    language with no posts yet still gets an empty feed, because every page in
    it links to one.
    """
    def say(text):
        return (mem.get(text) if mem else None) or text

    mine = [p for p in posts
            if locale.is_default or locale.code in (built or {}).get(p["url"], {})]
    items = []
    for p in mine[:20]:
        app = abs_[p["app"]]
        items.append(
            f"""  <item>
    <title>{esc(say(re.sub("<[^>]+>", "", p["title"])))}</title>
    <link>{SITE}{locale.path(p['url'])}</link>
    <guid isPermaLink="true">{SITE}{locale.path(p['url'])}</guid>
    <pubDate>{rfc822(p['date'])}</pubDate>
    <category>{esc(app['short_name'])}</category>
    <description>{esc(say(p['description']))}</description>
  </item>"""
        )
    feed_url = locale.path(FEED)
    newest = mine[0]["modified"] if mine else posts[0]["modified"]
    (OUT / feed_url.lstrip("/")).parent.mkdir(parents=True, exist_ok=True)
    (OUT / feed_url.lstrip("/")).write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{esc(say(FEED_TITLE))}</title>
  <link>{SITE}{locale.path('/blog/')}</link>
  <atom:link href="{SITE}{feed_url}" rel="self" type="application/rss+xml"/>
  <description>{esc(say(FEED_DESCRIPTION))}</description>
  <language>{locale.code}</language>
  <lastBuildDate>{rfc822(newest)}</lastBuildDate>
{chr(10).join(items)}
</channel>
</rss>
"""
    )


def collect():
    """Build every English page into PAGES, touching no disk. (apps, posts, abs_)

    tools/translate.py calls this to learn what text the site contains without
    producing a site.
    """
    apps = load_apps()
    abs_ = {a["slug"]: a for a in apps}
    posts = load_posts(abs_)
    skills = load_skills()
    guides = load_guides()
    TITLES.update({p["url"]: p["title"] for p in posts})
    TITLES.update({g["url"]: esc(g["title"]) for g in guides})

    def build_all():
        PAGES.clear()
        build_home(apps, posts, abs_, skills, guides)
        for app in apps:
            build_app(app, apps, posts, abs_, guides)
        build_blog(apps, posts, abs_)
        build_skills(skills)
        build_guides(guides)
        build_legal(apps, abs_)
        build_404(apps)
        redirect("/terms.html", "/VideoPoker/terms.html")
        # Old addresses that now 404, in both the /x and /x/ forms.
        for old, target in (("/dirtbike", "/DirtBikeFlorida/"), ("/salary", "/")):
            redirect(old + "/", target)
            redirect(old + ".html", target)

    global LINKS
    SEO.clear()
    LINKS = False
    build_all()
    plain = dict(PAGES)
    SEO.update(json.loads((CONTENT / "seo.json").read_text()))
    build_all()
    extras = dict(PAGES)
    LINKS = True
    build_all()
    BASE_PAGES.clear()
    for path, final in PAGES.items():
        older = [t for t in dict.fromkeys((extras[path], plain[path])) if t != final]
        if older:
            BASE_PAGES[path] = older
    return apps, posts, skills, guides, abs_


def main():
    requested = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--locales=")), None)
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(STATIC, OUT)
    apps, posts, skills, guides, abs_ = collect()

    built, memories, wanted = localize_site(requested)
    emit(built, memories, wanted, posts)
    published = sorted({code for page in built.values() for code in page})
    build_sitemap(apps, posts, built, guides, skills)
    build_feed(posts, abs_, DEFAULT_LOCALE)
    for loc in wanted:
        if loc.code in published:
            build_feed(posts, abs_, loc, memories[loc.code], built)

    languages = f"{len(published) + 1} languages" if published else "English only"
    print(f"built {sum(1 for _ in OUT.rglob('*.html'))} pages into "
          f"{OUT.relative_to(ROOT)}/ ({languages})")

    if "--serve" in sys.argv:
        import functools, http.server, io, urllib.parse

        class Pages(http.server.SimpleHTTPRequestHandler):
            """Serve _site the way GitHub Pages does, so what works here works live.

            Paths are case-sensitive and a miss returns 404.html with a real 404.
            On macOS alone, /videopoker/ would quietly resolve to /VideoPoker/ and
            hide both the broken link and the redirect that handles it.
            """

            def send_head(self):
                rel = urllib.parse.unquote(urllib.parse.urlparse(self.path).path).lstrip("/")
                if rel.endswith("/") or not rel:
                    rel += "index.html"
                if exists_exact(OUT / rel):
                    return super().send_head()
                body = (OUT / "404.html").read_bytes()
                self.send_response(404)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                return io.BytesIO(body)

        handler = functools.partial(Pages, directory=str(OUT))
        print("serving http://localhost:8000")
        http.server.ThreadingHTTPServer(("", 8000), handler).serve_forever()


if __name__ == "__main__":
    main()
