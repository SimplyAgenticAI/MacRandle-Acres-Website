"""Public download for the free weekday Gmail starter."""
import hashlib
import os

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import unittest

import app as site
import prompt_pack_drafts as drafts


FREE_URL = "/downloads/free-gmail-starter.md"
FREE_NAME = "free-gmail-starter.md"
FREE_SHA256 = "a4075c0b28095a15df76f3459edcc8ca9a5d977e56454e0e4c0669657b621e58"
MARKER = 'data-live-check="free-gmail-starter-download-2026-11-29"'
PAID_GMAIL = "gmail-manager-pack.md"


def _free_bytes():
    path = os.path.join(site.BASE, "downloads", FREE_NAME)
    with open(path, "rb") as handle:
        return handle.read()


class FreeGmailStarterTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def test_download_returns_the_exact_file(self):
        body = _free_bytes()
        self.assertEqual(hashlib.sha256(body).hexdigest(), FREE_SHA256)
        self.assertTrue(body.endswith(b"This is the free starter. It is not the $149 setup call.\n"))
        self.assertIn(b"into your agent's instructions.", body)
        self.assertEqual(body.count(b"'"), 1)
        self.assertNotIn("\u2019".encode("utf-8"), body)
        self.assertNotIn("You are my Gmail Manager".encode("utf-8"), body)
        self.assertNotIn(b"Prompt Pack", body)
        self.assertNotIn(b"stop the scroll", body.lower())
        self.assertNotIn("\u2014".encode("utf-8"), body)
        self.assertNotIn("\u2013".encode("utf-8"), body)
        self.assertNotIn(PAID_GMAIL.encode("utf-8"), body)
        self.assertNotEqual(body, drafts.file_bytes(PAID_GMAIL))

        res = self.client.get(FREE_URL)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, body)
        self.assertEqual(
            res.headers.get("Content-Disposition"),
            'attachment; filename="free-gmail-starter.md"',
        )
        self.assertNotIn("session", (res.headers.get("Set-Cookie") or "").lower())

    def test_paid_gmail_draft_stays_closed_and_unlock_is_unchanged(self):
        paid = self.client.get("/prompt-pack-drafts/" + PAID_GMAIL)
        self.assertEqual(paid.status_code, 404)
        self.assertNotEqual(paid.data, _free_bytes())
        self.assertNotIn(b"You are my Gmail Manager", paid.data)
        self.assertNotIn(b"Free Gmail starter", paid.data)
        hidden = self.client.get("/prompt_pack_draft_files/" + PAID_GMAIL)
        self.assertEqual(hidden.status_code, 404)
        self.assertNotIn(b"You are my Gmail Manager", hidden.data)

        unlock = self.client.get("/prompt-packs/download")
        self.assertEqual(unlock.status_code, 200)
        self.assertNotIn("attachment", (unlock.headers.get("Content-Disposition") or "").lower())
        self.assertNotEqual(unlock.data, _free_bytes())
        self.assertNotIn(b"# Free Gmail starter", unlock.data)
        self.assertNotIn(b"You are my Gmail Manager", unlock.data)
        self.assertIn('data-live-check="sp-pack-paid-download"', unlock.get_data(as_text=True))

    def test_starter_prompts_links_the_free_download(self):
        html = self.client.get("/starter-prompts").get_data(as_text=True)
        self.assertEqual(html.count(MARKER), 1)
        self.assertEqual(html.count('data-live-check="paid-offers-above-free-starter-2026-11-29"'), 1)
        self.assertLess(html.index('id="sp-free-starter"'), html.index("One agent, $29"))
        self.assertLess(html.index("One agent, $29"), html.index("Any three, $49"))
        self.assertLess(html.index("Any three, $49"), html.index("All ten, $99"))
        self.assertLess(html.index("All ten, $99"), html.index('id="agent-upgrade"'))
        self.assertLess(html.index('id="sp-prompt-packs"'), html.index('id="business"'))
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
        for paid in ("One agent, $29", "Any three, $49", "All ten, $99"):
            for marker in ('id="business"', 'id="channel"', 'id="safety"', 'id="cheaper"'):
                self.assertLess(html.index(paid), html.index(marker))
            self.assertLess(html.index('id="sp-free-starter"'), html.index(paid))
        self.assertNotIn('id="adminBar"', html)
        self.assertIn("window.__ADMIN__=false", html)
        packs = html.split('id="sp-free-starter"', 1)[1].split("</article>", 1)[0]
        self.assertIn(MARKER, packs)
        self.assertIn('href="/downloads/free-gmail-starter.md">Get the free starter pack</a>', packs)
        self.assertNotIn("No download file yet.", html)
        self.assertNotIn('href="#sp-free-starter"', html)
        self.assertNotIn(PAID_GMAIL, packs)
        self.assertNotIn("Prompt Pack", packs)
        self.assertNotIn("\u2014", packs)
        self.assertNotIn("\u2013", packs)
        self.assertIn("One agent, $29", html)
        self.assertIn("Any three, $49", html)
        self.assertIn("All ten, $99", html)
        self.assertIn('data-live-check="agent-upgrade-2026-11-29"', html)


if __name__ == "__main__":
    unittest.main()
