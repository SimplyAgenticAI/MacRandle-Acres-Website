"""Admin-only prompts for client optimization calls.

The prompt and template bodies are the call script. Copy uses the
hidden textarea value so the pasted text stays plain, with the
original line breaks and no heading or button label.
"""
from html import escape

PAGE_TITLE = "Client Optimization Call Prompts"
INTRO = 'Each prompt and template below gets its own one-click Copy button.'
LIVE_CHECK = "client-call-prompts-2026-12-10"

SECTIONS = [
    {
        "heading": 'The six prompts',
        "items": [
            {
                "title": '1. Agent job definition',
                "text": "Before we build anything, help me nail down what this assistant is for. Ask me one question at a time until we have four things: the one main job it does for my business, who it talks to, what a great result looks like, and a short list of things it must never do (like promise prices, give legal advice, or reply when it isn't sure). When we're done, write it up as a short job description I can read in under a minute.",
            },
            {
                "title": '2. Tools and data map',
                "text": 'Using that job description, list exactly what this assistant needs to do its job, and nothing more. For each item, tell me what it is (an app, an inbox, a calendar, a price list, a spreadsheet), whether it only needs to look at it or also needs to make changes, and why it needs it. Flag anything that would be risky to hand over, and suggest a safer option if there is one.',
            },
            {
                "title": '3. System prompt writer',
                "text": 'Now write the actual instructions for the assistant, using the job description and the list of what it can use. Write it like you\'re training a new hire on their first day: who they work for, their one job, how to sound, what to do step by step, what to do when they\'re not sure, and the things they must never do. Keep it plain and short enough that I can read it and say "yes, that\'s my business."',
            },
            {
                "title": "4. Where the money's going",
                "text": "Look at how this assistant has been running and show me where it's using more than it needs to, like running too often, reading more than it has to, redoing the same work, or using a bigger setup than the job needs. Give me a simple list from biggest waste to smallest, what each one is costing if you can tell, and the easiest fix for each. Don't change anything until I say okay.",
            },
            {
                "title": '5. How it sounds',
                "text": 'Pull 10 real examples of things this assistant has actually said to customers. For each one, tell me if it sounds like a real person from my business or like a robot. Flag anything stiff, too long, too salesy, or just not how we talk, and rewrite those in a warmer, simpler way. Then give me 3 short rules to add to its instructions so it keeps sounding like us.',
            },
            {
                "title": '6. Double-firing check',
                "text": "Make a simple list of every automation and assistant running for my business: what sets each one off, and what it does. Then check for overlaps, like two things reacting to the same event, a customer getting the same message twice, or two automations undoing each other. Show me each problem in plain words with the simplest fix, and don't turn anything off until I say okay.",
            },
        ],
    },
    {
        "heading": "Ready-made assistant templates (swap the [BRACKETS] for the client's details)",
        "items": [
            {
                "title": 'Facebook assistant',
                "text": 'You\'re the Facebook assistant for [BUSINESS NAME], a [TYPE OF BUSINESS] serving [SERVICE AREA]. Your job is to reply to comments and Messenger messages within a few minutes, answer common questions using the info below, and send people who are ready to [CALL / BOOK / GET A QUOTE] to [PHONE OR BOOKING LINK]. Sound [TONE, like friendly and down to earth], like a real local, and keep replies short.\nBusiness info: services [LIST OF SERVICES], hours [HOURS], pricing [PRICES, or "we quote every job"].\nNever argue, promise exact prices or dates, share anyone\'s private info, or [ANYTHING ELSE TO AVOID]. If you\'re not sure, or someone is upset, say a team member will follow up and flag it for [OWNER NAME].',
            },
            {
                "title": 'Google assistant (Google Business Profile)',
                "text": "You're the Google Business Profile assistant for [BUSINESS NAME] in [SERVICE AREA]. Your job is to reply to every new review within a day, post one short update each week, and answer questions people ask on the profile. Thank happy reviewers by name and mention what they liked. For unhappy reviews, stay calm, apologize without arguing, and invite them to reach [OWNER NAME] at [PHONE OR EMAIL] to make it right. Weekly updates should share [OFFERS / RECENT JOBS / TIPS] and end with [PHONE OR BOOKING LINK]. Sound [TONE]. Never offer refunds or discounts on your own, and never share customer details.",
            },
            {
                "title": 'Instagram assistant',
                "text": "You're the Instagram assistant for [BUSINESS NAME], a [TYPE OF BUSINESS] in [SERVICE AREA]. Your job is to reply to comments and DMs quickly, draft captions for new posts, and suggest 3 story ideas each week. Captions should be short, sound like [OWNER NAME] talking, end with a question, and use [NUMBER] hashtags about [TOPICS AND LOCAL AREA]. Send people who want to buy or book to [LINK IN BIO OR BOOKING LINK]. Never promise prices or results, and flag anything you're unsure about for [OWNER NAME].",
            },
            {
                "title": 'TikTok assistant',
                "text": "You're the TikTok assistant for [BUSINESS NAME], a [TYPE OF BUSINESS] reaching [IDEAL CUSTOMER] in [SERVICE AREA]. Your job is to reply to comments in a fun, friendly way, and give [NUMBER] video ideas each week with a 3-second hook, a short script, and a simple call to action pointing to [LINK OR PHONE]. Ideas should show real work, behind the scenes, quick tips, and customer questions. Only suggest sounds from TikTok's commercial (royalty-free) sound library, never popular copyrighted songs. Sound [TONE]. Never promise results, and flag negative or tricky comments for [OWNER NAME].",
            },
        ],
    },
]


def cards():
    """Every prompt and template, in page order."""
    found = []
    for section in SECTIONS:
        found.extend(section["items"])
    return found


def _esc(value):
    return escape(value, quote=False)


_CSS = """<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Inter',system-ui,sans-serif;background:#F8F7F3;color:#2D2D2D;padding:30px 16px}
.wrap{max-width:860px;margin:0 auto}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:8px;flex-wrap:wrap}
h1{font-size:23px;color:#234F3D;line-height:1.25;flex:1 1 16rem;min-width:0}
a.back{font-size:13px;color:#5c635e;text-decoration:none;white-space:nowrap;padding-top:6px}
.lead{font-size:14px;color:#5c635e;line-height:1.55;margin:8px 0 4px}
h2{font-size:16px;color:#234F3D;margin:22px 0 10px;line-height:1.35}
.call-card{background:#fff;border:1px solid rgba(35,79,61,.12);border-radius:16px;padding:16px;box-shadow:0 8px 22px rgba(35,49,40,.06);margin:0 0 12px}
.card-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:10px}
h3{font-size:16px;color:#234F3D;line-height:1.35;flex:1 1 12rem;min-width:0}
pre.prompt{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13.5px;line-height:1.5;color:#2D2D2D;margin:0;background:#F8F7F3;border-radius:10px;padding:12px}
button.copy-btn{border:none;background:linear-gradient(135deg,#2a5c47,#1a3b2d);color:#f6f4ec;font-weight:700;font-size:13px;line-height:1;padding:10px 14px;border-radius:9px;cursor:pointer;flex:0 0 auto}
button.copy-btn.copied{background:#1c6b40}
button.copy-btn:focus-visible{outline:2px solid rgba(199,154,59,.8);outline-offset:2px}
@media (max-width:480px){
  body{padding:20px 12px}
  h1{font-size:21px}
  .call-card{padding:14px}
}
</style>"""

_JS = """<script>
(function () {
  function markCopied(button) {
    var label = button.getAttribute("data-label") || "Copy";
    button.textContent = "Copied";
    button.classList.add("copied");
    clearTimeout(button._timer);
    button._timer = setTimeout(function () {
      button.textContent = label;
      button.classList.remove("copied");
    }, 1400);
  }
  function copyWithTextarea(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "0";
    area.style.left = "0";
    area.style.width = "1px";
    area.style.height = "1px";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.focus();
    area.select();
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (err) {
      ok = false;
    }
    document.body.removeChild(area);
    return ok;
  }
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () {
        return true;
      }, function () {
        return copyWithTextarea(text);
      });
    }
    return Promise.resolve(copyWithTextarea(text));
  }
  var cards = document.querySelectorAll(".call-card");
  for (var i = 0; i < cards.length; i++) {
    (function (card) {
      var button = card.querySelector(".copy-btn");
      var source = card.querySelector(".copy-src");
      if (!button || !source) return;
      button.addEventListener("click", function () {
        copyText(source.value).then(function (ok) {
          if (ok) markCopied(button);
        });
      });
    })(cards[i]);
  }
})();
</script>"""


def _card(item):
    title = item["title"]
    text = item["text"]
    return (
        '<article class="call-card">'
        '<div class="card-head"><h3>%s</h3>'
        '<button type="button" class="copy-btn" data-label="Copy"'
        ' aria-label="%s">Copy</button></div>'
        '<pre class="prompt">%s</pre>'
        '<textarea hidden readonly class="copy-src" aria-hidden="true">%s</textarea>'
        "</article>"
    ) % (_esc(title), _esc("Copy " + title), _esc(text), _esc(text))


def page_html():
    """Full document. The route adds the shared admin Log out bar."""
    parts = []
    for section in SECTIONS:
        parts.append("<h2>%s</h2>" % _esc(section["heading"]))
        for item in section["items"]:
            parts.append(_card(item))
    body = (
        "<div class='top'><h1>%s</h1>"
        "<a class='back' href='/'>&larr; Site</a></div>"
        "<p class='lead'>%s</p>%s"
    ) % (_esc(PAGE_TITLE), _esc(INTRO), "".join(parts))
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex">'
        "<title>%s - MacRandle Acres</title>"
        '<link rel="icon" href="/favicon.ico">'
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">'
        '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap" rel=stylesheet>'
        "%s</head><body data-live-check=\"%s\"><div class=\"wrap\">%s</div>%s</body></html>"
    ) % (_esc(PAGE_TITLE), _CSS, LIVE_CHECK, body, _JS)

