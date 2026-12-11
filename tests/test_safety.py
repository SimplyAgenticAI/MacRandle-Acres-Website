"""Rate-limit trust boundary and durable JSON stores.

A forged X-Forwarded-For must not pick a fresh rate-limit key, and a crashed
or corrupt leads/bookings write must not wipe the previous good file.
"""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import app as site
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.test import EnvironBuilder


def _read(path, binary=False):
    if binary:
        with open(path, "rb") as handle:
            return handle.read()
    with open(path, encoding="utf-8") as handle:
        return handle.read()


SPOOF_HEADERS = {
    "X-Forwarded-For": "127.0.0.1, 10.1.1.1",
    "X-Real-IP": "127.0.0.1",
    "X-Admin": "1",
    "X-Authenticated-User": "admin",
    "Authorization": "Bearer admin",
}


class RateLimitTrustTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def _reset(self, bucket, *ips):
        store = site._RL.setdefault(bucket, {})
        for ip in ips:
            store.pop(ip, None)

    def test_client_ip_uses_the_proxy_appended_hop(self):
        with site.app.test_request_context(
                "/", headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.10"}):
            self.assertEqual(site.client_ip(), "203.0.113.10")
        with site.app.test_request_context(
                "/", headers={"X-Forwarded-For": " 8.8.8.8 , 203.0.113.10 "}):
            self.assertEqual(site.client_ip(), "203.0.113.10")
        with site.app.test_request_context(
                "/", headers={"X-Forwarded-For": "203.0.113.10"}):
            self.assertEqual(site.client_ip(), "203.0.113.10")
        with site.app.test_request_context("/", environ_base={"REMOTE_ADDR": "127.0.0.1"}):
            self.assertEqual(site.client_ip(), "127.0.0.1")

        proxy = site.app.wsgi_app
        self.assertIsInstance(proxy, ProxyFix)
        self.assertEqual(proxy.x_for, site.TRUSTED_PROXY_HOPS)
        self.assertEqual(proxy.x_proto, 0)
        self.assertEqual(proxy.x_host, 0)
        captured = {}
        original = proxy.app

        def spy(environ, start_response):
            captured["remote"] = environ.get("REMOTE_ADDR")
            start_response("200 OK", [])
            return [b"ok"]

        proxy.app = spy
        self.addCleanup(setattr, proxy, "app", original)
        try:
            builder = EnvironBuilder(
                path="/healthz",
                headers={"X-Forwarded-For": "1.2.3.4, 203.0.113.77"})
            try:
                environ = builder.get_environ()
                environ["REMOTE_ADDR"] = "10.0.0.8"
                proxy(environ, lambda status, headers, exc_info=None: None)
            finally:
                builder.close()
        finally:
            proxy.app = original
        self.assertEqual(captured["remote"], "203.0.113.77")

    def test_spoofed_forwarded_for_cannot_reset_login_limit(self):
        real_ip = "203.0.113.10"
        other_ip = "203.0.113.21"
        self._reset("login", real_ip, other_ip)
        limit = 8
        for i in range(limit):
            spoof = "198.51.100.%d, %s" % (i + 1, real_ip)
            res = self.client.post(
                "/admin/login",
                data={"password": "wrong-password", "next": "/admin/leads"},
                headers={"X-Forwarded-For": spoof},
            )
            self.assertEqual(res.status_code, 401, "attempt %s" % (i + 1))
        blocked = self.client.post(
            "/admin/login",
            data={"password": "test-admin", "next": "/admin/leads"},
            headers={"X-Forwarded-For": "203.0.113.200, %s" % real_ip},
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Too many attempts", blocked.get_data(as_text=True))
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.get("admin"))
        self.assertIn(real_ip, site._RL["login"])
        self.assertNotIn("198.51.100.1", site._RL["login"])
        self.assertNotIn("203.0.113.200", site._RL["login"])
        other = self.client.post(
            "/admin/login",
            data={"password": "wrong-password", "next": "/"},
            headers={"X-Forwarded-For": "198.51.100.9, %s" % other_ip},
        )
        self.assertEqual(other.status_code, 401)

    def test_spoofed_forwarded_for_cannot_reset_lead_signup_or_booking_limits(self):
        cases = (
            ("lead", "/api/lead", 6, "203.0.113.11", "203.0.113.31"),
            ("sub", "/api/subscribe", 8, "203.0.113.12", "203.0.113.32"),
            ("book", "/api/book", 8, "203.0.113.13", "203.0.113.33"),
        )
        for bucket, path, limit, real_ip, other_ip in cases:
            self._reset(bucket, real_ip, other_ip)
            for i in range(limit):
                spoof = "198.51.100.%d, %s" % ((i % 50) + 1, real_ip)
                res = self.client.post(path, json={}, headers={"X-Forwarded-For": spoof})
                self.assertNotEqual(res.status_code, 429, "%s attempt %s" % (bucket, i + 1))
                self.assertIn(res.status_code, (400, 401), "%s attempt %s" % (bucket, i + 1))
            blocked = self.client.post(
                path, json={},
                headers={"X-Forwarded-For": "203.0.113.250, %s" % real_ip})
            self.assertEqual(blocked.status_code, 429, bucket)
            self.assertIn(real_ip, site._RL[bucket])
            self.assertNotIn("203.0.113.250", site._RL[bucket])
            other = self.client.post(
                path, json={},
                headers={"X-Forwarded-For": "198.51.100.40, %s" % other_ip})
            self.assertNotEqual(other.status_code, 429, bucket)

    def test_admin_pages_redirect_without_a_session_even_with_spoofed_headers(self):
        checked = 0
        for rule in site.app.url_map.iter_rules():
            if not str(rule.rule).startswith("/admin"):
                continue
            if rule.rule in ("/admin/login", "/admin/logout"):
                continue
            path = rule.rule
            for arg in rule.arguments:
                path = path.replace("<" + arg + ">", "not-a-real-id")
            methods = sorted((rule.methods or set()) - {"HEAD", "OPTIONS"})
            for method in methods:
                res = self.client.open(path, method=method, headers=SPOOF_HEADERS, data={})
                self.assertIn(
                    res.status_code, (301, 302, 303, 307, 308, 401, 403),
                    "%s %s -> %s" % (method, path, res.status_code))
                self.assertNotEqual(res.status_code, 200, "%s %s" % (method, path))
                if res.status_code in (301, 302, 303, 307, 308):
                    location = res.headers.get("Location", "")
                    self.assertTrue(
                        location.startswith("/admin/login"),
                        "%s %s -> %s" % (method, path, location))
                with self.client.session_transaction() as sess:
                    self.assertFalse(sess.get("admin"), "%s %s" % (method, path))
                checked += 1
        self.assertGreaterEqual(checked, 15)

        login = self.client.get("/admin/login", headers=SPOOF_HEADERS)
        self.assertEqual(login.status_code, 200)
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.get("admin"))
        posted = self.client.post(
            "/admin/login",
            data={"password": "wrong-password", "next": "/admin/leads"},
            headers=SPOOF_HEADERS,
        )
        self.assertEqual(posted.status_code, 401)
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.get("admin"))
        for path in ("/api/content", "/api/scorecard", "/api/scorecard/delete"):
            res = self.client.post(
                path,
                json={"page": "main", "content": {"hero": "spoofed"}, "id": "x"},
                headers=SPOOF_HEADERS,
            )
            self.assertIn(res.status_code, (401, 403), path)
            self.assertFalse((res.get_json() or {}).get("ok"), path)


class JsonStoreSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _path(self, name):
        return os.path.join(self.tmp.name, name)

    def _crash_replace(self, path):
        real_replace = site.os.replace
        target = os.path.abspath(path)

        def crash(src, dst):
            if os.path.abspath(dst) == target:
                raise OSError("crash before replace")
            return real_replace(src, dst)

        return crash

    def test_crash_mid_write_leaves_previous_data_intact(self):
        path = self._path("leads.json")
        original = [
            {"email": "ada@example.com", "name": "Ada"},
            {"email": "grace@example.com", "name": "Grace"},
        ]
        site.save_json_store(path, original)
        updated = original + [{"email": "new@example.com", "name": "New"}]
        with self.assertLogs(site.app.logger, level="ERROR") as logs:
            with patch.object(site.os, "replace", side_effect=self._crash_replace(path)):
                with self.assertRaises(OSError):
                    site.save_json_store(path, updated)
        self.assertTrue(any("Could not save JSON store" in line for line in logs.output))
        self.assertEqual(site.load_json_store(path, list), original)
        self.assertEqual(json.loads(_read(path)), original)
        leftover = [
            name for name in os.listdir(self.tmp.name)
            if name.endswith(".tmp.json")
        ]
        self.assertEqual(leftover, [])
        # A partial temp file left beside the store is not the store.
        partial = os.path.join(self.tmp.name, ".leads.json.partial.tmp.json")
        with open(partial, "w", encoding="utf-8") as handle:
            handle.write('[{"email": "cut')
        self.assertEqual(site.load_json_store(path, list), original)

        with patch.object(site, "LEADS_PATH", path), patch.object(site, "BOOKINGS_PATH", self._path("bookings.json")):
            self.assertEqual(site.load_leads(), original)
            bookings = self._path("bookings.json")
            site.save_json_store(bookings, original)
            with self.assertLogs(site.app.logger, level="ERROR"):
                with patch.object(site.os, "replace", side_effect=self._crash_replace(bookings)):
                    self.assertFalse(site.save_bookings(updated))
            self.assertEqual(site.load_bookings(), original)

    def test_corrupt_main_recovers_from_backup_and_keeps_the_corrupt_file(self):
        path = self._path("bookings.json")
        first = [
            {"email": "ada@example.com", "slot": "one"},
            {"email": "grace@example.com", "slot": "two"},
        ]
        second = first + [{"email": "linus@example.com", "slot": "three"}]
        site.save_json_store(path, first)
        site.save_json_store(path, second)
        self.assertGreaterEqual(len(site._backup_paths(path)), 1)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write('[{"email": "truncated"')
        with self.assertLogs(site.app.logger, level="ERROR") as logs:
            recovered = site.load_json_store(path, list)
        self.assertEqual(recovered, first)
        self.assertTrue(any("Recovering JSON store" in line for line in logs.output))
        sidecars = site._corrupt_sidecars(path)
        self.assertEqual(len(sidecars), 1)
        self.assertIn("truncated", _read(sidecars[0]))
        self.assertEqual(json.loads(_read(path)), first)
        recovered.append({"email": "new@example.com", "slot": "four"})
        site.save_json_store(path, recovered)
        self.assertEqual(
            [row["email"] for row in site.load_json_store(path, list)],
            ["ada@example.com", "grace@example.com", "new@example.com"],
        )
        # The corrupt bytes are still aside after the repaired save.
        self.assertTrue(os.path.isfile(sidecars[0]))
        self.assertIn("truncated", _read(sidecars[0]))

    def test_save_failure_is_logged_and_does_not_lose_data(self):
        path = self._path("leads.json")
        original = [
            {"email": "ada@example.com"},
            {"email": "grace@example.com"},
        ]
        site.save_json_store(path, original)
        with patch.object(site, "LEADS_PATH", path):
            with self.assertLogs(site.app.logger, level="ERROR") as logs:
                with patch.object(site.os, "replace", side_effect=self._crash_replace(path)):
                    self.assertFalse(site.save_leads(original + [{"email": "new@example.com"}]))
            self.assertTrue(any("Could not save JSON store" in line for line in logs.output))
            self.assertTrue(any("crash before replace" in line for line in logs.output))
            self.assertEqual(site.load_leads(), original)

        corrupt = self._path("subscribers.json")
        blob = b'[{"email": "keep-me@example.com"}, {"email": "also@example.com"'
        with open(corrupt, "wb") as handle:
            handle.write(blob)
        with patch.object(site, "SUBSCRIBERS_PATH", corrupt):
            with self.assertLogs(site.app.logger, level="ERROR") as logs:
                with self.assertRaises(site.JsonStoreError):
                    site.save_subscribers([{"email": "new@example.com"}])
            self.assertTrue(any("near-empty" in line for line in logs.output))
            self.assertEqual(_read(corrupt, binary=True), blob)
            with self.assertLogs(site.app.logger, level="ERROR"):
                self.assertEqual(site.load_subscribers(), [])
            self.assertEqual(_read(corrupt, binary=True), blob)

    def test_backups_stay_within_the_rolling_window(self):
        self.assertGreaterEqual(site.JSON_BACKUP_KEEP, 5)
        self.assertLessEqual(site.JSON_BACKUP_KEEP, 10)
        path = self._path("audits.json")
        last = None
        for i in range(site.JSON_BACKUP_KEEP + 4):
            last = [{"id": "a", "n": i}, {"id": "b", "n": i + 1}]
            site.save_json_store(path, last)
        self.assertEqual(len(site._backup_paths(path)), site.JSON_BACKUP_KEEP)
        self.assertEqual(site.load_json_store(path, list), last)

    def test_content_writes_are_atomic_without_override_recovery(self):
        path = self._path("content.json")
        with patch.object(site, "DATA", self.tmp.name):
            site.save_content("main", {"hero": "first"})
            with self.assertLogs(site.app.logger, level="ERROR"):
                with patch.object(site.os, "replace", side_effect=OSError("crash")):
                    with self.assertRaises(OSError):
                        site.save_content("main", {"hero": "second"})
            self.assertEqual(site.load_content("main").get("hero"), "first")
            self.assertFalse(any(".bak." in name for name in os.listdir(self.tmp.name)))
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{nope")
            planted = path + ".bak.old.json"
            with open(planted, "w", encoding="utf-8") as handle:
                json.dump({"hero": "from-backup"}, handle)
            self.assertEqual(site.load_content("main"), {})
            self.assertTrue(os.path.isfile(path))
            self.assertEqual(_read(path), "{nope")


if __name__ == "__main__":
    unittest.main()
