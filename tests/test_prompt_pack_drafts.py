"""Owner review page for the attached prompt pack drafts."""
import hashlib
import os
import re
from html import unescape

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


def _text_content(fragment):
    text = re.sub(r"<[^>]+>", " ", fragment)
    text = unescape(text)
    return re.sub(r"\s+", " ", text)


def _visible_line(line):
    if line.startswith("## "):
        line = line[3:]
    elif line.startswith("# "):
        line = line[2:]
    elif line.startswith("- "):
        line = line[2:]
    else:
        numbered = re.match(r"\d+\. (.*)", line)
        if numbered:
            line = numbered.group(1)
    return line.replace("**", "").strip()


class PromptPackDraftTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def test_review_page_lists_every_attached_draft(self):
        res = self.client.get("/prompt-pack-drafts")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertEqual(html.count('data-live-check="sp-pack-drafts-review"'), 1)
        self.assertIn("<h1>Prompt pack drafts</h1>", html)
        self.assertIn("This page is not a purchase.", html)
        self.assertIn("Checkout is not offered here.", html)
        self.assertIn("Graphics Manager Prompt Pack (GPT Manager)", html)
        self.assertNotIn("$49", html)
        self.assertNotIn("$99", html)
        self.assertNotIn("buy.stripe.com", html)
        self.assertNotIn("stripe.com", html)
        self.assertNotIn("\u2014", html)
        self.assertNotIn("\u2013", html)
        self.assertNotIn("README-drafts", html)
        self.assertNotIn(".zip", html)
        for opening in ("Most people", "Some people", "There are certain", "A lot of people"):
            self.assertFalse(html.lstrip().startswith(opening), opening)
        self.assertNotIn("stop the scroll", html.lower())
        self.assertEqual(html.count(DRAFT_LINE), 8)

        for name in drafts.FILES:
            self.assertEqual(FILE_SHA256[name], hashlib.sha256(drafts.file_bytes(name)).hexdigest())
            stem = name[:-3]
            start = html.index('<article class="draft" id="%s">' % stem)
            end = html.index("</article>", start)
            article = html[start:end]
            text = _text_content(article)
            if name in drafts.FILES_WITHOUT_DRAFT_LINE:
                self.assertNotIn(DRAFT_LINE, article, name)
            else:
                self.assertEqual(article.count(DRAFT_LINE), 1, name)
            self.assertIn('href="/prompt-pack-drafts/%s"' % name, article)
            self.assertIn("Download %s" % name, article)
            for line in drafts.file_text(name).splitlines():
                if not line.strip() or line.strip() == "```":
                    continue
                visible = _visible_line(line)
                self.assertIn(visible, text, "%s: %s" % (name, visible[:80]))

    def test_each_download_is_the_attached_file(self):
        for name in drafts.FILES:
            res = self.client.get("/prompt-pack-drafts/" + name)
            self.assertEqual(res.status_code, 200, name)
            raw = drafts.file_bytes(name)
            self.assertEqual(res.data, raw, name)
            self.assertEqual(hashlib.sha256(res.data).hexdigest(), FILE_SHA256[name], name)
            disposition = res.headers.get("Content-Disposition", "")
            content_type = res.headers.get("Content-Type", "")
            self.assertIn('filename="%s"' % name, disposition, name)
            self.assertIn("attachment", disposition.lower(), name)
            self.assertIn("markdown", content_type, name)
        missing = self.client.get("/prompt-pack-drafts/readme-drafts.md")
        self.assertEqual(missing.status_code, 404)
        hidden = self.client.get("/prompt_pack_draft_files/gmail-manager-pack.md")
        self.assertEqual(hidden.status_code, 404)

    def test_starter_prompts_links_the_review_page_and_keeps_checkout_unlinked(self):
        res = self.client.get("/starter-prompts")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn('id="sp-cta"', html)
        packs = html.split('id="sp-prompt-packs"', 1)[1].split('id="sp-cta"', 1)[0]
        self.assertIn('data-live-check="sp-prompt-packs-draft"', packs)
        self.assertIn(
            '<a href="/prompt-pack-drafts">Review the prompt pack drafts</a>. '
            "These are drafts for review, not a purchase.",
            packs,
        )
        self.assertNotIn(".md", packs)
        self.assertNotIn("buy.stripe.com", packs)
        self.assertEqual(packs.count("Checkout is not linked yet."), 3)
        self.assertEqual(
            len(re.findall(r"<button\b[^>]*\bdisabled\b[^>]*>Get this pack, \$49</button>", packs)),
            2,
        )
        self.assertEqual(
            len(re.findall(r"<button\b[^>]*\bdisabled\b[^>]*>Get the full bundle, \$99</button>", packs)),
            1,
        )
        self.assertIn("On this page. No download file yet.", packs)
        self.assertIn(
            "Gmail Manager, LinkedIn Manager, and additional agent packs, as downloads. "
            "This is not the setup call.",
            packs,
        )
        self.assertNotIn("Skool Manager", packs)
        self.assertNotIn("YouTube Manager", packs)

        hrefs = re.findall(r'href="(https://buy\.stripe\.com/[^"]+)"', html)
        self.assertEqual(hrefs, [PAY_149, PAY_149])
        nav = html.split("<nav", 1)[1].split("</nav>", 1)[0]
        cta = html.split('id="sp-cta"', 1)[1].split("</section>", 1)[0]
        self.assertEqual(nav.count('href="%s"' % PAY_149), 1)
        self.assertEqual(cta.count('href="%s"' % PAY_149), 1)
        self.assertIn("Pay $149 and get started", nav)
        self.assertIn("Pay $149 and get started", cta)
        self.assertNotIn("\u2014", html)
        self.assertNotIn("\u2013", html)


if __name__ == "__main__":
    unittest.main()
