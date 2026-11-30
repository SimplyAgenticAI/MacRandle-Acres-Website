"""Prompt pack files and the owner review page.

The markdown files in prompt_pack_draft_files/ stay in the repo. The public
review page lists each file's H1 only. It does not render the recipe and it
does not offer the .md download. Paid delivery reads these same files.
"""
import io
import os
import zipfile
from html import escape

import prompt_overrides

BASE = os.path.dirname(os.path.abspath(__file__))
DIR_NAME = "prompt_pack_draft_files"
DIR = os.path.join(BASE, DIR_NAME)

# The whole catalog, in review-page order. These ten files are the offer.
# Do not add an eleventh pack here.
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
NOTE = (
    "The full recipes are no longer on this page and are delivered after a paid checkout."
)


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


def option_labels():
    """Public H1 titles, in catalog order. Shown on the $49 dropdowns."""
    return tuple(title_of(name) for name in FILES)


def _without_draft_line(raw):
    """Drop the draft-status line. Everything else stays byte for byte."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if DRAFT_LINE not in text:
        return raw
    kept = []
    for line in text.splitlines(keepends=True):
        if line.rstrip("\r\n") == DRAFT_LINE:
            continue
        kept.append(line)
    return "".join(kept).encode("utf-8")


def paid_file_bytes(name):
    """Buyer bytes for one catalog file.

    A saved admin edit is used when one exists. Otherwise the repo file is
    used. The draft-status line is removed and nothing else is rewritten.
    """
    saved = prompt_overrides.read_override_for_paid_file(name)
    if saved is not None:
        cleaned = _without_draft_line(saved)
        if cleaned is not None:
            return cleaned
    return _without_draft_line(file_bytes(name))


def zip_bytes(names):
    """Zip paid copies of the named catalog files. Names must be in FILES."""
    unknown = [name for name in names if name not in FILES]
    if unknown:
        raise KeyError(unknown[0])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            info = zipfile.ZipInfo(filename=name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, paid_file_bytes(name))
    return buf.getvalue()


def _index_html():
    items = ["<li>%s</li>" % escape(title_of(name), quote=False) for name in FILES]
    return '<ol class="draft-index">%s</ol>' % "".join(items)


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prompt pack drafts | Lucid Marketing, by MacRandle Acres</title>
<meta name="description" content="Owner review list of prompt pack titles. The full recipes are not on this page.">
<meta name="robots" content="noindex">
<meta name="theme-color" content="#234F3D">
<meta property="og:title" content="Prompt pack drafts | Lucid Marketing, by MacRandle Acres">
<meta property="og:description" content="Owner review list of prompt pack titles. The full recipes are not on this page.">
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
 --green:#234F3D; --ink:#2D2D2D; --ink2:#5c635e;
 --bg:#F8F7F3; --card:#ffffff;
 --bd:rgba(35,79,61,.16); --bd-soft:rgba(35,79,61,.10);
 --shadow-sm:0 8px 24px rgba(35,49,40,.10);
 --maxw:860px;
}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Inter',system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--ink);line-height:1.6;-webkit-font-smoothing:antialiased}
h1{font-family:'Fraunces',Georgia,serif;letter-spacing:-.02em;line-height:1.15;color:var(--ink)}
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
section.drafts{padding:28px 0 48px}
.note{color:var(--ink2);font-size:16px;margin:0 0 18px}
.draft-index{list-style:decimal;margin:0;padding-left:1.3em;display:grid;gap:10px}
.draft-index li{background:var(--card);border:1px solid var(--bd-soft);border-radius:14px;padding:12px 14px;box-shadow:var(--shadow-sm);font-family:'Fraunces',Georgia,serif;font-size:18px;font-weight:600;color:var(--green)}
.nav-back:focus-visible{outline:2px solid var(--green);outline-offset:3px}
footer{background:linear-gradient(180deg,#1c4032,#152e24);color:rgba(246,244,236,.72);padding:36px 0;text-align:center}
footer a{color:#e0b862;font-weight:700;text-decoration:none}
footer .tag{font-family:'Fraunces',Georgia,serif;font-style:italic;color:#e0b862;margin-bottom:8px}
footer nav{margin-top:10px;font-size:14px}
footer nav a{margin:0 8px}
@media(max-width:640px){
 .nav-in{flex-wrap:wrap}
 .brand-main{font-size:16px}
 .hero{padding:36px 0 4px}
}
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
  <p class="lead">This page is for the site owner. It lists the prompt pack titles on file. This page is not a purchase. Checkout is not offered here.</p>
 </div>
</header>
<section class="drafts" data-live-check="sp-pack-drafts-review">
 <div class="wrap">
  <p class="note">__NOTE__</p>
  __INDEX__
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
    return _PAGE.replace("__NOTE__", escape(NOTE, quote=False)).replace("__INDEX__", _index_html())
