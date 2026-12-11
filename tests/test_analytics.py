"""GA4 checkout events, and the IP and cookie exclusions around them."""
import os
import re
import unittest
from unittest.mock import patch

os.environ.setdefault("RUN_REMINDERS", "0")
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin")

import app as site
import prompt_pack_fulfillment as delivery


GA = "G-NBSBMSR066"
OFFER_49 = "fZu28s1uz0Yy3Mgaad6g803"
BROWSER = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self._ga = os.environ.get("GA_ID")
        self._ips = os.environ.get("ANALYTICS_EXCLUDE_IPS")
        os.environ["GA_ID"] = GA
        os.environ.pop("ANALYTICS_EXCLUDE_IPS", None)
        self.client = site.app.test_client()

    def tearDown(self):
        if self._ga is None:
            os.environ.pop("GA_ID", None)
        else:
            os.environ["GA_ID"] = self._ga
        if self._ips is None:
            os.environ.pop("ANALYTICS_EXCLUDE_IPS", None)
        else:
            os.environ["ANALYTICS_EXCLUDE_IPS"] = self._ips

    def test_begin_checkout_is_on_every_tracked_page(self):
        for path in ("/", "/starter-prompts", "/hub", "/book", "/design", "/ai-employee/start"):
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn("googletagmanager.com/gtag/js?id=%s" % GA, html, path)
            self.assertIn("gtag('event','begin_checkout'", html, path)
            self.assertIn("transport_type:'beacon'", html, path)
            self.assertIn('currency:"USD"', html, path)
            self.assertIn('item_name:"One Ready-to-Run AI agent",value:29', html, path)
            self.assertIn('item_name:"Any three Ready-to-Run AI agents",value:49', html, path)
            self.assertIn('item_name:"All ten Ready-to-Run AI agents",value:99', html, path)
            self.assertIn('item_name:"AI agent setup or optimization call",value:149', html, path)
            self.assertIn(OFFER_49, html, path)
        prompts = self.client.get("/starter-prompts").get_data(as_text=True)
        self.assertEqual(prompts.count('href="https://buy.stripe.com/%s"' % OFFER_49), 1)
        self.assertIn("offer_click", prompts)

    def test_no_measurement_id_loads_no_checkout_events(self):
        os.environ.pop("GA_ID", None)
        html = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("begin_checkout", html)
        self.assertNotIn("googletagmanager", html)
        self.assertIn("Get any three, $49", html)

    def test_forwarded_for_excludes_the_default_automation_ips(self):
        for header in (
            "104.28.208.37",
            "203.0.113.8, 104.28.208.37",
            "104.28.208.37, 203.0.113.8",
            "2a09:bac5:8a04:166e::23c:3a",
            "2a09:bac5:8a04:166e:0:0:23c:3a",
            "::ffff:104.28.208.37",
        ):
            html = self.client.get("/", headers={"X-Forwarded-For": header}).get_data(as_text=True)
            self.assertNotIn("googletagmanager", html, header)
            self.assertNotIn("begin_checkout", html, header)
            self.assertIn("Get any three, $49", html, header)
        public = self.client.get("/", headers={"X-Forwarded-For": "203.0.113.8"}).get_data(as_text=True)
        self.assertIn("googletagmanager", public)
        self.assertIn("begin_checkout", public)

    def test_exclude_list_from_the_env_replaces_the_defaults(self):
        os.environ["ANALYTICS_EXCLUDE_IPS"] = "198.51.100.20, 2001:db8::5"
        blocked = self.client.get("/", headers={"X-Forwarded-For": "198.51.100.20"}).get_data(as_text=True)
        self.assertNotIn("googletagmanager", blocked)
        v6 = self.client.get("/", headers={"X-Forwarded-For": "2001:db8:0:0:0:0:0:5"}).get_data(as_text=True)
        self.assertNotIn("googletagmanager", v6)
        former = self.client.get("/", headers={"X-Forwarded-For": "104.28.208.37"}).get_data(as_text=True)
        self.assertIn("googletagmanager", former)
        self.assertEqual(len(site.analytics_exclude_ips()), 2)

    def test_notrack_cookie_suppresses_and_zero_clears_it(self):
        first = self.client.get("/hub?notrack=1")
        cookie = first.headers.get("Set-Cookie", "")
        self.assertIn("mra_notrack=1", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Max-Age=34560000", cookie)
        self.assertNotIn("googletagmanager", first.get_data(as_text=True))
        second = self.client.get("/starter-prompts")
        self.assertNotIn("googletagmanager", second.get_data(as_text=True))
        self.assertNotIn("begin_checkout", second.get_data(as_text=True))
        third = self.client.get("/?notrack=0")
        cleared = third.headers.get("Set-Cookie", "")
        self.assertIn("mra_notrack=", cleared)
        self.assertIn("Max-Age=0", cleared)
        self.assertIn("googletagmanager", third.get_data(as_text=True))
        fourth = self.client.get("/book")
        self.assertIn("begin_checkout", fourth.get_data(as_text=True))

    def test_excluded_ip_still_wins_when_notrack_is_cleared(self):
        html = self.client.get(
            "/?notrack=0", headers={"X-Forwarded-For": "104.28.208.37"}).get_data(as_text=True)
        self.assertNotIn("googletagmanager", html)

    def test_signed_in_admin_is_not_tracked(self):
        site._RL.pop("login", None)
        page = self.client.get("/admin/login")
        token = re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)
        self.client.post("/admin/login", data={"password": "test-admin", "next": "/", "csrf": token})
        html = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("googletagmanager", html)

    def test_browser_return_fires_purchase_and_file_stays_a_zip(self):
        purchase = {
            "transaction_id": "cs_live_abc123",
            "item_name": "Any three Ready-to-Run AI agents",
            "value": 49,
            "currency": "USD",
        }
        packed = delivery.Delivery(
            "zip", body=b"PK\x03\x04fake", filename="agents.zip", purchase=purchase)
        with patch.object(delivery, "fulfill", return_value=packed):
            page = self.client.get(
                "/prompt-packs/download?session_id=cs_live_abc123",
                headers={"Accept": BROWSER},
            )
            html = page.get_data(as_text=True)
            self.assertIn("text/html", page.content_type)
            self.assertIn("gtag('event','purchase'", html)
            self.assertIn('"item_name": "Any three Ready-to-Run AI agents"', html)
            self.assertIn('"value": 49', html)
            self.assertIn('"currency": "USD"', html)
            self.assertIn('"transport_type": "beacon"', html)
            self.assertIn("cs_live_abc123", html)
            self.assertIn("file=1", html)
            self.assertNotIn("prompt pack", html.lower())
            self.assertIn("Your Ready-to-Run AI agents", html)
            plain = self.client.get("/prompt-packs/download?session_id=cs_live_abc123")
            self.assertIn("application/zip", plain.content_type)
            forced = self.client.get(
                "/prompt-packs/download?session_id=cs_live_abc123&file=1",
                headers={"Accept": BROWSER},
            )
            self.assertIn("application/zip", forced.content_type)
            self.assertIn('filename="agents.zip"', forced.headers.get("Content-Disposition", ""))

    def test_excluded_return_does_not_fire_purchase(self):
        purchase = {
            "transaction_id": "cs_live_abc123",
            "item_name": "AI agent setup or optimization call",
            "value": 149,
            "currency": "USD",
        }
        missed = delivery.Delivery("error", message=delivery.MSG_NOT_A_PACK, purchase=purchase)
        with patch.object(delivery, "fulfill", return_value=missed):
            page = self.client.get(
                "/prompt-packs/download?session_id=cs_live_abc123",
                headers={"X-Forwarded-For": "104.28.208.37", "Accept": BROWSER},
            )
            html = page.get_data(as_text=True)
            self.assertIn(delivery.MSG_NOT_A_PACK, html)
            self.assertNotIn("gtag", html)
            self.assertNotIn("transport_type", html)

    def test_paid_return_names_the_four_offers(self):
        def session(price, cents, fields=None):
            data = {
                "id": "cs_live_testsession1",
                "payment_status": "paid",
                "currency": "usd",
                "amount_total": cents,
                "line_items": {"data": [{"price": {"id": price}}]},
            }
            if fields:
                data["custom_fields"] = fields
            return data

        one = delivery.describe_paid_checkout(
            session("price_29", 2900), "price_29", "price_49", "price_99")
        self.assertEqual(one["item_name"], delivery.ITEM_ONE)
        self.assertEqual(one["value"], 29)
        self.assertEqual(one["currency"], "USD")
        three = delivery.describe_paid_checkout(
            session("price_49", 4900, [{"key": "thirdpack"}]),
            "price_29", "price_49", "price_99")
        self.assertEqual(three["item_name"], delivery.ITEM_THREE)
        self.assertEqual(three["value"], 49)
        two = delivery.describe_paid_checkout(
            session("price_49", 4900), "price_29", "price_49", "price_99")
        self.assertEqual(two["item_name"], delivery.ITEM_TWO)
        ten = delivery.describe_paid_checkout(
            session("price_99", 9900), "price_29", "price_49", "price_99")
        self.assertEqual(ten["item_name"], delivery.ITEM_TEN)
        self.assertEqual(ten["value"], 99)
        setup = delivery.describe_paid_checkout(
            session("price_call", 14900), "price_29", "price_49", "price_99")
        self.assertEqual(setup["item_name"], delivery.ITEM_SETUP)
        self.assertEqual(setup["value"], 149)
        self.assertIsNone(delivery.describe_paid_checkout(
            {"payment_status": "unpaid", "amount_total": 4900}, "a", "b", "c"))


if __name__ == "__main__":
    unittest.main()
