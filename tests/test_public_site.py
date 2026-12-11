"""Public-site cleanup: positioning, booking links, SEO, and admin exposure."""
import json
import os
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import app as site


SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
ORIGIN = "https://www.macrandleacres.com"
MARKETING_PAGES = ("/", "/design", "/book", "/hub", "/ai-employee/start", "/privacy", "/terms", "/starter-prompts")


def _meta_description(html):
    match = re.search(r'<meta name="description" content="([^"]+)"', html)
    return match.group(1) if match else ""


def _canonical(html):
    match = re.search(r'<link rel="canonical" href="([^"]+)"', html)
    return match.group(1) if match else ""


def _sign_in(client, nxt="/"):
    site._RL.pop("login", None)
    page = client.get("/admin/login?next=" + nxt)
    token = re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)
    client.post("/admin/login", data={"password": "test-admin", "next": nxt, "csrf": token})
    return token


def _booking_mismatches(html):
    bad = []
    for match in re.finditer(r"<a\b([^>]*)>(.*?)</a>", html, re.I | re.S):
        attrs, inner = match.group(1), re.sub(r"<[^>]+>", " ", match.group(2))
        text = re.sub(r"\s+", " ", inner).strip()
        lowered = text.lower()
        if "schedule a call" not in lowered and not re.search(r"\bbook\b", lowered):
            continue
        href = re.search(r'href="([^"]*)"', attrs)
        url = href.group(1) if href else ""
        if not url.startswith("/book"):
            bad.append((text, url))
    return bad


class PublicSiteTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def test_positioning_is_not_real_estate_only_outside_that_section(self):
        home = self.client.get("/").get_data(as_text=True)
        nav = home.split("<nav", 1)[1].split("</nav>", 1)[0]
        hero = home.split('id="top"', 1)[1].split("</header>", 1)[0]
        self.assertNotIn("real estate", nav.lower())
        self.assertNotIn("real estate", hero.lower())
        self.assertIn("Growth Partner", hero)
        self.assertNotIn("For growing businesses", hero)
        self.assertIn("Remove Friction. Accelerate Growth.", hero)

        bio = re.search(r'data-edit="jeff_p_v7">(.*?)</p>', home, re.S).group(1)
        footer = re.search(r'data-edit="foot_copy_v7">(.*?)</span>', home, re.S).group(1)
        self.assertIn("work with businesses", bio)
        self.assertNotIn("small business", bio.lower())
        self.assertNotIn("real estate", bio.lower())
        self.assertIn("Helping businesses remove friction from growth.", footer)
        self.assertNotIn("real estate", footer.lower())
        self.assertNotIn('data-edit="jeff_p"', home)
        self.assertNotIn('data-edit="foot_copy"', home)

        hub = self.client.get("/hub").get_data(as_text=True)
        hub_nav = hub.split("<nav", 1)[1].split("</nav>", 1)[0]
        self.assertNotIn("real estate", hub_nav.lower())
        self.assertIn("Remove Friction. Accelerate Growth.", hub)
        self.assertIn('data-edit="foot_copy">Jeff Randle. All one place, on purpose.', hub)

    def test_old_content_keys_do_not_replace_the_new_defaults(self):
        """Stored jeff_p / foot_copy overrides no longer match an element, so the defaults show."""
        disk = {
            "jeff_p": "I work alongside real estate teams to close more deals.",
            "foot_copy": "Helping ambitious real estate teams remove friction from growth.",
        }
        with patch.object(site, "load_content", return_value=disk):
            home = self.client.get("/").get_data(as_text=True)
        self.assertIn('data-edit="jeff_p_v7">I\'m the founder of MacRandle Acres', home)
        self.assertIn("Helping businesses remove friction from growth.", home)
        self.assertNotRegex(home, r'data-edit="jeff_p"[^_]')
        self.assertNotRegex(home, r'data-edit="foot_copy"[^_]')

    def test_saved_re_p_sb_does_not_replace_the_broad_subhead(self):
        """A saved re_p_sb override no longer matches an element, so the new sentence shows."""
        old = (
            "I help real estate agents get seen, get conversations going, "
            "and turn them into clients on Facebook, Instagram and beyond."
        )
        new = (
            "I help small businesses and entrepreneurs get seen, get conversations going, "
            "and turn them into clients on Facebook, Instagram and beyond."
        )
        with patch.object(site, "load_content", return_value={"re_p_sb": old}):
            home = self.client.get("/").get_data(as_text=True)
        para = re.search(
            r'<p class="reveal" data-edit="re_p_sb_v2" data-live-check="broad-subhead-2026-12-03">(.*?)</p>',
            home,
        )
        self.assertIsNotNone(para)
        self.assertEqual(para.group(1), new)
        self.assertNotRegex(home, r'data-edit="re_p_sb"[^_]')
        self.assertNotIn(old, para.group(1))

    def test_retired_hub_ma_desc_is_left_out_of_page_and_api(self):
        """A saved hub ma_desc never reaches /hub or GET /api/content; ma_desc_lm does."""
        old = (
            "Your Fractional Growth Advisor, every month I find hidden opportunities "
            "to make your business more profitable, then build the systems to capture them."
        )
        live = "Saved ma_desc_lm still comes through from hub content."
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with open(os.path.join(tmp.name, "hub_content.json"), "w", encoding="utf-8") as f:
            json.dump({"ma_desc": old, "ma_desc_lm": live}, f)
        with patch.object(site, "DATA", tmp.name):
            hub = self.client.get("/hub").get_data(as_text=True)
            api = self.client.get("/api/content?page=hub")
        self.assertEqual(api.status_code, 200)
        body = api.get_json()
        self.assertNotIn(old, hub)
        self.assertNotIn('"ma_desc"', hub)
        self.assertIn(live, hub)
        self.assertIn('data-edit="ma_desc_lm"', hub)
        self.assertNotIn("ma_desc", body["content"])
        self.assertNotIn(old, json.dumps(body))
        self.assertEqual(body["content"]["ma_desc_lm"], live)

    def test_retired_monthly_plan_keys_stay_off_the_homepage(self):
        """Saved admin copy for the removed plans cannot republish those names or prices."""
        saved = {
            "t1_name": "Momentum",
            "t2_name": "Momentum Plus",
            "t3_name": "Rainmaker Elite",
            "t1_price": "$698 to $875",
            "t2_price": "$1,398 to $1,750",
            "t3_price": "$2,450 to $3,500",
            "pricing_eyebrow": "Monthly plans. Pick how much you want me to take on.",
            "pricing_h2hi": "level of growth",
            "pricing_p_v5": "Done for you, done with you, or I teach you how.",
            "pricing_p_v6": "Any three Ready-to-Run AI agents are $49. Done-for-you services are listed below.",
            "pricing_p_v7": "Any three Ready-to-Run AI agents are $49. Five done-for-you services are listed below.",
            "entry_49_btn": "Get any three, $49",
        }
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with open(os.path.join(tmp.name, "content.json"), "w", encoding="utf-8") as f:
            json.dump(saved, f)
        with patch.object(site, "DATA", tmp.name):
            home = self.client.get("/").get_data(as_text=True)
            api = self.client.get("/api/content?page=main")
        self.assertEqual(api.status_code, 200)
        body = api.get_json()["content"]
        for key in (
            "t1_name", "t2_name", "t3_name", "t1_price", "t2_price", "t3_price",
            "pricing_eyebrow", "pricing_h2hi", "pricing_p_v5", "pricing_p_v6", "pricing_p_v7",
        ):
            self.assertNotIn(key, body, key)
        self.assertEqual(body["entry_49_btn"], "Get any three, $49")
        for gone in (
            "Momentum",
            "Rainmaker",
            "Monthly plans. Pick how much you want me to take on.",
            "level of growth",
            "Done for you, done with you, or I teach you how.",
            "$698",
            "$1,398",
            "$2,450",
        ):
            self.assertNotIn(gone, home, gone)
        self.assertIn('data-edit="pricing_eyebrow_v2">Pricing</span>', home)
        self.assertIn('data-edit="pricing_p_v8">Any three Ready-to-Run AI agents are $49. Four done-for-you services are listed below.</p>', home)
        self.assertNotIn("Five done-for-you", home)
        self.assertNotIn("Done-for-you services are listed below.", home.split("Four done-for-you", 1)[0])
        self.assertIn('data-edit="entry_49_btn">Get any three, $49</span>', home)
        self.assertIn('data-live-check="single-49-cta-2026-12-02"', home)

    def test_booking_buttons_point_at_book(self):
        for path in MARKETING_PAGES:
            html = self.client.get(path).get_data(as_text=True)
            self.assertEqual(_booking_mismatches(html), [], path)
        self.assertNotIn("Schedule a Call", self.client.get("/").get_data(as_text=True))
        self.assertNotIn("Schedule a Call", self.client.get("/hub").get_data(as_text=True))

    def test_logged_out_footer_has_small_admin_sign_in(self):
        pages = (("/", "/"), ("/hub", "/hub"), ("/starter-prompts", "/starter-prompts"))
        for path, nxt in pages:
            html = self.client.get(path).get_data(as_text=True)
            footer = html.split("<footer>", 1)[1].split("</footer>", 1)[0]
            self.assertIn('class="foot-admin"', footer, path)
            self.assertIn('href="/admin/login?next=%s"' % nxt, footer, path)
            self.assertIn(">Admin sign-in</a>", footer, path)
            self.assertNotIn("btn-gold", footer.split('class="foot-admin"', 1)[1], path)
            self.assertNotIn("adminLink", html, path)
            self.assertNotIn("Admin · Edit site", html, path)
            self.assertNotIn("ADMIN EDITING", html, path)
            self.assertNotIn('id="adminBar"', html, path)
            self.assertNotIn("/admin/logout", html, path)
            self.assertNotIn(">Log out<", html, path)
            for comment in re.findall(r"<!--.*?-->", html, re.S):
                self.assertNotIn("/admin/login", comment, path)
        login = self.client.get("/admin/login")
        self.assertEqual(login.status_code, 200)
        body = login.get_data(as_text=True)
        self.assertIn("password", body.lower())
        self.assertIn('type=password', body)

    def test_canonicals_meta_and_favicon(self):
        expected = {
            "/": ORIGIN + "/",
            "/design": ORIGIN + "/design",
            "/book": ORIGIN + "/book",
            "/hub": ORIGIN + "/hub",
            "/ai-employee/start": ORIGIN + "/ai-employee/start",
            "/privacy": ORIGIN + "/privacy",
            "/terms": ORIGIN + "/terms",
            "/starter-prompts": ORIGIN + "/starter-prompts",
        }
        for path, canonical in expected.items():
            html = self.client.get(path).get_data(as_text=True)
            description = _meta_description(html)
            self.assertGreaterEqual(len(description), 50, path)
            self.assertLessEqual(len(description), 180, path)
            self.assertEqual(_canonical(html), canonical, path)
            self.assertNotIn("https://macrandleacres.com/", html)
            self.assertIn('href="/favicon.ico"', html)
        missing = self.client.get("/no-such-page-here")
        self.assertEqual(missing.status_code, 404)
        page = missing.get_data(as_text=True)
        self.assertIn("Page not found", page)
        self.assertIn("Remove Friction. Accelerate Growth.", page)
        self.assertIn("Lucid Marketing, by MacRandle Acres", page)
        self.assertGreaterEqual(len(_meta_description(page)), 40)
        self.assertIn('href="/favicon.ico"', page)
        icon = self.client.get("/favicon.ico")
        self.assertEqual(icon.status_code, 200)
        self.assertIn("icon", icon.content_type)
        self.assertGreater(len(icon.data), 100)

    def test_share_pages_have_descriptions_and_www_canonicals(self):
        cancel = self.client.get("/book/cancel").get_data(as_text=True)
        self.assertIn("Manage or cancel a booked call", _meta_description(cancel))
        self.assertEqual(_canonical(cancel), ORIGIN + "/book/cancel")

        room = self.client.get("/m/Room_1")
        self.assertEqual(room.status_code, 404)
        self.assertEqual(room.headers.get("X-Robots-Tag"), "noindex")
        self.assertIn('name="robots" content="noindex"', room.get_data(as_text=True))

        missing_audit = self.client.get("/audit/missing")
        self.assertEqual(missing_audit.status_code, 404)
        audit_html = missing_audit.get_data(as_text=True)
        self.assertIn("not available", _meta_description(audit_html))
        self.assertIn('href="/favicon.ico"', audit_html)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        score_path = os.path.join(tmp.name, "scorecards.json")
        audit_path = os.path.join(tmp.name, "audits.json")
        with patch.object(site, "SCORECARDS_PATH", score_path), patch.object(site, "AUDITS_PATH", audit_path):
            token = _sign_in(self.client)
            created = self.client.post("/api/scorecard", json={
                "client": "Ada Lovelace", "month": "November 2026", "note": "", "metrics": {}},
                headers={"X-CSRF-Token": token})
            self.assertEqual(created.status_code, 200)
            sid = created.get_json()["id"]
            card = self.client.get("/s/" + sid).get_data(as_text=True)
            self.assertIn("Ada Lovelace", _meta_description(card))
            self.assertEqual(_canonical(card), ORIGIN + "/s/" + sid)
            self.assertIn('href="/book"', card)

            new_audit = self.client.post(
                "/admin/audits/new", data={"client": "Ada Lovelace", "csrf": token})
            self.assertIn(new_audit.status_code, (301, 302))
            aid = new_audit.headers["Location"].rstrip("/").split("/")[-1]
            report = self.client.get("/audit/" + aid).get_data(as_text=True)
            self.assertIn("Ada Lovelace", _meta_description(report))
            self.assertEqual(_canonical(report), ORIGIN + "/audit/" + aid)

    def test_sitemap_is_valid_and_lists_public_pages_only(self):
        xml = self.client.get("/sitemap.xml")
        self.assertEqual(xml.status_code, 200)
        self.assertIn("xml", xml.content_type)
        root = ET.fromstring(xml.get_data())
        locs = [node.text for node in root.findall("sm:url/sm:loc", SITEMAP_NS)]
        self.assertEqual(locs, [
            ORIGIN + "/",
            ORIGIN + "/design",
            ORIGIN + "/hub",
            ORIGIN + "/starter-prompts",
            ORIGIN + "/book",
            ORIGIN + "/ai-employee/start",
            ORIGIN + "/privacy",
            ORIGIN + "/terms",
        ])
        blob = " ".join(locs)
        for blocked in ("/admin", "/book/cancel", "/audit/", "/s/", "/m/"):
            self.assertNotIn(blocked, blob)
        robots = self.client.get("/robots.txt").get_data(as_text=True)
        self.assertIn("Sitemap: %s/sitemap.xml" % ORIGIN, robots)
        self.assertIn("Disallow: /admin", robots)

    def test_llms_txt_describes_the_business(self):
        res = self.client.get("/llms.txt")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/plain", res.content_type)
        text = res.get_data(as_text=True)
        for phrase in (
            "Lucid Marketing, by MacRandle Acres",
            "Jeff Randle",
            "Marketing",
            "Web design",
            "App development",
            "AI Virtual Employee Setup",
            "Real estate",
            ORIGIN + "/book",
            "$149 one-time",
        ):
            self.assertIn(phrase, text)
        self.assertNotIn("\u2014", text)
        for opening in ("Most people", "Some people", "There are certain", "A lot of people"):
            self.assertFalse(any(line.startswith(opening) for line in text.splitlines()), opening)

    def test_home_faq_and_service_schema_match_visible_copy(self):
        home = self.client.get("/").get_data(as_text=True)
        blocks = [
            json.loads(raw)
            for raw in re.findall(
                r'<script type="application/ld\+json">(.*?)</script>', home, re.S)
        ]
        service = next(b for b in blocks if b.get("@type") == "ProfessionalService")
        faq = next(b for b in blocks if b.get("@type") == "FAQPage")
        self.assertEqual(service["url"], ORIGIN)
        self.assertIn("helps businesses remove friction", service["description"])
        self.assertNotIn("small business", service["description"].lower())
        self.assertIn("Real estate is one specialty", service["description"])
        visible = re.findall(r"<summary[^>]*>(.*?)</summary>", home, re.S)
        visible = [re.sub(r"<[^>]+>", "", q).strip() for q in visible]
        schema_questions = [q["name"] for q in faq["mainEntity"]]
        self.assertEqual(schema_questions, visible)
        self.assertEqual(len(schema_questions), 8)
        self.assertIn("Which plan should I start with?", schema_questions)
        self.assertIn("Do you only work with real estate agents?", schema_questions)
        self.assertIn("Can I switch plans later?", schema_questions)
        joined = " ".join(q["acceptedAnswer"]["text"] for q in faq["mainEntity"])
        self.assertIn("$149 one-time", joined)
        self.assertIn(ORIGIN + "/book", joined)
        self.assertNotIn("\u2014", joined)
        self.assertIn("What is the AI agent setup or optimization call?", schema_questions)
        self.assertIn(
            "On a setup call with Jeff, we either build a new AI agent",
            joined,
        )
        self.assertIn("set up or improved", joined)

    def test_no_first_agent_framing_and_live_check_marker(self):
        """The $149 offer is setup or optimization, with no first-agent wording."""
        marker = 'data-live-check="setup-or-optimize-149-2026-12-10"'
        banned = ("first ai agent", "first agent")
        pages = (
            "/", "/hub", "/starter-prompts", "/book", "/book?type=agent",
            "/book?type=audit", "/book?service=ai-employee", "/thank-you",
            "/privacy", "/terms", "/ai-employee/start", "/design", "/llms.txt",
        )
        for path in pages:
            text = self.client.get(path).get_data(as_text=True).lower()
            for phrase in banned:
                self.assertNotIn(phrase, text, "%s still says %s" % (path, phrase))
        home = self.client.get("/").get_data(as_text=True)
        hub = self.client.get("/hub").get_data(as_text=True)
        book = self.client.get("/book").get_data(as_text=True)
        llms = self.client.get("/llms.txt").get_data(as_text=True)
        self.assertEqual(home.count(marker), 1)
        self.assertIn(marker, home.split('data-edit="faq_a1_v7"', 1)[1].split("</p>", 1)[0])
        self.assertEqual(hub.count(marker), 1)
        card = hub.split(marker, 1)[1].split("saai_eyebrow_lm", 1)[0]
        self.assertIn("aiemp_h3_149_v2", card)
        self.assertIn("AI Agent Setup or Optimization", hub)
        self.assertIn(
            "On a live call with Jeff, we build a new AI agent around the work taking the most space on your plate, or tune up the agents you already have so they work better.",
            hub,
        )
        self.assertEqual(book.count(marker), 1)
        self.assertIn(marker, book.split('class="pay-offer"', 1)[1].split(">", 1)[0])
        self.assertIn("AI agent setup or optimization", llms)
        self.assertIn("$149 one-time", llms)
        self.assertIn("https://buy.stripe.com/cNicN6c9d7mWfuY8256g801", hub)
        self.assertIn('href="/book?type=agent"', home)

    def test_starter_prompts_page(self):
        html = self.client.get("/starter-prompts").get_data(as_text=True)
        self.assertEqual(self.client.get("/starter-prompts").status_code, 200)
        self.assertIn("<h1", html)
        self.assertIn("Free AI Starter Prompts", html)
        self.assertIn("From Lucid Marketing, by MacRandle Acres.", html)
        self.assertIn("Remove Friction. Accelerate Growth.", html)
        self.assertIn(
            "Twelve prompts I've used to grow a channel, "
            "write posts, follow up with clients, fix a website, and keep Grok Bot safe.",
            html,
        )
        self.assertIn("plus twelve free AI starter prompts", html)
        prompts = [
            "Act as a conversion strategist auditing my website as a first-time visitor who has never heard of me.",
            "Act as my ghostwriter for this week's posts.",
            "Help me show up in my niche by leaving comments that people actually remember.",
            "Help me reconnect with clients who have gone quiet, without sounding like a sales follow-up.",
            "Act as a YouTube strategist and find my next 10 video ideas based on real demand, not guesses.",
            "Act as my YouTube packaging strategist and get my next video ready to publish.",
            "Act as a channel analyst and find the old videos that deserve a second chance.",
            "Act as my Shorts editor and plan 3 Shorts from my best long video.",
            "Act as a competitive researcher and work out what's actually working in my niche.",
            "Act as my YouTube search specialist and refresh my old videos so new people can find them.",
            "Standing safety rule. Save this and follow it in every task, now and in the future, for you and for any other agent or assistant working for me.",
            "Act as an efficiency auditor for my AI agents and routines. Find where I'm spending runs without getting results.",
        ]
        for prompt in prompts:
            self.assertIn(prompt, html)
        for old in (
            "Look at my website the way a new visitor would.",
            "Write 5 posts for this week in my voice",
            "Find 5 recent posts or videos in my niche",
            "Look at who I work with and who has gone quiet.",
            "What are people searching for right now in my niche?",
            "Pick the best idea for my next video.",
            "Find my old videos that didn't get many views but people liked.",
            "Pick my best long video.",
            "Find 5 popular channels in my niche.",
            "Rewrite the titles, descriptions, and tags on my videos",
            "Look at all my routines and how often each one runs.",
            "Standing safety rule: Never open, click, or visit any link that someone else sends me or Grok Bot",
        ):
            self.assertNotIn(old, html, old)
        safety_prompt = html.split('data-edit="sp_11_text">', 1)[1].split("</pre>", 1)[0]
        self.assertIn("Confirm you've saved this rule and repeat it back in one line.", safety_prompt)
        self.assertIn("Never Open Links From Other People", html)
        self.assertIn("A standing rule so Grok Bot, and any other agent, never clicks a link someone else sends.", html)
        for banned in ("Most people", "Some people", "A lot of people", "\u2014"):
            self.assertNotIn(banned, safety_prompt)
        safety = html.split('id="safety"', 1)[1].split('id="cheaper"', 1)[0]
        self.assertIn("Never Open Links From Other People", safety)
        self.assertIn('data-copy-for="sp_11_text"', safety)
        self.assertNotIn('data-copy-for="sp_12_text"', safety)
        self.assertLess(html.index("Refresh My Titles and Thumbnails"), html.index('id="safety"'))
        self.assertLess(html.index('id="safety"'), html.index("Make Your Bots Cheaper to Run"))
        self.assertNotIn('id="sp-prompt-builder"', html)
        self.assertNotIn("Build your first Grok prompt", html)
        self.assertNotIn("Build my prompt", html)
        self.assertEqual(html.count("Grok"), html.count("Grok Bot"))
        self.assertEqual(len(re.findall(r'data-copy-for="sp_\d+_text"', html)), 12)
        self.assertIn('data-edit="sp_01_text"', html)
        self.assertIn('data-edit="sp_10_text"', html)
        self.assertIn('data-edit="sp_11_text"', html)
        self.assertIn('data-edit="sp_12_text"', html)
        self.assertIn("Find My Bot Waste", html)
        self.assertIn("Don't change, pause, or delete anything yet.", html)
        cheaper = html.split('id="cheaper"', 1)[1].split('id="sp-cta"', 1)[0]
        self.assertIn('data-copy-for="sp_12_text"', cheaper)
        self.assertEqual(cheaper.count('class="num tip-mark"'), 4)
        self.assertNotIn('<span class="num" aria-hidden="true">1</span>', cheaper)
        self.assertIn("Make Your Bots Cheaper to Run", cheaper)
        self.assertIn("trimming waste lets you do the same work for less.", cheaper)
        self.assertIn("Cut idle wake-ups", cheaper)
        self.assertIn("every 15 or 30 minutes just to see if there's work.", cheaper)
        self.assertIn("Stop repeating checks", cheaper)
        self.assertIn("Shrink big prompts and tool calls", cheaper)
        self.assertIn("No chatter", cheaper)
        self.assertIn("Only message when something needs you.", cheaper)
        self.assertIn("Estimate your savings", cheaper)
        self.assertIn("about 140 times a week", cheaper)
        self.assertIn("dropped that to 5 wake-ups a week", cheaper)
        self.assertLess(html.index('id="cheaper"'), html.index('id="sp-cta"'))
        self.assertLess(html.index("Refresh My Titles and Thumbnails"), html.index("Make Your Bots Cheaper to Run"))
        self.assertIn(">Copy</button>", html)
        cta = html.split('id="sp-cta"', 1)[1].split("</section>", 1)[0]
        self.assertIn("Want a setup or a tune-up?", cta)
        self.assertIn(
            "These are the agent recipes I actually use. Copy one in, and it runs in your own AI account. "
            "Want a new agent set up, or the ones you already have tuned up? That's the $149 call.",
            cta,
        )
        self.assertIn("Still want a setup or a tune-up?", cta)
        self.assertIn("Pay $149 and get started", cta)
        self.assertEqual(cta.count('href="https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"'), 1)
        self.assertIn("Book a Lucid Marketing call", cta)
        self.assertIn('href="/book?type=agent"', cta)
        self.assertIn('href="/book?type=audit"', cta)
        self.assertNotIn("Want help setting up your first AI agent?", html)
        self.assertNotIn("Grok", cta)
        self.assertNotIn("$497", cta)
        self.assertEqual(html.count('data-live-check="sp-prompt-packs-draft"'), 1)
        self.assertEqual(html.count('data-live-check="paid-offers-top-builder-removed-2026-11-29"'), 1)
        self.assertEqual(html.count('data-live-check="paid-offers-first-no-free-hero-2026-11-29"'), 1)
        body = html.split("<body", 1)[1]
        one = body.index("One agent, $29")
        self.assertLess(body.index("</nav>"), one)
        self.assertLess(body.index("<h1>Ready-to-Run AI Agents</h1>"), one)
        self.assertGreater(body.index('<h2 data-edit="sp_title">Free AI Starter Prompts</h2>'), one)
        self.assertGreater(body.index("Remove Friction. Accelerate Growth."), one)
        self.assertGreater(
            body.index(
                "Twelve prompts I've used to grow a channel, "
                "write posts, follow up with clients, fix a website, and keep Grok Bot safe."
            ),
            one,
        )
        self.assertNotIn("Owner title list", body)
        self.assertNotIn("/prompt-pack-drafts", body)
        self.assertGreater(body.index('id="business"'), one)
        self.assertLess(body.index("<h1>Ready-to-Run AI Agents</h1>"), body.index('id="sp-free-starter"'))
        self.assertLess(body.index('id="sp-free-starter"'), one)
        free_to_one = html.split('id="sp-free-starter"', 1)[1].split('id="sp-packs-one-title"', 1)[0]
        self.assertIn("</article>", free_to_one)
        after_free = free_to_one.split("</article>", 1)[1]
        self.assertEqual(after_free.count("<article"), 1)
        self.assertIn('<article class="offer"', after_free)
        self.assertNotIn("Any three", after_free)
        self.assertNotIn("All ten", after_free)
        self.assertLess(html.index('id="sp-prompt-packs"'), html.index("<h1"))
        self.assertLess(html.index('id="sp-prompt-packs"'), html.index('id="business"'))
        self.assertLess(html.index('id="business"'), html.index('id="channel"'))
        self.assertLess(html.index('id="channel"'), html.index('id="safety"'))
        self.assertLess(html.index('id="safety"'), html.index('id="cheaper"'))
        self.assertLess(html.index('id="sp-free-starter"'), html.index('id="cheaper"'))
        self.assertLess(html.index('id="sp-free-starter"'), html.index('id="sp-cta"'))
        self.assertLess(html.index('id="sp-free-starter"'), html.index('id="sp-packs-one-title"'))
        for paid in ("One agent, $29", "Any three, $49", "All ten, $99"):
            self.assertLess(html.index(paid), html.index('id="business"'), paid)
            self.assertLess(html.index(paid), html.index('id="channel"'), paid)
            self.assertLess(html.index(paid), html.index('id="safety"'), paid)
            self.assertLess(html.index(paid), html.index('id="cheaper"'), paid)
            self.assertLess(html.index('id="sp-free-starter"'), html.index(paid), paid)
        self.assertLess(html.index('id="agent-upgrade"'), html.index('id="business"'))
        self.assertNotIn('id="adminBar"', html)
        self.assertIn("window.__ADMIN__=false", html)
        packs = html.split('id="sp-prompt-packs"', 1)[1].split('id="sp-cta"', 1)[0]
        self.assertIn("Starter pack, free", packs)
        self.assertIn(
            "One agent to start with. A weekday Gmail summary that drafts replies and never sends them.",
            packs,
        )
        self.assertIn('href="/downloads/free-gmail-starter.md"', packs)
        self.assertIn(">Get the free starter pack</a>", packs)
        self.assertNotIn("No download file yet.", packs)
        self.assertEqual(html.count('data-live-check="free-gmail-starter-download-2026-11-29"'), 1)
        self.assertIn("One agent, $29", packs)
        self.assertIn(
            "Pick one of the ten agents in the $99 card. "
            "You run it in your own AI account.",
            packs,
        )
        self.assertIn("Any three, $49", packs)
        self.assertIn(
            "Pick any three of the ten agents in the $99 card. "
            "You run them in your own AI account.",
            packs,
        )
        forty_nine = packs.split('id="sp-packs-each-title"', 1)[1].split('id="sp-packs-bundle-title"', 1)[0]
        one_agent = packs.split('id="sp-packs-one-title"', 1)[1].split('id="sp-packs-each-title"', 1)[0]
        self.assertIn("Requires your own Grok Bots plan.", forty_nine)
        self.assertEqual(packs.count("Requires your own Grok Bots plan."), 1)
        self.assertNotIn("Grok", one_agent)
        self.assertIn('id="sp-packs-each-title">Any three, $49</h2>', packs)
        self.assertNotIn("Any two", packs)
        self.assertNotIn("Get any two", packs)
        self.assertLess(packs.index("Starter pack, free"), packs.index("One agent, $29"))
        self.assertLess(packs.index('id="sp-free-starter"'), packs.index("One agent, $29"))
        self.assertLess(packs.index("One agent, $29"), packs.index("Any three, $49"))
        self.assertLess(packs.index("Any three, $49"), packs.index("All ten, $99"))
        self.assertLess(packs.index('id="sp-free-starter"'), packs.index('id="agent-upgrade"'))
        self.assertEqual(html.count('data-live-check="paid-offers-above-free-starter-2026-11-29"'), 1)
        self.assertEqual(html.count('data-live-check="free-gmail-first-2026-11-30"'), 1)
        self.assertLess(
            html.index('data-live-check="free-gmail-first-2026-11-30"'),
            html.index('id="sp-free-starter"'),
        )
        self.assertIn(
            '<div class="sec-head" data-live-check="paid-offers-above-free-starter-2026-11-29"><h2 id="sp-packs-free-title">Starter pack, free</h2></div>',
            packs,
        )
        self.assertIn("All ten, $99", packs)
        before_bundle = packs.split('id="sp-packs-bundle-title"', 1)[0]
        after_bundle = packs.split('id="sp-packs-bundle-title"', 1)[1]
        before_99_button = after_bundle.split(
            'href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802"', 1
        )[0]
        self.assertNotIn('<ul class="pack-list">', before_bundle)
        self.assertIn('<ul class="pack-list">', before_99_button)
        self.assertIn("All ten. You run them in your own AI account.", packs)
        after_99 = packs.split("All ten, $99", 1)[1]
        self.assertNotIn(
            "This is not the $149 setup call.",
            after_99.split('id="agent-upgrade"', 1)[0],
        )
        self.assertIn("Skool Manager", packs)
        self.assertIn("YouTube Manager", packs)
        self.assertIn("Graphics Manager (GPT Manager)", packs)
        self.assertNotIn("Prompt Pack", packs)
        self.assertNotIn("Individual agents, $49 each", packs)
        self.assertNotIn("additional agent packs", packs)
        self.assertNotIn("Full bundle, $99", packs)
        self.assertIn('href="https://buy.stripe.com/cNi5kEb5936G0A41DH6g804" target="_blank" rel="noopener">Get one agent, $29</a>', packs)
        self.assertIn('href="https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803" target="_blank" rel="noopener">Get any three, $49</a>', packs)
        self.assertIn('href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802" target="_blank" rel="noopener">Get all ten, $99</a>', packs)
        self.assertEqual(html.count('data-live-check="agent-one-29-2026-11-29"'), 1)
        self.assertEqual(html.count("https://buy.stripe.com/cNi5kEb5936G0A41DH6g804"), 2)
        self.assertEqual(html.count("https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803"), 1)
        self.assertEqual(html.count("https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802"), 2)
        self.assertEqual(html.count('data-live-check="ready-to-run-ai-agents-names"'), 1)
        self.assertEqual(packs.count("Checkout is not linked yet."), 0)
        self.assertEqual(html.count('data-live-check="sp-pack-checkout-linked"'), 1)
        self.assertNotIn("disabled", packs.split("pack-actions", 1)[1].split("pack-quiet", 1)[0])
        self.assertNotIn("free download", packs.lower())
        self.assertEqual(packs.count('href="https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"'), 1)
        self.assertEqual(html.count('href="https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"'), 2)
        self.assertEqual(html.count('data-live-check="sp-prompt-packs-two-of-ten"'), 1)
        self.assertEqual(html.count('data-live-check="agents-page-stronger-prompts-2026-11-29"'), 1)
        self.assertEqual(html.count("This is not the $149 setup call."), 1)
        self.assertIn("About $16 an agent.", html)
        self.assertIn("All ten for less than the price of four singles.", html)
        css = html.split("<style>", 1)[1].split("</style>", 1)[0]
        self.assertIn(
            ".offer-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));column-gap:16px;row-gap:12px;align-items:start}",
            css,
        )
        self.assertIn(".offer{background:var(--card);border:1px solid var(--bd-soft);border-radius:18px;box-shadow:var(--shadow-sm);display:flex;flex-direction:column;", css)
        self.assertNotIn("subgrid", css)
        self.assertNotIn("grid-row:span 4", css)
        self.assertIn('href="#sp-prompt-packs">Agents</a>', html)
        self.assertIn('href="#sp-free-prompts">Free prompts</a>', html)
        self.assertIn('href="#sp-packs-bundle-title">Get all ten, $99</a>', html)
        self.assertIn('"@type":"Offer"', html)
        self.assertIn('"price":"29"', html)
        self.assertIn('"price":"49"', html)
        self.assertIn('"price":"99"', html)
        self.assertIn('"priceCurrency":"USD"', html)
        self.assertNotIn('"price":"149"', html)
        self.assertNotIn("FAQPage", html)
        self.assertIn("offer_click", html)
        self.assertIn("prompt_copy", html)
        self.assertIn("upgrade_submit", html)
        self.assertIn("free_starter_download", html)
        self.assertIn("pay_149_click", html)
        self.assertNotIn("Editing this page", html)
        self.assertNotIn('id="editBanner"', html)
        self.assertNotIn(">Save changes<", html)
        self.assertNotIn("Discard and exit", html)
        self.assertNotIn("\u2014", html)
        self.assertNotIn("\u2013", html)
        self.assertIn('window.__PAGE__="prompts"', html)

        home = self.client.get("/").get_data(as_text=True)
        home_nav = home.split("<nav", 1)[1].split("</nav>", 1)[0]
        home_footer = home.split("<footer>", 1)[1].split("</footer>", 1)[0]
        self.assertIn('href="/starter-prompts#sp-prompt-packs">AI Agents</a>', home_nav)
        self.assertNotIn("/prompt-pack-drafts", home_nav)
        self.assertEqual(home_nav.count("/starter-prompts"), 1)
        self.assertIn('href="/starter-prompts"', home_footer)
        self.assertIn("Free AI Starter Prompts", home_footer)

        hub = self.client.get("/hub").get_data(as_text=True)
        hub_nav = hub.split("<nav", 1)[1].split("</nav>", 1)[0]
        hub_footer = hub.split("<footer>", 1)[1].split("</footer>", 1)[0]
        self.assertNotIn("/starter-prompts", hub_nav)
        self.assertIn('href="/starter-prompts"', hub)
        self.assertIn("Free AI Starter Prompts", hub)
        self.assertIn('href="/starter-prompts"', hub_footer)

        design = self.client.get("/design").get_data(as_text=True)
        self.assertIn('href="/starter-prompts"', design)

    def test_paid_offers_lead_and_builder_is_absent(self):
        html = self.client.get("/starter-prompts").get_data(as_text=True)
        self.assertIn('<h2 data-edit="sp_title">Free AI Starter Prompts</h2>', html)
        self.assertIn("<h1>Ready-to-Run AI Agents</h1>", html)
        body = html.split("<body", 1)[1]
        one = body.index("One agent, $29")
        self.assertLess(body.index("</nav>"), one)
        self.assertLess(body.index("<h1>Ready-to-Run AI Agents</h1>"), one)
        self.assertGreater(body.index('<h2 data-edit="sp_title">Free AI Starter Prompts</h2>'), one)
        self.assertGreater(body.index("Remove Friction. Accelerate Growth."), one)
        self.assertGreater(
            body.index(
                "Twelve prompts I've used to grow a channel, write posts, "
                "follow up with clients, fix a website, and keep Grok Bot safe. "
                "Copy one, paste it in, and let it do the looking for you."
            ),
            one,
        )
        self.assertNotIn("Owner title list", body)
        self.assertNotIn("/prompt-pack-drafts", body)
        self.assertGreater(body.index('id="business"'), one)
        self.assertLess(body.index("<h1>Ready-to-Run AI Agents</h1>"), body.index('id="sp-free-starter"'))
        self.assertLess(body.index('id="sp-free-starter"'), one)
        self.assertNotIn('id="sp-prompt-builder"', html)
        self.assertNotIn("#sp-prompt-builder", html)
        self.assertNotIn('data-live-check="sp-one-box-grok-prompt"', html)
        self.assertNotIn('data-live-check="sp-build-your-first-grok-prompt"', html)
        for gone in (
            "Build your first Grok prompt",
            "Build my prompt",
            "sp-build-want",
            "sp-build-form",
            "sp-build-outputs",
            "sp-built-system",
            "sp-built-setup",
            "data-copy-raw",
            "data-ready",
            "You are my working assistant",
            "Describe what you want done first.",
            'class="builder"',
            "What does it do?",
            "Who is it for?",
            "What can it access?",
            "sp-build-does",
            "sp-build-who",
            "sp-build-access",
        ):
            self.assertNotIn(gone, html, gone)
        self.assertEqual(html.count('data-live-check="paid-offers-top-builder-removed-2026-11-29"'), 1)
        self.assertEqual(html.count('data-live-check="paid-offers-first-no-free-hero-2026-11-29"'), 1)
        self.assertLess(
            html.index('data-live-check="paid-offers-first-no-free-hero-2026-11-29"'),
            html.index("One agent, $29"),
        )
        self.assertLess(
            html.index('data-live-check="paid-offers-top-builder-removed-2026-11-29"'),
            html.index('id="business"'),
        )
        paid_ids = (
            'id="sp-prompt-packs"',
            "<h1>Ready-to-Run AI Agents</h1>",
            'data-live-check="free-gmail-first-2026-11-30"',
            'id="sp-packs-free-title"',
            'id="sp-free-starter"',
            'id="sp-packs-one-title"',
            'id="sp-packs-each-title"',
            'id="sp-packs-bundle-title"',
            'class="pack-quiet"',
            'id="agent-upgrade"',
        )
        free_ids = (
            '<h2 data-edit="sp_title"',
            'id="business"',
            'id="channel"',
            'id="safety"',
            'id="cheaper"',
        )
        previous = -1
        for marker in paid_ids + free_ids + ('id="sp-cta"',):
            current = html.index(marker)
            self.assertLess(previous, current, marker)
            previous = current
        for paid in ("One agent, $29", "Any three, $49", "All ten, $99"):
            for marker in free_ids:
                self.assertLess(html.index(paid), html.index(marker), paid + " before " + marker)
        self.assertLess(html.index('id="sp-free-starter"'), html.index('id="sp-packs-one-title"'))
        self.assertEqual(html.count('<ul class="pack-list">'), 1)
        before_bundle = html.split('id="sp-packs-bundle-title"', 1)[0]
        bundle = html.split('id="sp-packs-bundle-title"', 1)[1].split('id="agent-upgrade"', 1)[0]
        self.assertNotIn('<ul class="pack-list">', before_bundle)
        self.assertNotIn('<ul class="pack-list">', html.split('id="agent-upgrade"', 1)[1])
        self.assertIn('<ul class="pack-list">', bundle)
        self.assertLess(
            bundle.index('<ul class="pack-list">'),
            bundle.index('href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802"'),
        )
        self.assertIn('class="pack-quiet"', bundle)
        self.assertIn("Pay $149 and get started", bundle)
        self.assertIn('href="https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"', bundle)
        self.assertLess(
            bundle.index('href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802"'),
            bundle.index('class="pack-quiet"'),
        )
        self.assertNotIn("Starter pack, free", bundle)
        self.assertNotIn('id="business"', bundle)
        hrefs = re.findall(r'href="(https://buy\.stripe\.com/[^"]+)"', html)
        self.assertEqual(hrefs, [
            "https://buy.stripe.com/cNi5kEb5936G0A41DH6g804",
            "https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803",
            "https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802",
            "https://buy.stripe.com/cNicN6c9d7mWfuY8256g801",
            "https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802",
            "https://buy.stripe.com/cNi5kEb5936G0A41DH6g804",
            "https://buy.stripe.com/cNicN6c9d7mWfuY8256g801",
        ])
        self.assertIn(
            'href="/downloads/free-gmail-starter.md">Get the free starter pack</a>',
            html,
        )
        self.assertNotIn("Any two", html)
        self.assertNotIn("Get any two", html)
        self.assertNotIn('id="adminBar"', html)
        self.assertIn("window.__ADMIN__=false", html)
        self.assertNotIn("window.__ADMIN__=true", html)
        self.assertIn("function copyText", html)
        self.assertEqual(len(re.findall(r'data-copy-for="sp_\d+_text"', html)), 12)
        cta = html.split('id="sp-cta"', 1)[1].split("</section>", 1)[0]
        self.assertIn("Want a setup or a tune-up?", cta)
        self.assertIn("Pay $149 and get started", cta)
        self.assertIn('href="https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"', cta)
        self.assertIn(">Get all ten, $99</a>", cta)
        self.assertIn(">or start with one for $29</a>", cta)
        self.assertNotIn("btn btn-gold pay-149", cta)

    def test_homepage_and_scorecards_only_claim_meta_metrics(self):
        """Removed call, conversation, nurture, and appointment metrics stay out.
        Retired keys in a saved scorecard are ignored instead of crashing.
        """
        home = self.client.get("/").get_data(as_text=True)
        self.assertNotIn('id="scorecard"', home)
        self.assertNotIn('id="impact"', home)
        for gone in (
            "Calls from your ads",
            "Tracked call reporting",
            "Conversations &amp; appointments",
            "Logged in your CRM",
            "Warm leads nurtured, then booked",
            "Counted, never guessed",
            "Calls from ads",
            "Conversations started",
            "Warm leads nurtured",
            "Appointments booked",
            "Your real numbers, straight from Meta",
            "I'm not another vendor",
        ):
            self.assertNotIn(gone, home)
        self.assertNotIn("\u2014", home)
        self.assertIn('data-edit="hero_h1a">Remove Friction.', home)
        self.assertIn('data-edit="hero_h1b">Accelerate Growth.', home)
        self.assertIn("Talk to Alice, Jeff's AI assistant: (443) 323-1268", home)
        self.assertIn(".hero{position:relative;padding:40px 0 14px;text-align:center}", home)
        self.assertIn(".hero{padding:32px 0 10px}", home)
        self.assertIn("flex-wrap:wrap;margin-top:20px;", home)
        self.assertIn("border-bottom:1px solid var(--bd-soft);padding:12px 0}", home)
        self.assertIn("section{position:relative;padding:40px 0}", home)
        self.assertIn("section{padding:28px 0}", home)
        # Saved admin overrides live in content.json and replace matching data-edit
        # keys for every visitor. These keys are unset, so the new defaults show.
        content = site.load_content("main")
        for key in ("mz1_n", "mz1_s", "mz2_n", "mz2_s", "mz3_n", "mz3_s", "mz4_n", "mz4_s",
                    "rl1", "rl2", "rl_impr", "rl_eng", "rl7", "score_more"):
            self.assertNotIn(key, content)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        score_path = os.path.join(tmp.name, "scorecards.json")
        with patch.object(site, "SCORECARDS_PATH", score_path):
            with open(score_path, "w", encoding="utf-8") as f:
                json.dump({
                    "old1": {
                        "client": "Old Client",
                        "month": "October 2026",
                        "note": "Keep going",
                        "metrics": {
                            "reached": 100,
                            "clicks": "20",
                            "calls": 62,
                            "conversations": {"nested": True},
                            "seeds": None,
                            "appointments": "nope",
                            "followers": 11,
                            "engagement": "n/a",
                        },
                        "created": "2026-10-01T00:00:00",
                    },
                    "badshape": {
                        "client": "Bad Shape",
                        "month": "September 2026",
                        "note": "",
                        "metrics": ["calls", 5],
                        "created": "2026-09-01T00:00:00",
                    },
                }, f)
            card = self.client.get("/s/old1")
            self.assertEqual(card.status_code, 200)
            html = card.get_data(as_text=True)
            self.assertIn("Old Client", html)
            for label in (
                "People reached",
                "Impressions",
                "Link clicks",
                "Post engagement (comments and shares)",
                "New followers gained",
            ):
                self.assertIn(label, html)
            for gone in ("Calls from ads", "Conversations started", "Seeds planted", "Appointments booked"):
                self.assertNotIn(gone, html)
            self.assertIn('data-to="100"', html)
            self.assertIn('data-to="20"', html)
            self.assertIn('data-to="11"', html)
            self.assertNotIn('data-to="62"', html)
            self.assertEqual(html.count('data-to="0"'), 2)
            shaped = self.client.get("/s/badshape")
            self.assertEqual(shaped.status_code, 200)
            self.assertEqual(shaped.get_data(as_text=True).count('data-to="0"'), 5)

            token = _sign_in(self.client)
            created = self.client.post("/api/scorecard", json={
                "client": "Ada Lovelace",
                "month": "November 2026",
                "note": "",
                "metrics": {
                    "reached": 10,
                    "impressions": 30,
                    "clicks": 4,
                    "engagement": 7,
                    "followers": 2,
                    "calls": 99,
                    "appointments": 88,
                },
            }, headers={"X-CSRF-Token": token})
            self.assertEqual(created.status_code, 200)
            sid = created.get_json()["id"]
            with open(score_path, encoding="utf-8") as f:
                saved = json.load(f)
            self.assertEqual(saved["old1"]["metrics"]["calls"], 62)
            self.assertEqual(saved[sid]["metrics"], {
                "reached": 10,
                "impressions": 30,
                "clicks": 4,
                "engagement": 7,
                "followers": 2,
            })
            page = self.client.get("/s/" + sid).get_data(as_text=True)
            self.assertIn('data-to="30"', page)
            self.assertNotIn("Calls from ads", page)
            admin = self.client.get("/admin/scorecards").get_data(as_text=True)
            for label in (
                "People reached",
                "Impressions",
                "Link clicks",
                "Post engagement (comments and shares)",
                "New followers gained",
            ):
                self.assertIn(label, admin)
            for gone in ("Calls from ads", "Conversations started", "Seeds planted", "Appointments booked", "Your CRM"):
                self.assertNotIn(gone, admin)
            self.assertIn("More metrics, like booked appointments, get added as tracking grows.", admin)
            self.assertNotIn("\u2014", admin.split('class="panel guide"', 1)[1].split("</div>", 1)[0])

    def test_old_monthly_plan_cards_are_absent(self):
        """Momentum, Momentum Plus, and Rainmaker Elite are not sold on the homepage."""
        home = self.client.get("/").get_data(as_text=True)
        pricing = home.split('id="pricing"', 1)[1].split('id="offer-faq"', 1)[0]
        en = "\u2013"
        for gone in (
            "Momentum Plus",
            ">Momentum<",
            "Rainmaker Elite",
            "Rainmaker",
            "$698",
            "$875",
            "$1,398",
            "$1,750",
            "$2,450",
            "$3,500",
            "$997" + en + "1,250",
            "$698" + en + "875",
            "$1,997" + en + "2,500",
            "$1,398" + en + "1,750",
            "$3,500" + en + "5,000",
            "$2,450" + en + "3,500",
            "Most popular",
            "This week only, ends Sunday, November 22",
            "Black Friday",
            "through Dec 1",
        ):
            self.assertNotIn(gone, home, gone)
        for key in (
            "t1_name", "t1_desc", "t1_price", "t1_li1", "t1_li3", "t1_li4",
            "t2_tag", "t2_name", "t2_desc_v5", "t2_price",
            "t2_li1", "t2_li2", "t2_li3", "t2_li4",
            "t3_name", "t3_desc", "t3_price",
            "t3_li1", "t3_li2", "t3_li3", "t3_li4", "t3_li5",
        ):
            self.assertNotIn('data-edit="%s"' % key, home, key)
        self.assertNotIn('data-edit="pricing_eyebrow">', home)
        self.assertNotIn('data-edit="pricing_h2hi">', home)
        self.assertNotIn('data-edit="pricing_p_v5"', home)
        self.assertIn('data-edit="pricing_eyebrow_v2">Pricing</span>', home)
        self.assertIn('data-edit="pricing_h2hi_v2">Ready-to-Run agents</span>', home)
        self.assertIn('data-edit="t1_btn_v2">Start with a free Growth Audit', home)
        broad_subhead = (
            "I help small businesses and entrepreneurs get seen, get conversations going, "
            "and turn them into clients on Facebook, Instagram and beyond."
        )
        self.assertNotIn("small business", home.replace(broad_subhead, "", 1).lower())
        self.assertIn('data-live-check="old-plans-removed-2026-12-03"', pricing)
        self.assertEqual(pricing.count('class="price-grid"'), 1)
        row = pricing.split('data-live-check="service-offers-2026-12-02"', 1)[1]
        row = row.split("Start with a free Growth Audit", 1)[0]
        for name in ("Momentum", "Momentum Plus", "Rainmaker Elite"):
            self.assertNotIn(name, row, name)
        self.assertIn('data-live-check="compact-49-box-2026-12-02"', pricing)
        self.assertIn('data-live-check="single-49-cta-2026-12-02"', pricing)
        self.assertIn('data-edit="entry_49_btn">Get any three, $49</span>', pricing)
        for href in (
            "https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803",
            "https://buy.stripe.com/9B628sa15gXwdmQ0zD6g808",
            "https://buy.stripe.com/5kQfZi4GLfTs2Ic3LP6g805",
            "https://buy.stripe.com/5kQ3cw8X136G4Qkeqt6g806",
            "https://buy.stripe.com/dRm5kE4GL7mWciM3LP6g80a",
        ):
            self.assertEqual(home.count('href="%s"' % href), 1, href)
        self.assertNotIn("https://buy.stripe.com/6oU14o5KP6iS0A46Y16g809", home)
        self.assertNotIn("Start Meta Ads, $599/mo", home)
        self.assertNotIn("https://buy.stripe.com/00w5kE0qvgXw2Ic4PT6g807", home)
        self.assertNotIn("Never Miss a Lead", home)

    def test_plain_http_hosts_redirect_to_https_www(self):
        for base in (
            "http://macrandleacres.com",
            "http://www.macrandleacres.com",
            "https://macrandleacres.com",
        ):
            res = self.client.get("/book?type=audit", base_url=base)
            self.assertEqual(res.status_code, 301, base)
            self.assertEqual(res.headers["Location"], ORIGIN + "/book?type=audit", base)
        ok = self.client.get("/", base_url="https://www.macrandleacres.com")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.client.get("/healthz", base_url="http://macrandleacres.com").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_copy_refresh_key_strings(self):
        home = self.client.get("/").get_data(as_text=True)
        hub = self.client.get("/hub").get_data(as_text=True)
        design = self.client.get("/design").get_data(as_text=True)
        terms = self.client.get("/terms").get_data(as_text=True)
        llms = self.client.get("/llms.txt").get_data(as_text=True)
        for phrase in (
            "I help you get seen, get conversations going, and turn them into customers on Facebook, Instagram and beyond.",
            "You tell me what's on your plate and I take it off.",
            "Any three Ready-to-Run AI agents are $49. Four done-for-you services are listed below.",
            "I help small businesses and entrepreneurs get seen, get conversations going, and turn them into clients on Facebook, Instagram and beyond.",
            "look great, load fast, and come with booking and contact forms built in",
            "On a free call, I'll look at your profiles, page and posts and tell you the first three things I'd fix.",
            "a growth partner based in Salisbury, MD",
            "Jeff Randle, Growth Partner.",
            '"telephone":"+1-443-323-1268"',
            '"jobTitle":"Growth Partner"',
        ):
            self.assertIn(phrase, home, phrase)
        self.assertNotIn(
            "I help real estate agents get seen, get conversations going, and turn them into clients on Facebook, Instagram and beyond.",
            home,
        )
        self.assertNotIn("Black Friday", home)
        self.assertNotIn("through Dec 1", home)
        self.assertNotIn('id="voice"', home)
        self.assertNotIn('id="lucid"', home)
        self.assertNotIn('id="outcomes"', home)
        self.assertNotIn('href="#outcomes"', home)
        self.assertNotIn(">What you get<", home)
        self.assertNotIn("See how it works", home)
        self.assertNotIn('class="values"', home)
        self.assertNotIn("The plan follows your business, not a single industry.", home)
        self.assertIn('data-edit="foot_vals">Growth · Foundation · Freedom · Trust', home)
        self.assertNotIn("Profiles that pop", home)
        self.assertNotIn("You want reliability without the overhead.", home)
        self.assertNotIn("Clear marketing. You always know what I did and why.", home)
        for quote in (
            "You want people to find you, trust you and call.",
            "I don't want opportunities slipping.",
            "I don't want to babysit technology.",
            "I want to beat the competitor down the street.",
            "I want someone who notices problems before I do.",
            "I don't want another employee.",
        ):
            self.assertNotIn(quote, home, quote)
        self.assertNotIn('class="chip', home)
        self.assertNotIn('data-edit="t2_name"', home)
        self.assertNotIn("Momentum Plus", home)
        self.assertNotIn("Rainmaker Elite", home)
        for gone in (
            "Fractional Growth Advisor",
            "fractional growth advisor",
            "Straight from Meta Ads Manager",
            "Weekly nurturing sequences",
            "Monthly CRM optimization",
            "Facebook ad audit",
            "Lead follow-up management",
            'data-edit="card4_',
            "Lightning fast",
            "CRM optimization",
            "+1-862-254-7839",
            "\u2014",
        ):
            self.assertNotIn(gone, home, gone)
        self.assertEqual(home.count(">Fast<"), 0)
        self.assertIn("Growth Partner · Lucid Marketing, by MacRandle Acres", hub)
        self.assertIn(
            "Your Growth Partner. I help you get seen, get conversations going, and turn them into customers on Facebook, Instagram and beyond.",
            hub,
        )
        self.assertIn('"jobTitle":"Growth Partner"', hub)
        self.assertNotIn("Fractional Growth Advisor", hub)
        self.assertGreaterEqual(design.count("Sample content"), 4)
        self.assertIn("Sample testimonial", design)
        self.assertNotIn("THE CARTERS", design)
        self.assertNotIn("Lightning fast", design)
        self.assertIn(">Fast<", design)
        self.assertIn('href="tel:+14433231268">(443) 323-1268</a>', terms)
        self.assertNotIn("443-389-0330", terms)
        self.assertIn("growth partner in Salisbury, MD", llms)
        self.assertNotIn("Maryland", llms)
        self.assertIn("Free Growth Audit: https://www.macrandleacres.com/book?type=audit\n", llms)
        self.assertNotIn("Black Friday", llms)
        self.assertNotIn("through Dec 1", llms)
        self.assertIn(
            "Done-for-you services: Profile and Page Optimization is $499 one time, "
            "Monthly Content Engine is $499 per month, "
            "Local Reach Accelerator is $799 per month, "
            "and Done-for-You Management is $1,997 per month. "
            "Each done-for-you service includes Meta Ads setup and management free, "
            "up to 8 ads a month (about 2 a week). "
            "Your ad budget is paid directly to Meta.",
            llms,
        )
        self.assertNotIn("Meta Ads is $599", llms)
        self.assertNotIn("$599", llms)
        self.assertNotIn("6oU14o5KP6iS0A46Y16g809", llms)
        self.assertNotIn("Never Miss a Lead", llms)
        for gone in (
            "Momentum",
            "Rainmaker",
            "Monthly plans find the highest-impact",
            "$698",
            "$875",
            "$1,398",
            "$1,750",
            "$2,450",
            "$3,500",
            "$997",
            "$5,000",
        ):
            self.assertNotIn(gone, llms, gone)
        self.assertIn(
            "He helps businesses get seen, get conversations going, and turn them into customers on Facebook, Instagram and beyond.",
            llms,
        )
        self.assertNotIn("Growth Partner is $1,997", llms)
        self.assertIn("Phone: +1-443-323-1268", llms)
        self.assertIn("Free AI starter prompts", llms)
        self.assertNotIn("Grok", llms)
        self.assertNotIn("+1-862-254-7839", llms)

    def test_sample_homepage_sections(self):
        home = self.client.get("/").get_data(as_text=True)
        self.assertLess(home.index('id="help"'), home.index('id="how-i-work"'))
        self.assertLess(home.index('id="how-i-work"'), home.index('id="pricing"'))
        self.assertLess(home.index('id="jeff"'), home.index('id="websites"'))
        self.assertNotIn('id="outcomes"', home)
        for gone in ('id="voice"', 'id="lucid"', 'id="facebook"', 'id="ai-employee"', 'id="promise"', 'id="real-estate"'):
            self.assertNotIn(gone, home, gone)

        help_html = home.split('id="help"', 1)[1].split('id="how-i-work"', 1)[0]
        how_html = home.split('id="how-i-work"', 1)[1].split('id="pricing"', 1)[0]

        help_titles = re.findall(r"<h3[^>]*>(.*?)</h3>", help_html)
        self.assertEqual(help_titles, [
            "Meta profiles and business pages",
            "Posts and graphics",
            "Local Facebook groups",
            "Ads",
            "YouTube and video",
            "Go High Level and AI",
            "Whatever else is on your plate",
        ])
        self.assertEqual(help_titles[-1], "Whatever else is on your plate")
        self.assertIn("I've spent almost a decade on social media.", help_html)
        self.assertIn("I've run 200+ real estate ads.", help_html)
        self.assertIn("I've used Go High Level for years.", help_html)
        self.assertIn("AI agents and automation", help_html)
        self.assertIn("pinned post", help_html)
        self.assertIn("simple weekly set of stories", help_html)
        self.assertIn("without a pitch or spam", help_html)
        self.assertIn("badges and challenges Meta gives you", help_html)
        self.assertIn(
            "I help small businesses and entrepreneurs get seen, get conversations going, and turn them into clients on Facebook, Instagram and beyond.",
            help_html,
        )
        self.assertNotIn(
            "I help real estate agents get seen, get conversations going, and turn them into clients on Facebook, Instagram and beyond.",
            home,
        )
        self.assertIn('data-live-check="broad-subhead-2026-12-03"', help_html)
        self.assertEqual(home.count('data-live-check="broad-subhead-2026-12-03"'), 1)
        self.assertIn('data-live-check="home-tighten-2026-11-29"', help_html)
        self.assertIn('class="reveal"', help_html)
        for key in ("help_eye", "help_h2hi", "help_lead", "help1_h", "help7_p", "re_p_sb_v2"):
            self.assertIn('data-edit="%s"' % key, help_html)
        self.assertNotRegex(help_html, r'data-edit="re_p_sb"[^_]')
        for old_heading in (
            "Pinned post",
            "Featured comments and links",
            "Weekly Meta achievements and challenges",
            "Business page optimization",
        ):
            self.assertNotIn(">%s<" % old_heading, help_html)

        how_titles = re.findall(r"<h3[^>]*>(.*?)</h3>", how_html)
        self.assertEqual(how_titles, [
            "Look",
            "Plan",
            "Do it your way",
            "Check in",
        ])
        self.assertIn('data-edit="step3_p">I do it for you. We do it together.</p>', how_html)
        self.assertIn("We look at what got done and pick what's next.", how_html)
        self.assertNotIn("Monthly recap", how_html)
        self.assertNotIn("or I teach you how. You choose", how_html)
        self.assertNotIn("Done for you", how_html)
        self.assertIn('data-edit="step1_h"', how_html)
        self.assertIn('class="work-steps"', how_html)
        pricing = home.split('id="pricing"', 1)[1].split('id="offer-faq"', 1)[0]
        self.assertIn("Any three Ready-to-Run AI agents are $49. Four done-for-you services are listed below.", pricing)
        self.assertNotIn("Done for you, done with you, or I teach you how.", pricing)
        self.assertNotIn("No two clients are the same.", pricing)
        self.assertNotIn("Monthly plans. Pick how much you want me to take on.", pricing)
        self.assertEqual(pricing.count('href="/book?type=audit"'), 1)

        blob = help_html + how_html
        for banned in (
            "\u2014",
            "\u2013",
            "[Jeff to confirm]",
            "Most people",
            "Some people",
            "There are certain",
            "A lot of people",
            "Grok",
            "ChatGPT",
            "Claude",
            "testimonial",
            "<blockquote",
            "qcard",
            "&ldquo;",
            "&rdquo;",
        ):
            self.assertNotIn(banned, blob, banned)


class HomeLayoutTests(unittest.TestCase):
    """Final CTA clearance and the homepage websites section."""

    def setUp(self):
        self.client = site.app.test_client()

    def _home(self):
        return self.client.get("/").get_data(as_text=True)

    def _css(self, home):
        return home.split("<style>", 1)[1].split("</style>", 1)[0]

    def test_final_cta_clears_the_footer_wave(self):
        """The wave is pulled up over the footer. Card margin plus section padding must leave a gap."""
        home = self._home()
        css = self._css(home)
        self.assertIn("Where are you", home)
        self.assertIn('data-edit="final_h2hi">leaking growth?', home)
        final = home.split('<section class="final">', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("buy.stripe.com", final)
        self.assertNotIn("$149", final)
        self.assertNotIn("Grok Bot subscription", final)
        self.assertIn('class="btn btn-gold final-audit" href="/book?type=audit"><span data-edit="final_audit_v10">Book a free Growth Audit', final)
        self.assertIn('data-edit="final_reply_note">Email Jeff and hear back within one business day.', home)
        wave = re.search(r"\.foot-wave\{[^}]*top:\s*-(\d+)px", css)
        margin = re.search(r"\.final-box\{[^}]*margin-bottom:\s*(\d+)px", css)
        desktop_pad = re.search(r"section\{position:relative;padding:(\d+)px 0\}", css)
        mobile_at = css.find("@media(max-width:620px)")
        mobile_rule = css.find("section{padding:", mobile_at)
        mobile_pad = re.match(r"section\{padding:(\d+)px 0\}", css[mobile_rule:])
        self.assertGreater(mobile_at, -1)
        self.assertGreater(mobile_rule, mobile_at)
        self.assertIsNotNone(wave)
        self.assertIsNotNone(margin)
        self.assertIsNotNone(desktop_pad)
        self.assertIsNotNone(mobile_pad)
        pull = int(wave.group(1))
        gap_desktop = int(desktop_pad.group(1)) + int(margin.group(1)) - pull
        gap_mobile = int(mobile_pad.group(1)) + int(margin.group(1)) - pull
        self.assertGreaterEqual(gap_desktop, 32)
        self.assertLessEqual(gap_desktop, 48)
        self.assertGreaterEqual(gap_mobile, 24)
        self.assertLessEqual(gap_mobile, 32)
        # The section rhythm itself stays put. Only the card gains space under it.
        self.assertNotRegex(css, r"\.final\{[^}]*padding")

    def test_hero_keeps_the_growth_audit_and_highlights_any_three(self):
        """The hero still books the free Growth Audit. The $49 offer has one homepage button."""
        home = self._home()
        hero = home.split('<header class="hero"', 1)[1].split("</header>", 1)[0]
        cta = hero.split("hero-cta", 1)[1].split("</div>", 1)[0]
        offer = "https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803"
        self.assertNotIn(offer, hero)
        self.assertNotIn('data-live-check="home-hero-any-three-49"', home)
        self.assertNotIn('data-edit="hero_any_three_49"', home)
        self.assertNotIn("Get any three AI agents, $49", home)
        self.assertNotIn("Grok", cta)
        self.assertIn('class="btn btn-primary" href="/book?type=audit&utm_source=site&utm_medium=cta"', cta)
        self.assertIn('data-edit="hero_audit_v9">Book your free Growth Audit', cta)
        self.assertNotIn("hero_pay_note", hero)
        self.assertNotIn("#ai-employee", cta)
        self.assertNotIn("$149", cta)
        self.assertIn('href="#help"', cta)
        self.assertIn("What I help with", cta)
        self.assertNotIn("ticket queue", home)
        self.assertIn('data-live-check="home-hero-see-ai-agents"', cta)
        self.assertEqual(home.count('class="btn btn-primary" href="/starter-prompts"'), 1)
        self.assertNotIn('id="ai-employee"', home)
        self.assertNotIn('data-edit="pay_sub_v8"', home)
        long_note = (
            "Your agent runs on your own Grok Bot subscription (usually about $30 a month), "
            "separate from this one-time setup fee. Already have one? Great. Not sure what you need? "
            "We'll sort it out on the call."
        )
        short = "Plus your own Grok Bot subscription, usually about $30 a month."
        self.assertEqual(home.count(long_note), 0)
        self.assertEqual(home.count(short), 0)
        for key in ("re_pay_note_v9", "jeff_pay_note_v9", "final_pay_note_v9"):
            self.assertNotIn('data-edit="%s"' % key, home)
        # One $49 checkout link, on the pricing entry card. No $149 checkout.
        self.assertEqual(home.count('href="%s"' % offer), 1)
        self.assertEqual(home.count('data-live-check="single-49-cta-2026-12-02"'), 1)
        self.assertNotIn('href="https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"', home)
        self.assertNotIn("Pay $149", home)
        jeff = home.split('id="jeff"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("buy.stripe.com", jeff)
        self.assertNotIn("/book?type=audit", jeff)
        self.assertNotIn('id="real-estate"', home)
        pricing = home.split('id="pricing"', 1)[1].split('id="offer-faq"', 1)[0]
        self.assertIn('data-live-check="compact-49-box-2026-12-02"', pricing)
        self.assertIn('data-live-check="home-entry-any-three-49"', pricing)
        self.assertIn("Any three Ready-to-Run AI agents", pricing)
        self.assertIn("Requires your own Grok Bots plan.", pricing)
        self.assertLess(pricing.index("Requires your own Grok Bots plan."), pricing.index('class="price-grid"'))
        self.assertNotIn("Grok", pricing.split('class="price-grid"', 1)[1])
        self.assertEqual(home.count("Requires your own Grok Bots plan."), 1)
        nav = home.split("<nav", 1)[1].split("</nav>", 1)[0]
        self.assertNotIn("Grok", nav)
        self.assertNotIn(offer, nav)
        self.assertNotIn('data-live-check="home-nav-any-three-49"', nav)
        self.assertNotIn("Any three agents, $49", nav)
        self.assertIn("so you get time back.", pricing)
        self.assertNotIn("$698", pricing)
        self.assertNotIn("$1,398", pricing)
        self.assertNotIn("$2,450", pricing)
        self.assertNotIn("Most popular", pricing)
        self.assertNotIn("Momentum", pricing)
        self.assertNotIn("Rainmaker", pricing)
        self.assertLess(pricing.index("compact-49-box-2026-12-02"), pricing.index('class="price-grid"'))
        self.assertLess(pricing.index("home-entry-any-three-49"), pricing.index('class="price-grid"'))
        self.assertNotIn("prompt pack", pricing.lower())
        self.assertNotIn("\u2014", pricing)

    def test_any_three_entry_card_matches_plan_cards(self):
        """The $49 box stays first, at the same size and weight as one plan card."""
        home = self._home()
        css = self._css(home)
        self.assertEqual(home.count('data-live-check="compact-49-box-2026-12-02"'), 1)
        pricing = home.split('id="pricing"', 1)[1].split('id="offer-faq"', 1)[0]
        entry = pricing.split('class="price-grid"', 1)[0]
        self.assertIn(
            'class="entry-offer reveal" data-live-check="compact-49-box-2026-12-02"',
            entry,
        )
        self.assertIn("Any three Ready-to-Run AI agents", entry)
        self.assertIn('data-edit="entry_49_price">$49</p>', entry)
        self.assertIn("Pick any three on checkout. They run in your own AI account and take repeat work off your plate, so you get time back.", entry)
        self.assertIn("Requires your own Grok Bots plan.", entry)
        self.assertIn(">Start here</span>", entry)
        self.assertIn(
            'href="https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803" target="_blank" rel="noopener"><span data-edit="entry_49_btn">Get any three, $49</span>',
            entry,
        )
        self.assertIn('data-live-check="single-49-cta-2026-12-02"', entry)
        self.assertEqual(entry.count("fZu28s1uz0Yy3Mgaad6g803"), 1)
        self.assertNotIn(">Momentum</div>", pricing)
        self.assertNotIn(">Momentum Plus</div>", pricing)
        self.assertNotIn(">Rainmaker Elite</div>", pricing)
        self.assertNotIn("\u2014", entry)
        self.assertNotIn("max-width:820px", css)
        self.assertNotIn("font-size:42px", css)
        self.assertNotIn("clamp(26px,3vw,36px)", css)
        for match in re.finditer(r"\.entry-offer", css):
            prefix = css[max(0, match.start() - 9):match.start()]
            self.assertEqual(prefix, "#pricing ")
        self.assertIn(
            "#pricing .entry-offer{position:relative;width:calc((100% - 44px) / 3);margin:0 auto 22px;text-align:left;",
            css,
        )
        self.assertIn(
            "background:var(--card);border:1px solid var(--bd-soft);border-radius:20px;padding:32px 28px;color:var(--ink);",
            css,
        )
        self.assertIn("box-shadow:var(--shadow-sm);display:flex;flex-direction:column;", css)
        self.assertIn("#pricing .entry-offer h3{color:var(--green);font-family:'Inter',system-ui,sans-serif;font-size:22px;font-weight:700;", css)
        self.assertIn("#pricing .entry-offer p{color:var(--ink3);font-size:13.5px;", css)
        self.assertIn("#pricing .entry-offer .entry-price{font-family:'Inter',system-ui,sans-serif;font-weight:700;font-size:32px;color:var(--green);", css)
        self.assertIn("#pricing .entry-offer:hover{transform:translateY(-6px);box-shadow:var(--shadow)}", css)
        self.assertIn("@media(max-width:900px){\n #pricing .entry-offer{width:100%;max-width:440px}\n}", css)
        self.assertIn("@media(max-width:620px){\n #pricing .entry-offer .entry-price{font-size:28px}\n}", css)
        nav = home.split("<nav", 1)[1].split("</nav>", 1)[0]
        self.assertNotIn('data-live-check="home-nav-any-three-49"', nav)
        self.assertNotIn('data-edit="nav_any_three_49"', nav)
        self.assertNotIn("fZu28s1uz0Yy3Mgaad6g803", nav)
        for path in ("/hub", "/starter-prompts", "/design"):
            other = self.client.get(path).get_data(as_text=True)
            self.assertNotIn("compact-49-box-2026-12-02", other)
            self.assertNotIn("#pricing .entry-offer", other)

    def test_done_for_you_service_offers(self):
        """Four service cards sit under the $49 card, each with one checkout link and the free Meta Ads bonus."""
        home = self._home()
        css = self._css(home)
        pricing = home.split('id="pricing"', 1)[1].split('id="offer-faq"', 1)[0]
        bonus = (
            "Bonus: Meta Ads setup and management included free, "
            "up to 8 ads a month (about 2 a week). "
            "Your ad budget is paid directly to Meta."
        )
        removed_meta = "https://buy.stripe.com/6oU14o5KP6iS0A46Y16g809"
        self.assertEqual(home.count('data-live-check="service-offers-2026-12-02"'), 1)
        self.assertEqual(home.count('data-live-check="five-services-2026-12-03"'), 0)
        self.assertEqual(home.count('data-live-check="four-services-meta-bonus-2026-12-03"'), 1)
        self.assertIn('class="price-grid" data-live-check="four-services-meta-bonus-2026-12-03"', pricing)
        self.assertLess(pricing.index("Done-for-you services"), pricing.index('class="price-grid"'))
        self.assertNotIn("Momentum", pricing)
        self.assertNotIn("Rainmaker Elite", pricing)
        self.assertNotIn("Five done-for-you", pricing)
        self.assertLess(
            pricing.index('data-live-check="service-offers-2026-12-02"'),
            pricing.index("Start with a free Growth Audit"),
        )
        self.assertLess(
            pricing.index('data-live-check="four-services-meta-bonus-2026-12-03"'),
            pricing.index("Start with a free Growth Audit"),
        )
        entry = pricing.split('data-live-check="four-services-meta-bonus-2026-12-03"', 1)[0]
        self.assertIn('data-live-check="compact-49-box-2026-12-02"', entry)
        self.assertNotIn("meta-bonus-2026-12-03", entry)
        self.assertNotIn(bonus, entry)
        self.assertNotIn("Bonus:", entry)
        row = pricing.split('data-live-check="four-services-meta-bonus-2026-12-03"', 1)[1]
        row = row.split("Start with a free Growth Audit", 1)[0]
        offers = (
            (
                "https://buy.stripe.com/9B628sa15gXwdmQ0zD6g808",
                "Get Profile and Page Optimization, $499",
                "Profile and Page Optimization",
                "$499",
                "one time",
                "I optimize your bio, cover photo, keywords, SEO and pinned post on Facebook and your other platforms.",
            ),
            (
                "https://buy.stripe.com/5kQfZi4GLfTs2Ic3LP6g805",
                "Start Monthly Content Engine, $499/mo",
                "Monthly Content Engine",
                "$499",
                "/mo",
                "A month of posts planned, designed and scheduled for posting every day on Facebook, Instagram, LinkedIn, TikTok and YouTube.",
            ),
            (
                "https://buy.stripe.com/5kQ3cw8X136G4Qkeqt6g806",
                "Start Local Reach Accelerator, $799/mo",
                "Local Reach Accelerator",
                "$799",
                "/mo",
                "Daily organic posts in local and niche Facebook groups, on top of your Monthly Content Engine posts, with a goal of reaching hundreds of thousands of local people.",
            ),
            (
                "https://buy.stripe.com/dRm5kE4GL7mWciM3LP6g80a",
                "Start Done-for-You Management, $1,997/mo",
                "Done-for-You Management",
                "$1,997",
                "/mo",
                "Everything above, run for you each month: profile optimization, content creation and organic group posting.",
            ),
        )
        names = re.findall(r'<div class="tname">(.*?)</div>', row)
        self.assertEqual(names, [item[2] for item in offers])
        self.assertEqual(row.count('class="tier'), 4)
        self.assertEqual(row.count(bonus), 4)
        self.assertEqual(home.count(bonus), 4)
        self.assertEqual(home.count('data-live-check="meta-bonus-2026-12-03"'), 4)
        self.assertEqual(row.count('class="meta-bonus"'), 4)
        href_at = []
        for href, label, name, amount, period, desc in offers:
            self.assertEqual(home.count(href), 1, href)
            self.assertEqual(home.count('href="%s"' % href), 1, href)
            button = 'class="btn btn-gold" href="%s" target="_blank" rel="noopener">%s</a>' % (href, label)
            self.assertIn(button, row)
            href_at.append(row.index(button))
            card = row.split(">%s</div>" % name, 1)[1].split('class="tier', 1)[0]
            self.assertIn('<span class="amt">%s</span>' % amount, card)
            self.assertIn('<span class="per">%s</span>' % period, card)
            self.assertIn(desc, card)
            self.assertEqual(card.count(bonus), 1)
            self.assertIn('class="meta-bonus" data-live-check="meta-bonus-2026-12-03"', card)
        self.assertEqual(href_at, sorted(href_at))
        self.assertIn('class="tier feature reveal', row)
        self.assertLess(row.index(">Local Reach Accelerator</div>"), row.index('class="tier feature'))
        self.assertNotIn(">Meta Ads</div>", home)
        self.assertNotIn("Start Meta Ads", home)
        self.assertNotIn("$599", home)
        self.assertNotIn(removed_meta, home)
        self.assertNotIn("and Meta ads.", row)
        self.assertNotIn("Ad spend is billed separately", row)
        self.assertIn(
            "#pricing .service-offers .price-grid{text-align:left;grid-template-columns:repeat(4,minmax(0,1fr))}",
            css,
        )
        self.assertIn(
            "@media(max-width:700px){\n #pricing .service-offers .price-grid{grid-template-columns:1fr;max-width:440px;margin:0 auto}",
            css,
        )
        self.assertNotIn("\u2014", row)
        self.assertNotIn("every other day", row)
        self.assertNotIn("a million local people", row)
        self.assertNotIn("in addition to Monthly Content Engine posts on your own page or profile.", row)
        self.assertNotIn("Never Miss a Lead", row)
        self.assertNotIn("https://buy.stripe.com/00w5kE0qvgXw2Ic4PT6g807", home)
        self.assertEqual(home.count('data-live-check="service-copy-2026-12-03"'), 1)
        self.assertIn('data-live-check="service-copy-2026-12-03"', row)
        copy = row.split('data-live-check="service-copy-2026-12-03">', 1)[1].split("</div>", 1)[0]
        self.assertEqual(
            copy,
            "A month of posts planned, designed and scheduled for posting every day on Facebook, Instagram, LinkedIn, TikTok and YouTube.",
        )
        pay49 = "https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803"
        self.assertNotIn(pay49, row)
        buttons = []
        for tag in re.findall(r"<a\b[^>]*>", home):
            classes = re.search(r'class="([^"]*)"', tag)
            if not classes or "btn" not in classes.group(1).split():
                continue
            if 'href="%s"' % pay49 in tag:
                buttons.append(tag)
        self.assertEqual(len(buttons), 1)
        self.assertIn('data-live-check="single-49-cta-2026-12-02"', buttons[0])
        self.assertEqual(home.count('href="%s"' % pay49), 1)
        self.assertIn('data-edit="entry_49_btn">Get any three, $49</span>', home)
        for gone in (
            "https://buy.stripe.com/cNi5kEb5936G0A41DH6g804",
            "https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802",
            "https://buy.stripe.com/cNicN6c9d7mWfuY8256g801",
        ):
            self.assertNotIn(gone, home)
        removed = "https://buy.stripe.com/00w5kE0qvgXw2Ic4PT6g807"
        for path in (
            "/", "/hub", "/starter-prompts", "/design", "/book", "/thank-you",
            "/llms.txt", "/privacy", "/terms", "/ai-employee/start",
        ):
            other = home if path == "/" else self.client.get(path).get_data(as_text=True)
            if path != "/":
                self.assertNotIn("service-offers-2026-12-02", other, path)
                self.assertNotIn("Never Miss a Lead", other, path)
                for href, _label, _name, _amount, _period, _desc in offers:
                    self.assertNotIn(href, other, path)
            self.assertNotIn(removed, other, path)
            self.assertNotIn(removed_meta, other, path)
            self.assertNotIn("Start Meta Ads, $599/mo", other, path)

    def test_design_page_has_free_quote_not_149(self):
        """The web design form offers a free quote; the $149 agent setup lives elsewhere."""
        design = self.client.get("/design").get_data(as_text=True)
        self.assertIn('<a href="#pbody">Get your free quote</a>', design)
        self.assertNotIn("Pay $149", design)
        self.assertNotIn('href="https://buy.stripe.com', design)
        self.assertNotIn("Prefer to talk first", design)

    def test_design_heading_is_a_full_sentence(self):
        design = self.client.get("/design").get_data(as_text=True)
        self.assertIn('<h1><span class="w" style="animation-delay:0.10s">Custom</span> <span class="w" style="animation-delay:0.18s">websites</span>', design)
        self.assertIn('>growing</span> <span class="w" style="animation-delay:0.58s">businesses.</span></em></h1>', design)
        self.assertNotIn("what&#39;s</span> <span", design.split("<h1>")[1].split("</h1>")[0])
        self.assertNotIn("stop the scroll", design.split("<h1>")[1].split("</h1>")[0])
        self.assertNotIn('>Websites</span> <span class="w" style="animation-delay:0.18s">&amp;</span>', design)
        # The gold ending must paint on the animated words themselves, or it renders invisible.
        self.assertIn('.head h1 em .w{background:linear-gradient', design)

    def test_dragonfly_on_home_and_design(self):
        design = self.client.get("/design").get_data(as_text=True)
        self.assertIn('src="/dragonfly.js', design)
        with open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8") as f:
            self.assertIn('src="/dragonfly.js', f.read())
        js = self.client.get("/dragonfly.js")
        self.assertEqual(js.status_code, 200)
        body = js.get_data(as_text=True)
        js.close()
        self.assertIn("'Networking'", body)
        self.assertNotIn("\u2014", body)

    def test_index_has_no_website_mockup(self):
        path = os.path.join(os.path.dirname(__file__), "..", "index.html")
        with open(path, encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("yourbusiness.com", html)
        self.assertNotIn("wb-", html)
        section = html.split('id="websites"', 1)[1].split("</section>", 1)[0]
        self.assertIn('data-edit="ws_eyebrow">Also built here', section)
        self.assertIn('data-edit="ws_h2a">Websites &amp; apps</span> <span class="accent-text" data-edit="ws_h2hi">people keep exploring</span>', section)
        self.assertNotIn("stop the scroll", html)
        self.assertIn("Your website is often the first handshake.", section)
        self.assertIn('data-edit="ws_li1">Custom design, never a template', section)
        self.assertIn('data-edit="ws_li2">Booking, forms &amp; lead capture built in', section)
        self.assertIn('data-edit="ws_li3">Mobile-first, fast, and SEO-ready', section)
        self.assertIn('data-edit="ws_cta1_v2">See concept builds', section)
        self.assertIn('data-edit="ws_cta2">Start a project', section)


if __name__ == "__main__":
    unittest.main()


class DesignWinsTests(unittest.TestCase):
    def setUp(self):
        import app
        self.client = site.app.test_client()

    def test_design_has_four_balanced_wins(self):
        design = self.client.get("/design").get_data(as_text=True)
        self.assertEqual(design.count('<div class="win">'), 4)
        self.assertIn('<div class="wt">Ongoing support</div>', design)
        self.assertIn('grid-template-columns:repeat(4,1fr)', design)



class RealResultsTests(unittest.TestCase):
    def test_real_results_section_uses_verified_numbers_only(self):
        html = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index.html"), encoding="utf-8").read()
        sec = html.split('id="real-results"')[1].split("</section>")[0]
        self.assertIn("Real results", sec)
        self.assertEqual(sec.count('class="impact-stat rr-stat"'), 3)
        nums = re.findall(r'<div class="num">([^<]*)</div>', sec)
        self.assertEqual(nums, ["Top 3", "39 of 39", "4"])
        self.assertIn("on two Skool community leaderboards in under a month", sec)
        self.assertIn('<div class="lbl">YouTube videos rebranded</div>', sec)
        self.assertIn("platforms, TikTok, Facebook, Instagram and YouTube, carrying one short video", sec)
        self.assertIn("These are samples from my own accounts.", sec)
        self.assertNotIn("dashboard", sec)
        self.assertIn("Real numbers from my own accounts, each one read straight from the platform where it happened.", sec)
        self.assertNotIn("client work", sec)
        self.assertEqual(html.count("39 of 39"), 1)
        self.assertEqual(html.count(">Top 3<"), 1)
        for gone in ("113", "real estate listing video", "loaded into a CRM", "4 of 4"):
            self.assertNotIn(gone, sec)
        for banned in ("97.27", "Cresskill", "New Jersey", "NJ", "\u2014"):
            self.assertNotIn(banned, sec)
        visible = re.sub(r"<!--.*?-->", "", html, flags=re.S)
        self.assertNotIn('id="real-results"', visible)
        self.assertNotIn("Verified, never estimated", visible)
        self.assertIn("Jeff can restore this Real results section later.", html)
        home = site.app.test_client().get("/").get_data(as_text=True)
        shown = re.sub(r"<!--.*?-->", "", home, flags=re.S)
        self.assertNotIn('id="real-results"', shown)
        self.assertNotIn(">Top 3<", shown)
        self.assertNotIn('id="ai-employee"', shown)
        hero = shown.split('id="top"', 1)[1].split("</header>", 1)[0]
        self.assertEqual(home.count('data-live-check="home-hero-see-ai-agents"'), 1)
        self.assertIn('data-live-check="home-hero-see-ai-agents"', hero)
        self.assertIn(
            'href="/starter-prompts" data-live-check="home-hero-see-ai-agents">See the AI agents</a>',
            hero,
        )
        self.assertEqual(home.count('data-live-check="home-tighten-2026-11-29"'), 1)
        self.assertNotIn('data-live-check="home-packs-link-no-results"', home)
        self.assertNotIn('data-live-check="home-grok-packs-order-sp-layout"', home)
        self.assertNotIn("Your first AI agent, set up with you on a call.", hero)
        self.assertNotIn("$149", hero)
        self.assertNotIn("https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803", hero)
        self.assertNotIn("cNicN6c9d7mWfuY8256g801", hero)
        self.assertNotIn("\u2014", hero)
        self.assertNotIn("\u2013", hero)

    def test_home_followups_removed_blocks(self):
        html = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index.html"), encoding="utf-8").read()
        for gone in (
            "The numbers shown here are an example.",
            "The promise",
            'class="promise2"',
            "Every month I take work off your plate",
            'data-edit="card6_h3"',
            "A short to-do list, ranked",
            "Each month I find and fix",
            "show the results in plain numbers every month",
            "advisor-near",
            'data-edit="advisor_eye_sb"',
            "not a ticket queue",
        ):
            self.assertNotIn(gone, html, gone)
        self.assertIn("fix it, and show the results in plain numbers.</p>", html)
        self.assertEqual(html.count(">Meet your advisor<"), 1)
        self.assertIn("Hi, I", html.split('id="jeff"', 1)[1].split("</section>", 1)[0])
        self.assertEqual(len(re.findall(r'<span class="n" aria-hidden="true">\d</span>', html)), 4)
        ids = set(re.findall(r'id="([^"]+)"', html))
        for anchor in set(re.findall(r'href="#([^"]+)"', html)):
            self.assertIn(anchor, ids, anchor)


class MobileNavPaddingTests(unittest.TestCase):
    def test_mobile_nav_has_side_padding(self):
        html = open(os.path.join(os.path.dirname(__file__), '..', 'index.html'), encoding='utf-8').read()
        self.assertNotIn('padding:10px 0;flex-wrap:wrap', html)
        self.assertGreaterEqual(html.count('padding:10px 16px;flex-wrap:wrap'), 2)


class HomeFourEditsTests(unittest.TestCase):
    def setUp(self):
        self.html = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()

    def test_plate_line_sits_under_the_hero_cta(self):
        hero = self.html.split('id="top"', 1)[1].split("</header>", 1)[0]
        promise = re.search(r'data-edit="hero_promise">([^<]*)</p>', hero).group(1)
        self.assertNotIn("plate", promise)
        self.assertEqual(self.html.count("You tell me what's on your plate and I take it off."), 1)
        cta = hero.index("What I help with")
        plate = hero.index('class="hero-plate')
        self.assertLess(cta, plate)
        self.assertNotIn("<a ", hero[cta:plate].split("</div>", 1)[1])

    def test_monthly_short_list_line_is_gone(self):
        self.assertNotIn("short list of what I changed", self.html)
        self.assertNotIn('data-edit="hero_guarantee"', self.html)
        self.assertNotIn('data-edit="guar_p"', self.html)

    def test_growth_scorecard_section_and_links_are_gone(self):
        self.assertNotIn('id="scorecard"', self.html)
        self.assertNotIn('href="#scorecard"', self.html)
        self.assertNotIn(">Growth Scorecard<", self.html)
        self.assertNotIn("Get your first Scorecard", self.html)
        self.assertNotIn('href="#how-i-work"', self.html)
        self.assertNotIn("See how it works", self.html)
        self.assertIn('id="how-i-work"', self.html)
        self.assertIn("Free Growth Audit", self.html)


class AuditFixesTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def test_admin_bar_only_rendered_for_admin(self):
        for path in ("/", "/hub", "/starter-prompts"):
            body = self.client.get(path).get_data(as_text=True)
            self.assertNotIn('id="adminBar"', body, path)
            self.assertNotIn("/admin/logout", body, path)
            self.assertNotIn(">Log out<", body, path)
            self.assertIn('class="foot-admin"', body, path)
            self.assertIn(">Admin sign-in</a>", body, path)
            self.assertIn("window.__ADMIN__=false", body, path)
            self.assertNotIn("window.__ADMIN__=true", body, path)
            css = body.split("#adminBar{", 1)[1].split("}", 1)[0]
            self.assertIn("flex-wrap:wrap", css, path)
            self.assertIn("max-width:calc(100% - 24px)", css, path)
        prompts = self.client.get("/starter-prompts").get_data(as_text=True)
        self.assertNotIn("Editing this page", prompts)
        self.assertNotIn('id="editBanner"', prompts)
        self.assertNotIn(">Save changes<", prompts)
        self.assertNotIn("Discard and exit", prompts)
        with self.client.session_transaction() as sess:
            sess["admin"] = True
        for path in ("/", "/hub", "/starter-prompts"):
            body = self.client.get(path).get_data(as_text=True)
            self.assertIn('id="adminBar"', body, path)
            self.assertIn(">Log out<", body, path)
            self.assertIn("/admin/logout", body, path)
            self.assertIn('class="eb-logout ab-logout"', body, path)
            self.assertNotIn('class="foot-admin"', body, path)
            self.assertNotIn(">Admin sign-in</a>", body, path)
        prompts = self.client.get("/starter-prompts").get_data(as_text=True)
        self.assertIn('id="editBanner"', prompts)
        self.assertIn("Editing this page", prompts)
        self.assertIn(">Save changes<", prompts)
        self.assertIn("Discard and exit", prompts)
        self.assertIn(">Export<", prompts)

    def test_admin_tool_pages_show_logout(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        audit_path = os.path.join(tmp.name, "audits.json")
        with self.client.session_transaction() as sess:
            sess["admin"] = True
        paths = (
            "/admin/scorecards",
            "/admin/analytics",
            "/admin/bookings",
            "/admin/audits",
            "/admin/projects",
            "/admin/ai-employees",
            "/admin/prompts",
            "/admin/client-call-prompts",
            "/admin/subscribers",
            "/admin/settings",
            "/admin/leads",
        )
        for path in paths:
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200, path)
            html = page.get_data(as_text=True)
            self.assertIn('class="admin-session"', html, path)
            self.assertIn('>Log out</a>', html, path)
            self.assertIn('href="/admin/logout?next=/"', html, path)
            self.assertNotIn(">Admin sign-in</a>", html, path)
        with patch.object(site, "AUDITS_PATH", audit_path):
            with self.client.session_transaction() as sess:
                csrf = sess["ai_csrf"]
            created = self.client.post(
                "/admin/audits/new", data={"client": "Logout Check", "csrf": csrf})
            self.assertIn(created.status_code, (301, 302))
            editor = self.client.get(created.headers["Location"])
            self.assertEqual(editor.status_code, 200)
            editor_html = editor.get_data(as_text=True)
            self.assertIn('class="admin-session"', editor_html)
            self.assertIn('>Log out</a>', editor_html)

    def test_design_showcase_guards_null_nodes(self):
        design = self.client.get("/design").get_data(as_text=True)
        self.assertNotIn("st.firstElementChild, sc=sz.firstElementChild", design)
        self.assertIn("var sz=st.querySelector('.sz'), sc=sz&&sz.querySelector('.sc'); if(!sz||!sc)return;", design)
        self.assertNotIn("sites[i].firstElementChild.firstElementChild", design)

    def test_hub_links_and_single_grok_note(self):
        hub = self.client.get("/hub").get_data(as_text=True)
        self.assertIn('data-link="lk_saai_v6" href="https://simplyagenticai.com"', hub)
        self.assertEqual(hub.count("Grok Bot subscription"), 1)
        self.assertNotIn('alt=""', hub)

    def test_home_audit_copy(self):
        home = self.client.get("/").get_data(as_text=True)
        self.assertEqual(home.count("Start with a free Growth Audit"), 1)
        self.assertIn('<a href="#jeff"><span data-edit="jeff_cta2">More about me', home)
        self.assertNotIn("professional dashboard", home)
        self.assertNotIn("MacRandle Acres community", home)
        self.assertNotIn("\u2014", home)

    def test_small_logo_assets(self):
        for name in ("logo-v5-300.webp", "logo-v5-300.jpg"):
            r = self.client.get("/" + name)
            self.assertEqual(r.status_code, 200, name)
            self.assertLess(len(r.get_data()), 25000, name)
        home = self.client.get("/").get_data(as_text=True)
        self.assertNotIn('src="logo-v5.jpg"', home)
        self.assertIn('og:image" content="https://www.macrandleacres.com/og-v5.jpg"', home)
