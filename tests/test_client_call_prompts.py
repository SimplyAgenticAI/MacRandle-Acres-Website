"""Admin-only client optimization call prompts."""
import os
from html.parser import HTMLParser

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import unittest

import app as site
import client_call_prompts as prompts


ROUTE = "/admin/client-call-prompts"
HUB_PAGES = ("/", "/hub", "/starter-prompts")


class _Bits(HTMLParser):
    """Collect visible prompt text and the hidden copy sources."""

    def __init__(self):
        super().__init__()
        self._tag = ""
        self._buf = []
        self.headings = []
        self.pres = []
        self.sources = []
        self.copy_buttons = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("h3", "pre", "textarea"):
            self._tag = tag
            self._buf = []
        if tag == "button" and "copy-btn" in (attrs.get("class") or "").split():
            self.copy_buttons += 1
            self._tag = "button"
            self._buf = []

    def handle_endtag(self, tag):
        if tag != self._tag:
            return
        text = "".join(self._buf)
        if tag == "h3":
            self.headings.append(text)
        elif tag == "pre":
            self.pres.append(text)
        elif tag == "textarea":
            self.sources.append(text)
        self._tag = ""
        self._buf = []

    def handle_data(self, data):
        if self._tag:
            self._buf.append(data)


def _bits(html):
    parser = _Bits()
    parser.feed(html)
    parser.close()
    return parser


class ClientCallPromptsTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def _admin(self):
        with self.client.session_transaction() as sess:
            sess["admin"] = True

    def test_logged_out_request_hides_the_prompts(self):
        other = self.client.get("/admin/prompts")
        page = self.client.get(ROUTE)
        self.assertEqual(page.status_code, other.status_code)
        self.assertEqual(page.status_code, 302)
        self.assertEqual(page.headers["Location"], "/admin/login?next=" + ROUTE)
        body = page.get_data(as_text=True)
        self.assertNotIn(prompts.LIVE_CHECK, body)
        self.assertNotIn(prompts.INTRO, body)
        self.assertNotIn("copy-btn", body)
        self.assertNotIn("call-card", body)
        for item in prompts.cards():
            self.assertNotIn(item["title"], body)
            self.assertNotIn(item["text"][:48], body)

    def test_admin_sees_ten_cards_and_exact_copy_text(self):
        self._admin()
        page = self.client.get(ROUTE)
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers.get("X-Robots-Tag"), "noindex")
        self.assertIn("no-store", page.headers.get("Cache-Control", ""))
        html = page.get_data(as_text=True)
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertIn('data-live-check="%s"' % prompts.LIVE_CHECK, html)
        self.assertIn(prompts.INTRO, html)
        self.assertIn(">Client Optimization Call Prompts<", html)
        self.assertNotIn("\u2014", html)
        self.assertNotIn("\u2013", html)
        self.assertIn('class="admin-session"', html)
        self.assertIn('>Log out</a>', html)
        for section in prompts.SECTIONS:
            self.assertIn(section["heading"], html)
        bits = _bits(html)
        items = prompts.cards()
        self.assertEqual(len(items), 10)
        self.assertEqual(html.count('class="call-card"'), 10)
        self.assertEqual(bits.copy_buttons, 10)
        self.assertEqual(html.count(">Copy</button>"), 10)
        self.assertEqual(bits.headings, [item["title"] for item in items])
        self.assertEqual(bits.pres, [item["text"] for item in items])
        self.assertEqual(bits.sources, [item["text"] for item in items])
        self.assertIn("navigator.clipboard.writeText", html)
        self.assertIn('execCommand("copy")', html)
        for item, source in zip(items, bits.sources):
            self.assertFalse(source.startswith(item["title"]))
            self.assertEqual(item["text"], item["text"].strip())
            self.assertNotIn(">Copy<", source)
        facebook = items[6]["text"]
        self.assertEqual(facebook.count("\n"), 2)
        self.assertIn("[BUSINESS NAME]", facebook)
        self.assertIn("[BRACKETS]", prompts.SECTIONS[1]["heading"])

    def test_page_is_left_out_of_sitemap_and_llms(self):
        sitemap = self.client.get("/sitemap.xml").get_data(as_text=True)
        llms = self.client.get("/llms.txt").get_data(as_text=True)
        for blob in (sitemap, llms):
            self.assertNotIn(ROUTE, blob)
            self.assertNotIn("client-call-prompts", blob)
            self.assertNotIn("Client Optimization Call Prompts", blob)

    def test_admin_hub_links_to_the_page(self):
        for path in HUB_PAGES:
            logged_out = self.client.get(path).get_data(as_text=True)
            self.assertNotIn(ROUTE, logged_out, path)
            self.assertNotIn("Call prompts", logged_out, path)
        self._admin()
        for path in HUB_PAGES:
            logged_in = self.client.get(path).get_data(as_text=True)
            self.assertIn('href="%s"' % ROUTE, logged_in, path)
            self.assertIn("Call prompts", logged_in, path)


if __name__ == "__main__":
    unittest.main()
