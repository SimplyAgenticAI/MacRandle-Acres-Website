"""Owner review page for the attached prompt pack drafts."""
import hashlib
import os
import re

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import unittest

import app as site
import prompt_pack_drafts as drafts


PAY_149 = "https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"
DRAFT_LINE = "Draft for review. Not part of a live product yet."

# sha256 of the attached files, so a rewritten pack fails even if the download matches disk.
FILE_SHA256 = {
    "gmail-manager-pack.md": "e22ac2e6a444ce655ac8b6b6a6d97045645171e3cb983c4e7fc68340f234d209",
    "linkedin-manager-pack.md": "30aee2df5a7e19fa4d2c4dd3e12d865fb49033e519688866f1ef342426855ff4",
    "tiktok-manager-pack.md": "25e324a04f36b7e0af775ab5de5466865e732a82faeb711afdde32808c03020f",
    "meta-manager-pack.md": "1a34108b976d7cc8f2db319f9e6912e44cc282b4919d3590d9b423fa5309a8f1",
    "youtube-manager-pack.md": "a4a1dddcd6430f80b0d2983d60df3bf30308a98343bbef190b4caa8e103a3286",
    "skool-manager-pack.md": "44c34c85af38c72b7ab2cd46f49344634cfd8a4ef0c47c401d03ae011d0b5b67",
    "gpt-manager-pack.md": "52226f437fdd87ffedb06bc5c892ba0a24e2a273f0db5b37b400fd7ebb1291b0",
    "stripe-manager-pack.md": "b5d68988d7161ff2754c97d0c290510cf14c39620427d6979db7b2d45eb7e311",
    "gohighlevel-manager-pack.md": "1be7b4c694cc788dc500e8aae29b08f5579d2782634b80d68e2d5c7f6f682339",
    "google-business-manager-pack.md": "d2c843a1e432ed0d63be3ff2864478bcbb410a50d867a8369a6bb761417e98ad",
}


def _system_prompt_opener(name):
    in_code = False
    for line in drafts.file_text(name).splitlines():
        if line.startswith("```"):
            if in_code:
                break
            in_code = True
            continue
        if in_code and line.startswith("You are"):
            return line
    raise AssertionError("no system prompt opener in %s" % name)


class PromptPackDraftTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def test_review_page_lists_titles_and_hides_recipes(self):
        res = self.client.get("/prompt-pack-drafts")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertEqual(html.count('data-live-check="sp-pack-drafts-review"'), 1)
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertIn("<h1>Prompt pack drafts</h1>", html)
        self.assertIn("Owner review", html)
        self.assertIn("This page is not a purchase.", html)
        self.assertIn("Checkout is not offered here.", html)
        self.assertIn(drafts.NOTE, html)
        self.assertEqual(html.count("<li>"), 10)
        self.assertNotIn("$29", html)
        self.assertNotIn("$49", html)
        self.assertNotIn("$99", html)
        self.assertNotIn("buy.stripe.com", html)
        self.assertNotIn("stripe.com", html)
        self.assertNotIn("\u2014", html)
        self.assertNotIn("\u2013", html)
        self.assertNotIn("README-drafts", html)
        self.assertNotIn(".zip", html)
        self.assertNotIn(".md", html)
        self.assertNotIn("Download", html)
        self.assertNotIn('href="/prompt-pack-drafts/', html)
        self.assertNotIn(DRAFT_LINE, html)
        for opening in ("Most people", "Some people", "There are certain", "A lot of people"):
            self.assertFalse(html.lstrip().startswith(opening), opening)
        self.assertNotIn("stop the scroll", html.lower())

        for name in drafts.FILES:
            self.assertEqual(FILE_SHA256[name], hashlib.sha256(drafts.file_bytes(name)).hexdigest())
            title = drafts.title_of(name)
            self.assertIn("<li>%s</li>" % title, html)
            self.assertNotIn(_system_prompt_opener(name), html, name)
            self.assertNotIn(name, html, name)

    def test_public_draft_downloads_are_gone(self):
        for name in drafts.FILES:
            res = self.client.get("/prompt-pack-drafts/" + name)
            self.assertEqual(res.status_code, 404, name)
            self.assertNotIn(b"You are my", res.data, name)
            self.assertNotIn("attachment", (res.headers.get("Content-Disposition") or "").lower(), name)
            self.assertNotEqual(res.data, drafts.file_bytes(name), name)
        gmail = self.client.get("/prompt-pack-drafts/gmail-manager-pack.md")
        self.assertEqual(gmail.status_code, 404)
        self.assertNotIn(b"You are my Gmail Manager", gmail.data)
        missing = self.client.get("/prompt-pack-drafts/readme-drafts.md")
        self.assertEqual(missing.status_code, 404)
        hidden = self.client.get("/prompt_pack_draft_files/gmail-manager-pack.md")
        self.assertEqual(hidden.status_code, 404)
        self.assertNotIn(b"You are my Gmail Manager", hidden.data)

    def test_starter_prompts_links_the_review_page_and_keeps_checkout_unlinked(self):
        res = self.client.get("/starter-prompts")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn('id="sp-cta"', html)
        packs = html.split('id="sp-prompt-packs"', 1)[1].split('id="sp-cta"', 1)[0]
        self.assertIn('data-live-check="sp-prompt-packs-draft"', packs)
        self.assertEqual(html.count('data-live-check="sp-prompt-packs-two-of-ten"'), 1)
        self.assertNotIn("Owner title list", html)
        self.assertNotIn("/prompt-pack-drafts", html)
        self.assertNotIn('class="review-link"', html)
        self.assertIn('href="/downloads/free-gmail-starter.md"', packs)
        self.assertEqual(packs.count(".md"), 1)
        self.assertNotIn("gmail-manager-pack.md", packs)
        self.assertNotIn("/prompt-pack-drafts/", packs)
        self.assertEqual(packs.count("Checkout is not linked yet."), 0)
        self.assertEqual(html.count('data-live-check="sp-pack-checkout-linked"'), 1)
        self.assertIn('href="https://buy.stripe.com/cNi5kEb5936G0A41DH6g804" target="_blank" rel="noopener">Get one agent, $29</a>', packs)
        self.assertIn('href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802" target="_blank" rel="noopener">Get all ten, $99</a>', packs)
        self.assertIn('href="https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803" target="_blank" rel="noopener">Get any three, $49</a>', packs)
        self.assertLess(packs.index(">Get one agent, $29</a>"), packs.index(">Get any three, $49</a>"))
        self.assertLess(packs.index(">Get any three, $49</a>"), packs.index(">Get all ten, $99</a>"))
        self.assertEqual(html.count('data-live-check="agent-one-29-2026-11-29"'), 1)
        self.assertNotIn("No download file yet.", packs)
        self.assertEqual(html.count('data-live-check="free-gmail-starter-download-2026-11-29"'), 1)
        self.assertIn(">Get the free starter pack</a>", packs)
        self.assertIn("One agent, $29", packs)
        self.assertIn(
            "Pick one of the ten agents in the $99 card. "
            "You run it in your own AI account.",
            packs,
        )
        self.assertIn(
            "Pick any three of the ten agents in the $99 card. "
            "You run them in your own AI account.",
            packs,
        )
        self.assertIn('id="sp-packs-each-title">Any three, $49</h2>', packs)
        self.assertNotIn("Any two", packs)
        self.assertNotIn("Get any two", packs)
        self.assertIn("All ten, $99", packs)
        self.assertLess(packs.index("Starter pack, free"), packs.index("One agent, $29"))
        self.assertLess(packs.index('id="sp-free-starter"'), packs.index("One agent, $29"))
        self.assertLess(packs.index("One agent, $29"), packs.index("Any three, $49"))
        self.assertLess(packs.index("Any three, $49"), packs.index('id="sp-packs-bundle-title"'))
        self.assertLess(packs.index('id="sp-free-starter"'), packs.index('id="agent-upgrade"'))
        self.assertLess(html.index('id="sp-prompt-packs"'), html.index('id="business"'))
        self.assertLess(html.index('id="agent-upgrade"'), html.index('id="business"'))
        self.assertLess(html.index('id="business"'), html.index('id="channel"'))
        self.assertLess(html.index('id="channel"'), html.index('id="safety"'))
        self.assertLess(html.index('id="safety"'), html.index('id="cheaper"'))
        self.assertLess(html.index('id="sp-free-starter"'), html.index('id="cheaper"'))
        self.assertNotIn('id="sp-prompt-builder"', html)
        self.assertNotIn("Build your first Grok prompt", html)
        self.assertEqual(html.count('data-live-check="paid-offers-top-builder-removed-2026-11-29"'), 1)
        self.assertEqual(html.count('data-live-check="paid-offers-first-no-free-hero-2026-11-29"'), 1)
        body = html.split("<body", 1)[1]
        one = body.index("One agent, $29")
        self.assertLess(body.index("<h1>Ready-to-Run AI Agents</h1>"), one)
        self.assertGreater(body.index('<h2 data-edit="sp_title">Free AI Starter Prompts</h2>'), one)
        self.assertGreater(body.index("Remove Friction. Accelerate Growth."), one)
        self.assertGreater(body.index("Twelve prompts I've used to grow a channel"), one)
        self.assertNotIn("Owner title list", body)
        self.assertGreater(body.index('id="business"'), one)
        self.assertLess(body.index('id="sp-free-starter"'), one)
        self.assertNotIn('id="adminBar"', html)
        self.assertIn("window.__ADMIN__=false", html)
        self.assertEqual(html.count('data-live-check="paid-offers-above-free-starter-2026-11-29"'), 1)
        self.assertNotIn('<ul class="pack-list">', packs.split('id="sp-packs-bundle-title"', 1)[0])
        ninety_nine = packs.split('id="sp-packs-bundle-title"', 1)[1].split('id="agent-upgrade"', 1)[0]
        self.assertIn('<ul class="pack-list">', ninety_nine)
        self.assertLess(
            ninety_nine.index('<ul class="pack-list">'),
            ninety_nine.index('href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802"'),
        )
        self.assertIn("All ten. You run them in your own AI account.", ninety_nine)
        self.assertNotIn("This is not the $149 setup call.", ninety_nine)
        self.assertIn("Pay $149 and get started", ninety_nine)
        self.assertIn(PAY_149, ninety_nine)
        self.assertNotIn(PAY_149, packs.split(">Get all ten, $99</a>", 1)[0])
        listed = re.findall(r"<li>(.*?)</li>", ninety_nine)
        self.assertEqual(listed, [
            "Gmail Manager",
            "LinkedIn Manager",
            "TikTok Manager",
            "Meta Manager",
            "YouTube Manager",
            "Skool Manager",
            "Graphics Manager (GPT Manager)",
            "Stripe Manager",
            "GoHighLevel Manager",
            "Google Business Manager",
        ])
        nav = html.split("<nav", 1)[1].split("</nav>", 1)[0]
        self.assertEqual(html.count('data-live-check="sp-nav-no-overlap"'), 1)
        self.assertIn('data-live-check="sp-nav-no-overlap"', nav)
        self.assertIn('href="#sp-prompt-packs">Agents</a>', nav)
        self.assertIn('href="#sp-free-prompts">Free prompts</a>', nav)
        self.assertNotIn("Free Growth Audit", nav)
        self.assertNotIn("/prompt-pack-drafts", nav)

        hrefs = re.findall(r'href="(https://buy\.stripe\.com/[^"]+)"', html)
        self.assertEqual(hrefs, [
            "https://buy.stripe.com/cNi5kEb5936G0A41DH6g804",
            "https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803",
            "https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802",
            PAY_149,
            "https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802",
            "https://buy.stripe.com/cNi5kEb5936G0A41DH6g804",
            PAY_149,
        ])
        self.assertEqual(html.count('href="%s"' % PAY_149), 2)
        nav = html.split("<nav", 1)[1].split("</nav>", 1)[0]
        cta = html.split('id="sp-cta"', 1)[1].split("</section>", 1)[0]
        self.assertEqual(nav.count('href="%s"' % PAY_149), 0)
        self.assertIn('href="#sp-packs-bundle-title">Get all ten, $99</a>', nav)
        self.assertEqual(cta.count('href="%s"' % PAY_149), 1)
        self.assertIn("Pay $149 and get started", cta)
        self.assertNotIn("\u2014", html)
        self.assertNotIn("\u2013", html)


if __name__ == "__main__":
    unittest.main()
