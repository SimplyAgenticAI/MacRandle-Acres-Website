"""Rate-limit trust boundary and durable JSON stores.

A forged X-Forwarded-For must not pick a fresh rate-limit key, and a crashed
or corrupt leads/bookings write must not wipe the previous good file.
"""
import json
import os
import re
import tempfile
import unittest
from unittest.mock import patch

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import app as site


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

    def _cloudflare(self, ip, spoof="198.51.100.9", proxy="10.0.0.8"):
        """Public Render request: Cloudflare saw `ip`, the caller forged the left hop."""
        return {
            "CF-Ray": "8ebfa3c389291234-EWR",
            "CF-Connecting-IP": ip,
            "X-Forwarded-For": "%s, %s, %s" % (spoof, ip, proxy),
        }

    def test_client_ip_uses_cloudflare_or_the_first_forwarded_address(self):
        with site.app.test_request_context("/", headers={
            "CF-Ray": "8ebfa3c389291234-EWR",
            "CF-Connecting-IP": "203.0.113.10",
            "True-Client-IP": "198.51.100.1",
            "X-Forwarded-For": "1.1.1.1, 203.0.113.10, 10.0.0.8",
        }):
            self.assertEqual(site.client_ip(), "203.0.113.10")
        with site.app.test_request_context("/", headers={
            "CF-Ray": "8ebfa3c389291234-EWR",
            "True-Client-IP": "203.0.113.50",
            "X-Forwarded-For": "1.1.1.1, 10.0.0.8",
        }):
            self.assertEqual(site.client_ip(), "203.0.113.50")
        # No CF-Ray: a supplied CF-Connecting-IP is not treated as Cloudflare's.
        with site.app.test_request_context("/", headers={
            "CF-Connecting-IP": "203.0.113.77",
            "X-Forwarded-For": "198.51.100.8, 10.0.0.8",
        }):
            self.assertEqual(site.client_ip(), "198.51.100.8")
        with site.app.test_request_context(
                "/", headers={"X-Forwarded-For": " 203.0.113.10 , 10.0.0.8 "}):
            self.assertEqual(site.client_ip(), "203.0.113.10")
        with site.app.test_request_context("/", environ_base={"REMOTE_ADDR": "127.0.0.1"}):
            self.assertEqual(site.client_ip(), "127.0.0.1")

    def _login_csrf(self):
        page = self.client.get("/admin/login")
        match = re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True))
        self.assertIsNotNone(match)
        return match.group(1)

    def test_spoofed_forwarded_for_cannot_reset_login_limit(self):
        real_ip = "203.0.113.10"
        other_ip = "203.0.113.21"
        self._reset("login", real_ip, other_ip)
        token = self._login_csrf()
        limit = 8
        for i in range(limit):
            res = self.client.post(
                "/admin/login",
                data={"password": "wrong-password", "next": "/admin/leads", "csrf": token},
                headers=self._cloudflare(real_ip, spoof="198.51.100.%d" % (i + 1),
                                         proxy="10.0.0.%d" % ((i % 20) + 1)),
            )
            self.assertEqual(res.status_code, 401, "attempt %s" % (i + 1))
        blocked = self.client.post(
            "/admin/login",
            data={"password": "test-admin", "next": "/admin/leads", "csrf": token},
            headers=self._cloudflare(real_ip, spoof="203.0.113.200", proxy="10.9.9.9"),
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Too many attempts", blocked.get_data(as_text=True))
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.get("admin"))
        self.assertIn(real_ip, site._RL["login"])
        self.assertNotIn("198.51.100.1", site._RL["login"])
        self.assertNotIn("203.0.113.200", site._RL["login"])
        self.assertNotIn("10.0.0.1", site._RL["login"])
        other = self.client.post(
            "/admin/login",
            data={"password": "wrong-password", "next": "/", "csrf": token},
            headers=self._cloudflare(other_ip, spoof="198.51.100.9", proxy="10.0.0.1"),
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
                res = self.client.post(path, json={}, headers=self._cloudflare(
                    real_ip, spoof="198.51.100.%d" % ((i % 50) + 1),
                    proxy="10.0.0.%d" % ((i % 20) + 1)))
                self.assertNotEqual(res.status_code, 429, "%s attempt %s" % (bucket, i + 1))
                self.assertIn(res.status_code, (400, 401), "%s attempt %s" % (bucket, i + 1))
            blocked = self.client.post(
                path, json={},
                headers=self._cloudflare(real_ip, spoof="203.0.113.250", proxy="10.9.9.9"))
            self.assertEqual(blocked.status_code, 429, bucket)
            self.assertIn(real_ip, site._RL[bucket])
            self.assertNotIn("203.0.113.250", site._RL[bucket])
            self.assertNotIn("10.9.9.9", site._RL[bucket])
            other = self.client.post(
                path, json={},
                headers=self._cloudflare(other_ip, spoof="198.51.100.40", proxy="10.9.9.9"))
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
        token = re.search(r'name="csrf" value="([^"]+)"', login.get_data(as_text=True)).group(1)
        posted = self.client.post(
            "/admin/login",
            data={"password": "wrong-password", "next": "/admin/leads", "csrf": token},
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


class AdminSessionAndCsrfTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.client = site.app.test_client()

    def _sign_in(self):
        site._RL.pop("login", None)
        page = self.client.get("/admin/login")
        token = re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)
        res = self.client.post(
            "/admin/login",
            data={"password": "test-admin", "csrf": token, "next": "/"},
        )
        self.assertEqual(res.status_code, 302, res.get_data(as_text=True))
        return token, res

    def test_admin_login_cookie_is_secure_httponly_and_lax(self):
        self.assertTrue(site.app.config["SESSION_COOKIE_SECURE"])
        self.assertEqual(site.app.config["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertIs(site.app.config["SESSION_COOKIE_HTTPONLY"], True)
        self.assertTrue(site.session_cookie_secure())
        with patch.dict(os.environ, {"SESSION_COOKIE_INSECURE": "1"}):
            self.assertFalse(site.session_cookie_secure())
        _token, res = self._sign_in()
        cookies = " ".join(res.headers.getlist("Set-Cookie"))
        self.assertIn("Secure", cookies)
        self.assertIn("HttpOnly", cookies)
        self.assertIn("SameSite=Lax", cookies)
        self.assertIn("session=", cookies)

    def test_login_rejects_a_missing_or_invalid_token(self):
        missing = self.client.post(
            "/admin/login", data={"password": "test-admin", "next": "/"})
        self.assertEqual(missing.status_code, 403)
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.get("admin"))
        token, _res = self._sign_in()
        self.client.get("/admin/logout")
        bad = self.client.post(
            "/admin/login",
            data={"password": "test-admin", "csrf": "not-the-token", "next": "/"},
        )
        self.assertEqual(bad.status_code, 403)
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.get("admin"))
            self.assertNotEqual(sess.get("ai_csrf"), "")
        again = self.client.post(
            "/admin/login",
            data={"password": "test-admin", "csrf": token, "next": "/admin/leads"},
        )
        self.assertEqual(again.status_code, 302)
        self.assertEqual(again.headers["Location"], "/admin/leads")

    def test_each_admin_mutation_rejects_a_bad_token_and_accepts_a_real_one(self):
        score_path = os.path.join(self.tmp.name, "scorecards.json")
        audit_path = os.path.join(self.tmp.name, "audits.json")
        settings_path = os.path.join(self.tmp.name, "settings.json")
        booking_path = os.path.join(self.tmp.name, "bookings.json")
        content_dir = os.path.join(self.tmp.name, "content")
        os.makedirs(content_dir)
        slot = "2026-12-11T15:00:00-05:00"
        site.save_json_store(booking_path, [{"slot": slot, "name": "Ada", "email": "ada@example.com"}])

        with patch.object(site, "SCORECARDS_PATH", score_path), \
                patch.object(site, "AUDITS_PATH", audit_path), \
                patch.object(site, "SETTINGS_PATH", settings_path), \
                patch.object(site, "BOOKINGS_PATH", booking_path), \
                patch.object(site, "DATA", content_dir):
            token = self._sign_in()[0]

            missing = self.client.post("/api/content", json={"keep_me": "no"})
            self.assertEqual(missing.status_code, 403)
            bad = self.client.post(
                "/api/content", json={"keep_me": "no"}, headers={"X-CSRF-Token": "nope"})
            self.assertEqual(bad.status_code, 403)
            self.assertEqual(site.load_content("main"), {})
            saved = self.client.post(
                "/api/content", json={"keep_me": "yes"}, headers={"X-CSRF-Token": token})
            self.assertEqual(saved.status_code, 200)
            self.assertEqual(site.load_content("main").get("keep_me"), "yes")

            ghost = self.client.post(
                "/api/scorecard", json={"client": "Ghost", "month": "May", "metrics": {}})
            self.assertEqual(ghost.status_code, 403)
            self.assertFalse(os.path.exists(score_path))
            created = self.client.post(
                "/api/scorecard",
                json={"client": "Ada", "month": "May", "metrics": {}},
                headers={"X-CSRF-Token": token},
            )
            self.assertEqual(created.status_code, 200)
            sid = created.get_json()["id"]
            self.assertIn(sid, site.load_scorecards())
            self.assertEqual(
                self.client.post("/api/scorecard/delete", json={"id": sid}).status_code, 403)
            self.assertIn(sid, site.load_scorecards())
            gone = self.client.post(
                "/api/scorecard/delete", json={"id": sid}, headers={"X-CSRF-Token": token})
            self.assertEqual(gone.status_code, 200)
            self.assertNotIn(sid, site.load_scorecards())

            self.assertEqual(
                self.client.post("/admin/bookings/delete", data={"slot": slot}).status_code, 403)
            self.assertEqual(
                self.client.post(
                    "/admin/bookings/delete", data={"slot": slot, "csrf": "nope"}).status_code,
                403)
            self.assertEqual(len(site.load_bookings()), 1)
            removed = self.client.post(
                "/admin/bookings/delete", data={"slot": slot, "csrf": token})
            self.assertIn(removed.status_code, (301, 302))
            self.assertEqual(site.load_bookings(), [])

            self.assertEqual(
                self.client.post("/admin/audits/new", data={"client": "Ghost"}).status_code, 403)
            self.assertEqual(site.load_audits(), [])
            made = self.client.post(
                "/admin/audits/new", data={"client": "Ada Lovelace", "csrf": token})
            self.assertIn(made.status_code, (301, 302))
            aid = made.headers["Location"].rstrip("/").split("/")[-1]
            self.assertEqual(site.load_audits()[0]["client"], "Ada Lovelace")
            untouched = self.client.post(
                "/admin/audits/" + aid, json={"client": "Hacked", "items": {}})
            self.assertEqual(untouched.status_code, 403)
            self.assertEqual(site.load_audits()[0]["client"], "Ada Lovelace")
            edited = self.client.post(
                "/admin/audits/" + aid,
                json={"client": "Ada Updated", "items": {}},
                headers={"X-CSRF-Token": token},
            )
            self.assertEqual(edited.status_code, 200)
            self.assertTrue(edited.get_json()["ok"])
            self.assertEqual(site.load_audits()[0]["client"], "Ada Updated")
            blocked_ai = self.client.post(
                "/admin/audits/" + aid + "/optimize", json={"notes": []})
            self.assertEqual(blocked_ai.status_code, 403)
            self.assertEqual(site.load_audits()[0]["client"], "Ada Updated")
            accepted_ai = self.client.post(
                "/admin/audits/" + aid + "/optimize",
                json={"notes": []},
                headers={"X-CSRF-Token": token},
            )
            self.assertEqual(accepted_ai.status_code, 400)
            self.assertEqual(site.load_audits()[0]["client"], "Ada Updated")
            self.assertEqual(
                self.client.post("/admin/audits/" + aid + "/delete").status_code, 403)
            self.assertEqual(len(site.load_audits()), 1)
            deleted = self.client.post(
                "/admin/audits/" + aid + "/delete", data={"csrf": token})
            self.assertIn(deleted.status_code, (301, 302))
            self.assertEqual(site.load_audits(), [])

            self.assertEqual(
                self.client.post("/admin/settings/ai-key", data={"key": "local-test-key"}).status_code,
                403)
            self.assertEqual(site.load_settings(), {})
            stored = self.client.post(
                "/admin/settings/ai-key",
                data={"key": "local-test-key", "csrf": token},
            )
            self.assertIn(stored.status_code, (301, 302))
            self.assertEqual(site.load_settings().get("anthropic_api_key"), "local-test-key")

            with patch.object(site, "process_reminders", return_value=0) as reminders:
                preview = self.client.get("/admin/reminders/run")
                self.assertEqual(preview.status_code, 200)
                self.assertIn("Run reminder check", preview.get_data(as_text=True))
                reminders.assert_not_called()
                self.assertEqual(self.client.post("/admin/reminders/run").status_code, 403)
                reminders.assert_not_called()
                ran = self.client.post("/admin/reminders/run", data={"csrf": token})
                self.assertEqual(ran.status_code, 200)
                self.assertIn("Reminder check ran", ran.get_data(as_text=True))
                reminders.assert_called_once()

            with patch.dict(os.environ, {
                "SMTP_HOST": "smtp.example.com",
                "SMTP_USER": "jeff@example.com",
                "SMTP_PASS": "secret",
                "SMTP_FROM": "jeff@example.com",
            }):
                with patch("smtplib.SMTP") as smtp, patch("smtplib.SMTP_SSL") as smtp_ssl:
                    peeked = self.client.get("/admin/smtp-test?send=1")
                    self.assertEqual(peeked.status_code, 200)
                    self.assertIn("No test email sent", peeked.get_data(as_text=True))
                    smtp.assert_not_called()
                    smtp_ssl.assert_not_called()
                    self.assertEqual(self.client.post("/admin/smtp-test").status_code, 403)
                    smtp.assert_not_called()
                    sent = self.client.post("/admin/smtp-test", data={"csrf": token})
                    self.assertEqual(sent.status_code, 200)
                    self.assertTrue(smtp.called or smtp_ssl.called)


if __name__ == "__main__":
    unittest.main()
