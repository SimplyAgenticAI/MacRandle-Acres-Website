"""Gunicorn pin is exercised by import. These cover the other safety and page fixes."""
import os
import re
import tempfile
import unittest
from unittest.mock import patch

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import app as site


class AdminPasswordTests(unittest.TestCase):
    def setUp(self):
        site._RL.pop("login", None)
        self.client = site.app.test_client()

    def _token(self):
        page = self.client.get("/admin/login")
        return re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)

    def test_correct_and_incorrect_passwords(self):
        token = self._token()
        wrong = self.client.post("/admin/login", data={
            "password": "not-the-password", "csrf": token, "next": "/admin/leads"})
        self.assertEqual(wrong.status_code, 401)
        self.assertIn("Incorrect password.", wrong.get_data(as_text=True))
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.get("admin"))
        self.assertFalse(site._admin_password_ok("not-the-password"))
        self.assertTrue(site._admin_password_ok("test-admin"))
        right = self.client.post("/admin/login", data={
            "password": "test-admin", "csrf": token, "next": "/admin/leads"})
        self.assertEqual(right.status_code, 302)
        self.assertEqual(right.headers["Location"], "/admin/leads")
        with self.client.session_transaction() as sess:
            self.assertTrue(sess.get("admin"))


class LeadCsvTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "leads.json")
        self.client = site.app.test_client()
        site._RL.pop("login", None)

    def _sign_in(self):
        page = self.client.get("/admin/login")
        token = re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)
        res = self.client.post("/admin/login", data={"password": "test-admin", "csrf": token, "next": "/"})
        self.assertEqual(res.status_code, 302)
        return token

    def test_formula_prefixes_are_prefixed_with_an_apostrophe(self):
        site.save_json_store(self.path, [{
            "t": "2026-12-11T12:00:00",
            "name": '=HYPERLINK("http://evil.example")',
            "email": "ada@example.com",
            "phone": "+15551212",
            "role": "@SUM(1+1)",
            "team": "\tcmd",
            "response": "\r=1+1",
            "ads": "-10",
            "pain": "plain pain",
            "goal": "grow",
            "sms_consent": False,
            "sms_consent_at": "",
            "sms_consent_text": "",
        }])
        with patch.object(site, "LEADS_PATH", self.path):
            self._sign_in()
            csv = self.client.get("/admin/leads/export.csv")
        self.assertEqual(csv.status_code, 200)
        text = csv.get_data(as_text=True)
        self.assertIn("'=HYPERLINK", text)
        self.assertIn("'+15551212", text)
        self.assertIn("'@SUM", text)
        self.assertIn("'\tcmd", text)
        self.assertIn("'\r=1+1", text)
        self.assertIn("'-10", text)
        self.assertIn("plain pain", text)
        self.assertNotIn(",=HYPERLINK", text)
        self.assertNotIn(",+15551212", text)


class HomepageSpeedMarkupTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def test_homepage_fonts_are_non_blocking_and_fraunces_is_not_requested(self):
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn('rel="preconnect" href="https://fonts.googleapis.com"', html)
        self.assertIn('rel="preconnect" href="https://fonts.gstatic.com"', html)
        self.assertIn("display=swap", html)
        self.assertIn('rel="preload" as="style"', html)
        self.assertIn("family=Inter:wght@400;500;600;700", html)
        self.assertNotIn("family=Fraunces", html)
        self.assertIn('href="/seasonal.css"', html)
        self.assertIn("this.rel='stylesheet'", html)
        self.assertIn('fetchpriority="high"', html)
        self.assertIn('<script type="module">', html)
        self.assertIn("Remove Friction. Accelerate Growth.", html)


class ContentSecurityPolicyTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def test_report_only_header_allows_the_third_parties_the_pages_load(self):
        for path in ("/", "/book", "/starter-prompts"):
            res = self.client.get(path)
            policy = res.headers.get("Content-Security-Policy-Report-Only", "")
            self.assertTrue(policy, path)
            self.assertNotIn("Content-Security-Policy", [
                name for name, _value in res.headers.items()
                if name == "Content-Security-Policy"])
            for piece in (
                "default-src 'self'",
                "https://www.googletagmanager.com",
                "https://www.google-analytics.com",
                "https://connect.facebook.net",
                "https://fonts.googleapis.com",
                "https://fonts.gstatic.com",
                "https://checkout.stripe.com",
                "https://buy.stripe.com",
                "https://meet.jit.si",
            ):
                self.assertIn(piece, policy, path)


class PrivateCallPageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "bookings.json")
        self.client = site.app.test_client()

    def test_unknown_room_is_404_and_a_real_room_is_noindex(self):
        missing = self.client.get("/m/NoSuchRoom")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.headers.get("X-Robots-Tag"), "noindex")
        self.assertIn('name="robots" content="noindex"', missing.get_data(as_text=True))
        self.assertIn("Page not found", missing.get_data(as_text=True))

        site.save_json_store(self.path, [{
            "slot": "2026-12-16T10:00:00-05:00",
            "name": "Ada",
            "email": "ada@example.com",
            "room": "MacRandleAcres-testroom",
        }])
        with patch.object(site, "BOOKINGS_PATH", self.path):
            page = self.client.get("/m/MacRandleAcres-testroom")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertEqual(page.headers.get("X-Robots-Tag"), "noindex")
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertIn("<title>Your call with Jeff</title>", html)
        self.assertIn("Join your booked video call", html)
        self.assertIn('href="https://www.macrandleacres.com/m/MacRandleAcres-testroom"', html)
        self.assertNotIn("Growth Audit call", html)

        cancel = self.client.get("/book/cancel")
        self.assertEqual(cancel.status_code, 200)
        self.assertEqual(cancel.headers.get("X-Robots-Tag"), "noindex")
        self.assertIn('<meta name="robots" content="noindex">', cancel.get_data(as_text=True))

        sitemap = self.client.get("/sitemap.xml").get_data(as_text=True)
        llms = self.client.get("/llms.txt").get_data(as_text=True)
        for blob in (sitemap, llms):
            self.assertNotIn("/book/cancel", blob)
            self.assertNotIn("/m/", blob)


if __name__ == "__main__":
    unittest.main()
