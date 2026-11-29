"""Owner review page for the prompt pack drafts.

The markdown files in prompt_pack_draft_files/ are the attached drafts.
Downloads return those bytes unchanged. This module only renders them
so the owner can read the same text on the page.
"""
import os
import re
from html import escape

BASE = os.path.dirname(os.path.abspath(__file__))
DIR_NAME = "prompt_pack_draft_files"
DIR = os.path.join(BASE, DIR_NAME)

# Public filenames, in the order the review page lists them.
FILES = (
    "gmail-manager-pack.md",
    "linkedin-manager-pack.md",
    "tiktok-manager-pack.md",
    "meta-manager-pack.md",
    "youtube-manager-pack.md",
    "skool-manager-pack.md",
    "gpt-manager-pack.md",
    "stripe-manager-pack.md",
    "gohighlevel-manager-pack.md",
    "google-business-manager-pack.md",
)

DRAFT_LINE = "Draft for review. Not part of a live product yet."
# These two attached files do not contain DRAFT_LINE. Do not add it.
FILES_WITHOUT_DRAFT_LINE = frozenset({
    "gmail-manager-pack.md",
    "linkedin-manager-pack.md",
})

PAGE_PATH = "/prompt-pack-drafts"
ORIGIN = "https://www.macrandleacres.com"


def file_path(name):
    if name not in FILES:
        raise KeyError(name)
    return os.path.join(DIR, name)


def file_bytes(name):
    with open(file_path(name), "rb") as handle:
        return handle.read()


def file_text(name):
    return file_bytes(name).decode("utf-8")


def title_of(name):
    for line in file_text(name).splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return name


def download_path(name):
    return PAGE_PATH + "/" + name


def _esc(text):
    return escape(text, quote=False)


def _inline(text):
    safe = _esc(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", safe)


def _is_block_start(line):
    if line.startswith("```") or line.startswith("# ") or line.startswith("## ") or line.startswith("- "):
        return True
    return re.match(r"\d+\. ", line) is not None


def render_markdown(text):
    """Render the small markdown subset these drafts use. Text is escaped."""
    lines = text.splitlines()
    parts = []
    i = 0
    count = len(lines)
    while i < count:
        line = lines[i]
        if line.startswith("```"):
            i += 1
            buf = []
            while i < count and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            if i < count and lines[i].startswith("```"):
                i += 1
            parts.append("<pre><code>%s</code></pre>" % _esc("\n".join(buf)))
            continue
        if line.startswith("## "):
            parts.append("<h3>%s</h3>" % _inline(line[3:].strip()))
            i += 1
            continue
        if line.startswith("# "):
            parts.append("<h2>%s</h2>" % _inline(line[2:].strip()))
            i += 1
            continue
        if line.startswith("- "):
            items = []
            while i < count and lines[i].startswith("- "):
                items.append("<li>%s</li>" % _inline(lines[i][2:].strip()))
                i += 1
            parts.append("<ul>%s</ul>" % "".join(items))
            continue
        if re.match(r"\d+\. ", line):
            items = []
            while i < count and re.match(r"\d+\. ", lines[i] or ""):
                item = re.sub(r"^\d+\. ", "", lines[i], count=1)
                items.append("<li>%s</li>" % _inline(item.strip()))
                i += 1
            parts.append("<ol>%s</ol>" % "".join(items))
            continue
        if line.strip() == "":
            i += 1
            continue
        buf = [line.strip()]
        i += 1
        while i < count and lines[i].strip() and not _is_block_start(lines[i]):
            buf.append(lines[i].strip())
            i += 1
        parts.append("<p>%s</p>" % _inline(" ".join(buf)))
    return "\n".join(parts)


def _index_html():
    items = []
    for name in FILES:
        title = _esc(title_of(name))
        href = _esc(download_path(name))
        stem = _esc(name[:-3])
        items.append(
            '<li><a class="jump" href="#%s">%s</a>'
            '<a class="dl" href="%s">Download %s</a></li>'
            % (stem, title, href, _esc(name))
        )
    return '<ol class="draft-index">%s</ol>' % "".join(items)


def _articles_html():
    blocks = []
    for name in FILES:
        stem = _esc(name[:-3])
        href = _esc(download_path(name))
        body = render_markdown(file_text(name))
        blocks.append(
            '<article class="draft" id="%s">'
            '<p class="draft-dl"><a class="dl" href="%s">Download %s</a></p>'
            '<div class="draft-body">%s</div>'
            "</article>"
            % (stem, href, _esc(name), body)
        )
    return "\n".join(blocks)


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prompt pack drafts | Lucid Marketing, by MacRandle Acres</title>
<meta name="description" content="Owner review of the prompt pack drafts. Read each draft here or download the markdown file. Not a purchase. Checkout is not offered here.">
<meta name="robots" content="noindex">
<meta name="theme-color" content="#234F3D">
<meta property="og:title" content="Prompt pack drafts | Lucid Marketing, by MacRandle Acres">
<meta property="og:description" content="Owner review of the prompt pack drafts. Read each draft here or download the markdown file. Not a purchase. Checkout is not offered here.">
<meta property="og:type" content="website">
<meta property="og:url" content="https://www.macrandleacres.com/prompt-pack-drafts">
<meta property="og:image" content="https://www.macrandleacres.com/og-v5.jpg">
<link rel="canonical" href="https://www.macrandleacres.com/prompt-pack-drafts">
<link rel="icon" href="/favicon.ico">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,500;0,9..144,600;0,9..144,700;1,9..144,500&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
:root{
 --green:#234F3D; --green-d:#1a3b2d;
 --ink:#2D2D2D; --ink2:#5c635e; --ink3:#8a8f88;
 --bg:#F8F7F3; --card:#ffffff; --cream:#f6f4ec;
 --gold:#c79a3b; --gold-d:#a97f2a;
 --bd:rgba(35,79,61,.16); --bd-soft:rgba(35,79,61,.10);
 --shadow:0 22px 55px rgba(35,49,40,.14); --shadow-sm:0 8px 24px rgba(35,49,40,.10);
 --maxw:860px;
}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:'Inter',system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--ink);line-height:1.6;-webkit-font-smoothing:antialiased}
h1,h2,h3{font-family:'Fraunces',Georgia,serif;letter-spacing:-.02em;line-height:1.15;color:var(--ink)}
a{color:inherit}
.wrap{max-width:var(--maxw);margin:0 auto;padding:0 24px}
.bgwash{position:fixed;inset:0;z-index:-2;background:
 radial-gradient(900px 520px at 50% -12%,rgba(199,154,59,.12),transparent 62%),
 radial-gradient(760px 620px at 10% 8%,rgba(35,79,61,.06),transparent 60%),
 var(--bg)}
.nav{position:sticky;top:0;z-index:50;backdrop-filter:blur(12px);background:rgba(248,247,243,.9);border-bottom:1px solid var(--bd-soft)}
.nav-in{display:flex;align-items:center;justify-content:space-between;gap:16px;min-height:70px;padding:10px 0}
.brand-main{display:flex;align-items:center;gap:11px;font-weight:700;font-size:18px;color:var(--green);text-decoration:none}
.mark{position:relative;width:34px;height:34px;border-radius:50%;flex:0 0 auto;display:grid;place-items:center;background:radial-gradient(circle at 38% 34%,#fbf7ea,#e9e3cf 60%,#d8cfb0);box-shadow:0 0 0 1px rgba(35,79,61,.18),0 3px 10px rgba(35,49,40,.18)}
.mark span{font-family:'Fraunces',Georgia,serif;font-weight:700;font-size:18px;color:var(--green);line-height:1}
.nav-back{font-weight:700;font-size:14px;color:var(--green);text-decoration:underline;text-underline-offset:3px}
.hero{text-align:center;padding:56px 0 8px}
.eyebrow{display:inline-block;font-size:12px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--green);padding:6px 15px;border:1px solid var(--bd);border-radius:100px;background:rgba(35,79,61,.05);margin-bottom:16px}
.hero h1{font-size:clamp(34px,5vw,56px);font-weight:600;margin-bottom:12px;color:var(--green)}
.lead{font-size:clamp(16px,2.1vw,18.5px);color:var(--ink2);max-width:680px;margin:0 auto}
.note{margin-top:12px;color:var(--ink2);font-size:15.5px}
section.drafts{padding:28px 0 48px}
.draft-index{list-style:none;display:grid;gap:10px;margin:22px 0 28px;padding:0}
.draft-index li{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 16px;background:var(--card);border:1px solid var(--bd-soft);border-radius:14px;padding:12px 14px;box-shadow:var(--shadow-sm)}
.draft-index a.jump{font-family:'Fraunces',Georgia,serif;font-size:18px;font-weight:600;color:var(--green);text-decoration:none}
.draft-index a.jump:hover{text-decoration:underline}
.dl{display:inline-flex;align-items:center;font-weight:700;font-size:13.5px;color:var(--green);text-decoration:none;border:1px solid var(--bd);border-radius:10px;padding:8px 12px;background:#fff}
.dl:hover{border-color:var(--green)}
.dl:focus-visible,.nav-back:focus-visible,.jump:focus-visible{outline:2px solid var(--green);outline-offset:3px}
.draft{background:var(--card);border:1px solid var(--bd-soft);border-radius:18px;padding:22px 22px 8px;box-shadow:var(--shadow-sm);margin:0 0 18px}
.draft-dl{margin:0 0 14px}
.draft-body h2{font-size:clamp(26px,4vw,34px);font-weight:600;color:var(--green);margin:0 0 10px}
.draft-body h3{font-size:22px;font-weight:600;color:var(--green);margin:18px 0 8px}
.draft-body p{color:var(--ink2);font-size:16px;line-height:1.65;margin:0 0 12px}
.draft-body ul,.draft-body ol{margin:0 0 14px;padding-left:1.25em;color:var(--ink2);font-size:16px;line-height:1.6}
.draft-body li{margin:6px 0}
.draft-body strong{color:var(--ink);font-weight:700}
.draft-body pre{background:var(--cream);border-radius:12px;padding:14px 16px;overflow:auto;margin:0 0 14px;white-space:pre-wrap;word-break:break-word;font-size:14.5px;line-height:1.55;color:var(--ink)}
.draft-body code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
footer{background:linear-gradient(180deg,#1c4032,#152e24);color:rgba(246,244,236,.72);padding:36px 0;text-align:center}
footer a{color:var(--gold-l);font-weight:700;text-decoration:none}
footer .tag{font-family:'Fraunces',Georgia,serif;font-style:italic;color:#e0b862;margin-bottom:8px}
footer nav{margin-top:10px;font-size:14px}
footer nav a{margin:0 8px}
@media(max-width:640px){
 .nav-in{flex-wrap:wrap}
 .brand-main{font-size:16px}
 .hero{padding:36px 0 4px}
}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
</style>
</head>
<body>
<div class="bgwash" aria-hidden="true"></div>
<nav class="nav">
 <div class="wrap nav-in">
  <a class="brand-main" href="/"><span class="mark" aria-hidden="true"><span>M</span></span> MacRandle Acres</a>
  <a class="nav-back" href="/starter-prompts">Free AI Starter Prompts</a>
 </div>
</nav>
<header class="hero">
 <div class="wrap">
  <p class="eyebrow">Owner review</p>
  <h1>Prompt pack drafts</h1>
  <p class="lead">These drafts are for the site owner to read and download. This page is not a purchase. Checkout is not offered here.</p>
  <p class="note">Each pack below is the attached draft, rendered so you can read it. The download is that same markdown file.</p>
 </div>
</header>
<section class="drafts" data-live-check="sp-pack-drafts-review">
 <div class="wrap">
  __INDEX__
  __ARTICLES__
 </div>
</section>
<footer>
 <div class="wrap">
  <p class="tag">Lucid Marketing, by MacRandle Acres.</p>
  <p>Remove Friction. Accelerate Growth.</p>
  <nav aria-label="Footer">
   <a href="/">Home</a>
   <a href="/starter-prompts">Free AI Starter Prompts</a>
   <a href="/privacy">Privacy</a>
   <a href="/terms">Terms</a>
  </nav>
 </div>
</footer>
</body>
</html>
"""


def page_html():
    return _PAGE.replace("__INDEX__", _index_html()).replace("__ARTICLES__", _articles_html())
