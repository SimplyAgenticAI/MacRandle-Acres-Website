"""Admin editor for the free starter and the ten paid agent files."""
import io
import os
import re
import tempfile
import zipfile

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import unittest

import app as site
import prompt_overrides
import prompt_pack_drafts as drafts
import prompt_pack_fulfillment as delivery


FREE_URL = "/downloads/free-gmail-starter.md"
FREE_KEY = "free-gmail"
PAID_KEY = "tiktok"
PAID_FILE = "tiktok-manager-pack.md"
PAID_MARK = "You are my TikTok Manager"
FREE_MARK = "This is the free starter. It is not the $149 setup call."
EDITED_PAID = (
    "# TikTok Manager Prompt Pack\n\n"
    "You are my TikTok Manager. EDITED PAID PROMPT FOR THE ADMIN TEST.\n"
)
EDITED_FREE = (
    "# Free Gmail starter\n\n"
    "EDITED FREE PROMPT FOR THE ADMIN TEST.\n"
    "This is the free starter. It is not the $149 setup call.\n"
)
SECRET = "sk_live_unittestprompteditor"
PRICE_29 = "price_env_editor_29"
PRICE_49 = "price_env_editor_49"
PRICE_99 = "price_env_editor_99"
SESSION = "cs_live_prompteditor1"
ENV_KEYS = (
    "STRIPE_SECRET_KEY",
    "STRIPE_PRICE_ID_29",
    "STRIPE_PRICE_ID_49",
    "STRIPE_PRICE_ID_99",
    "STRIPE_PRICE_ID_UPGRADE_50",
    "STRIPE_PRICE_ID_UPGRADE_70",
)


def _repo_free():
    with open(os.path.join(site.BASE, "downloads", "free-gmail-starter.md"), "rb") as handle:
        return handle.read()


def _session(price, first=None, second=None, third=None, agent=None):
    fields = []
    if first is not None:
        fields.append({"key": "firstpack", "type": "dropdown", "dropdown": {"value": first}})
    if second is not None:
        fields.append({"key": "secondpack", "type": "dropdown", "dropdown": {"value": second}})
    if third is not None:
        fields.append({"key": "thirdpack", "type": "dropdown", "dropdown": {"value": third}})
    if agent is not None:
        fields.append({"key": "agent", "type": "dropdown", "dropdown": {"value": agent}})
    return {
        "id": SESSION,
        "object": "checkout.session",
        "payment_status": "paid",
        "livemode": True,
        "custom_fields": fields,
        "line_items": {
            "object": "list",
            "data": [{"price": {"id": price, "object": "price"}, "quantity": 1}],
        },
    }


class PromptEditorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._dir = prompt_overrides.DIR
        self._persistent = prompt_overrides.PERSISTENT
        prompt_overrides.DIR = os.path.join(self.tmp.name, "prompt_overrides")
        prompt_overrides.PERSISTENT = True
        self.addCleanup(self._restore_store)
        self._env = {key: os.environ.get(key) for key in ENV_KEYS}
        self.addCleanup(self._restore_env)
        self._fetch = delivery.fetch_checkout_session
        self.addCleanup(self._restore_fetch)
        self.client = site.app.test_client()

    def _restore_store(self):
        prompt_overrides.DIR = self._dir
        prompt_overrides.PERSISTENT = self._persistent

    def _restore_env(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _restore_fetch(self):
        delivery.fetch_checkout_session = self._fetch

    def _admin(self):
        with self.client.session_transaction() as sess:
            sess["admin"] = True

    def _token(self, key):
        page = self.client.get("/admin/prompts/" + key)
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        match = re.search(r"name='csrf' value='([^']+)'", html)
        self.assertIsNotNone(match, html)
        return match.group(1), html

    def _save(self, key, text):
        token, _html = self._token(key)
        res = self.client.post(
            "/admin/prompts/" + key,
            data={"csrf": token, "action": "save", "body": text},
        )
        return res

    def _arm_delivery(self, session):
        os.environ["STRIPE_SECRET_KEY"] = SECRET
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_29
        os.environ["STRIPE_PRICE_ID_49"] = PRICE_49
        os.environ["STRIPE_PRICE_ID_99"] = PRICE_99
        os.environ.pop("STRIPE_PRICE_ID_UPGRADE_50", None)
        os.environ.pop("STRIPE_PRICE_ID_UPGRADE_70", None)

        def fake(session_id, secret):
            self.assertEqual(session_id, SESSION)
            self.assertEqual(secret, SECRET)
            return session

        delivery.fetch_checkout_session = fake

    def _zip(self, session, filename):
        self._arm_delivery(session)
        res = self.client.get("/prompt-packs/download?session_id=" + SESSION)
        detail = res.data[:300].decode("utf-8", errors="replace")
        self.assertEqual(res.status_code, 200, detail)
        self.assertIn("application/zip", res.headers.get("Content-Type", ""), detail)
        self.assertIn('filename="%s"' % filename, res.headers.get("Content-Disposition", ""))
        self.assertNotIn(SECRET.encode("utf-8"), res.data)
        archive = zipfile.ZipFile(io.BytesIO(res.data))
        return {name: archive.read(name) for name in archive.namelist()}

    def test_catalog_lists_the_free_starter_and_ten_paid_agents(self):
        self.assertEqual(len(prompt_overrides.AGENTS), 11)
        self.assertEqual(prompt_overrides.AGENTS[0].key, FREE_KEY)
        self.assertEqual(prompt_overrides.AGENTS[0].kind, "free")
        paid = [item for item in prompt_overrides.AGENTS if item.kind == "paid"]
        self.assertEqual([item.key for item in paid], [key for key, _name in delivery.PACK_VALUE_TO_FILE])
        self.assertEqual([item.paid_name for item in paid], list(drafts.FILES))

    def test_non_admin_is_blocked(self):
        secret = "SHOULD NOT LAND IN A DOWNLOAD"
        paths = (
            "/admin/prompts",
            "/admin/prompts/" + FREE_KEY,
            "/admin/prompts/" + PAID_KEY,
            "/admin/prompts/not-a-real-agent",
        )
        for path in paths:
            res = self.client.get(path)
            self.assertEqual(res.status_code, 302, path)
            self.assertTrue(res.headers["Location"].startswith("/admin/login?next="), path)
            body = res.get_data(as_text=True)
            self.assertNotIn(PAID_MARK, body, path)
            self.assertNotIn(FREE_MARK, body, path)
            self.assertNotIn(secret, body, path)
            self.assertNotIn("<textarea", body, path)
        posted = self.client.post(
            "/admin/prompts/" + PAID_KEY,
            data={"csrf": "not-a-token", "action": "save", "body": secret},
        )
        self.assertEqual(posted.status_code, 302)
        self.assertTrue(posted.headers["Location"].startswith("/admin/login"))
        self.assertNotIn(secret, posted.get_data(as_text=True))
        self.assertFalse(os.path.isfile(os.path.join(prompt_overrides.DIR, PAID_KEY + ".md")))
        self.assertIsNone(prompt_overrides.read_override(PAID_KEY))
        self.assertEqual(self.client.get(FREE_URL).data, _repo_free())
        self.assertNotIn(secret.encode("utf-8"), drafts.paid_file_bytes(PAID_FILE))

        hidden = self.client.get("/prompt_overrides/%s.md" % PAID_KEY)
        self.assertEqual(hidden.status_code, 404)
        self.assertNotIn(secret.encode("utf-8"), hidden.data)
        draft = self.client.get("/prompt-pack-drafts/" + PAID_FILE)
        self.assertEqual(draft.status_code, 404)
        self.assertNotIn(PAID_MARK.encode("utf-8"), draft.data)
        folder = self.client.get("/prompt_pack_draft_files/" + PAID_FILE)
        self.assertEqual(folder.status_code, 404)
        self.assertNotIn(PAID_MARK.encode("utf-8"), folder.data)

    def test_saved_override_file_is_not_a_public_url(self):
        folder = os.path.join(site.BASE, "prompt_overrides")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "tiktok.md")
        payload = b"You are my TikTok Manager. PUBLIC URL LEAK CHECK."
        with open(path, "wb") as handle:
            handle.write(payload)

        def cleanup():
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(folder)
            except OSError:
                pass

        self.addCleanup(cleanup)
        for url in (
            "/prompt_overrides/tiktok.md",
            "/prompt_overrides/",
            "/prompt_overrides",
        ):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 404, url)
            self.assertNotIn(payload, res.data, url)
            self.assertNotIn(b"PUBLIC URL LEAK CHECK", res.data, url)

    def test_admin_can_load_and_save(self):
        self._admin()
        listing = self.client.get("/admin/prompts")
        self.assertEqual(listing.status_code, 200)
        html = listing.get_data(as_text=True)
        self.assertIn(">Agent prompts<", html)
        self.assertIn('class="admin-session"', html)
        self.assertIn('>Log out</a>', html)
        self.assertNotIn("\u2014", html)
        self.assertNotIn("\u2013", html)
        self.assertNotIn(PAID_MARK, html)
        for item in prompt_overrides.AGENTS:
            self.assertIn("/admin/prompts/" + item.key, html)
            self.assertIn(item.label, html)
        self.assertEqual(html.count("Repo file"), 11)

        token, editor = self._token(PAID_KEY)
        self.assertIn("<textarea", editor)
        self.assertIn(PAID_MARK, editor)
        self.assertIn("prompt_pack_draft_files/tiktok-manager-pack.md", editor)
        self.assertIn("Serving the repo file.", editor)
        self.assertIn("name='csrf' value='%s'" % token, editor)
        self.assertNotIn("\u2014", editor)
        self.assertNotIn("\u2013", editor)
        self.assertIn('class="admin-session"', editor)

        saved = self._save(PAID_KEY, EDITED_PAID)
        self.assertEqual(saved.status_code, 302)
        self.assertEqual(saved.headers["Location"], "/admin/prompts/" + PAID_KEY + "?saved=1")
        again = self.client.get(saved.headers["Location"])
        page = again.get_data(as_text=True)
        self.assertIn(site.PROMPT_MSG_SAVED, page)
        self.assertIn("EDITED PAID PROMPT FOR THE ADMIN TEST.", page)
        self.assertIn("Serving a saved edit.", page)
        self.assertIn("Saved edit", self.client.get("/admin/prompts").get_data(as_text=True))
        stored = prompt_overrides.read_override(PAID_KEY)
        self.assertEqual(stored, EDITED_PAID.encode("utf-8"))

    def test_bad_csrf_does_not_save(self):
        self._admin()
        before_paid = drafts.paid_file_bytes(PAID_FILE)
        before_repo = drafts.file_bytes(PAID_FILE)
        res = self.client.post(
            "/admin/prompts/" + PAID_KEY,
            data={"csrf": "not-the-token", "action": "save", "body": EDITED_PAID},
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn(site.PROMPT_MSG_CSRF, res.get_data(as_text=True))
        self.assertIsNone(prompt_overrides.read_override(PAID_KEY))
        self.assertEqual(drafts.paid_file_bytes(PAID_FILE), before_paid)
        self.assertEqual(drafts.file_bytes(PAID_FILE), before_repo)

    def test_saved_edit_is_what_downloads_serve(self):
        original_paid = drafts.paid_file_bytes(PAID_FILE)
        original_repo = drafts.file_bytes(PAID_FILE)
        original_gmail = drafts.paid_file_bytes("gmail-manager-pack.md")
        original_free = _repo_free()
        self.assertEqual(self.client.get(FREE_URL).data, original_free)
        self.assertIn(PAID_MARK.encode("utf-8"), original_paid)
        self.assertNotIn(b"EDITED PAID PROMPT", original_paid)

        self._admin()
        free_save = self._save(FREE_KEY, EDITED_FREE)
        self.assertEqual(free_save.status_code, 302)
        paid_save = self._save(PAID_KEY, EDITED_PAID)
        self.assertEqual(paid_save.status_code, 302)

        free = self.client.get(FREE_URL)
        self.assertEqual(free.status_code, 200)
        self.assertEqual(free.data, EDITED_FREE.encode("utf-8"))
        self.assertEqual(
            free.headers.get("Content-Disposition"),
            'attachment; filename="free-gmail-starter.md"',
        )
        self.assertNotEqual(free.data, original_free)

        one = self._zip(
            _session(PRICE_29, agent=PAID_KEY),
            delivery.ZIP_ONE,
        )
        self.assertEqual(set(one), {PAID_FILE})
        self.assertEqual(one[PAID_FILE], EDITED_PAID.encode("utf-8"))

        three = self._zip(
            _session(PRICE_49, first="gmail", second=PAID_KEY, third="meta"),
            delivery.ZIP_THREE,
        )
        self.assertEqual(set(three), {
            "gmail-manager-pack.md",
            PAID_FILE,
            "meta-manager-pack.md",
        })
        self.assertEqual(three[PAID_FILE], EDITED_PAID.encode("utf-8"))
        self.assertEqual(three["gmail-manager-pack.md"], original_gmail)
        self.assertNotIn(b"EDITED PAID PROMPT", three["gmail-manager-pack.md"])
        self.assertNotIn(b"EDITED PAID PROMPT", three["meta-manager-pack.md"])

        everything = self._zip(_session(PRICE_99), delivery.ZIP_ALL)
        self.assertEqual(set(everything), set(drafts.FILES))
        self.assertEqual(everything[PAID_FILE], EDITED_PAID.encode("utf-8"))
        self.assertEqual(everything["gmail-manager-pack.md"], original_gmail)
        for name in drafts.FILES:
            if name == PAID_FILE:
                continue
            self.assertEqual(everything[name], drafts.paid_file_bytes(name), name)
            self.assertNotIn(b"EDITED PAID PROMPT", everything[name], name)

        self.assertEqual(drafts.file_bytes(PAID_FILE), original_repo)
        self.assertIn(b"Draft for review. Not part of a live product yet.", drafts.file_bytes(PAID_FILE))
        self.assertNotIn(b"EDITED PAID PROMPT", drafts.file_bytes(PAID_FILE))
        self.assertEqual(drafts.title_of(PAID_FILE), "TikTok Manager Prompt Pack")

        outsider = site.app.test_client()
        blocked = outsider.get("/admin/prompts/" + PAID_KEY)
        self.assertEqual(blocked.status_code, 302)
        self.assertNotIn("EDITED PAID PROMPT", blocked.get_data(as_text=True))
        self.assertNotIn("EDITED FREE PROMPT", blocked.get_data(as_text=True))
        leaked = outsider.get("/prompt_overrides/tiktok.md")
        self.assertEqual(leaked.status_code, 404)
        self.assertNotIn(b"EDITED PAID PROMPT", leaked.data)

    def test_download_falls_back_to_the_repo_file(self):
        original_free = _repo_free()
        original_paid = drafts.paid_file_bytes(PAID_FILE)
        self.assertIsNone(prompt_overrides.read_override(FREE_KEY))
        self.assertIsNone(prompt_overrides.read_override(PAID_KEY))
        self.assertEqual(self.client.get(FREE_URL).data, original_free)
        self.assertEqual(drafts.paid_file_bytes(PAID_FILE), original_paid)

        self._admin()
        self.assertEqual(self._save(FREE_KEY, EDITED_FREE).status_code, 302)
        self.assertEqual(self._save(PAID_KEY, EDITED_PAID).status_code, 302)
        self.assertNotEqual(self.client.get(FREE_URL).data, original_free)
        self.assertEqual(drafts.paid_file_bytes(PAID_FILE), EDITED_PAID.encode("utf-8"))

        for key in (FREE_KEY, PAID_KEY):
            token, _html = self._token(key)
            reverted = self.client.post(
                "/admin/prompts/" + key,
                data={"csrf": token, "action": "revert"},
            )
            self.assertEqual(reverted.status_code, 302, key)
            self.assertIn("reverted=1", reverted.headers["Location"], key)
            self.assertIsNone(prompt_overrides.read_override(key), key)

        self.assertEqual(self.client.get(FREE_URL).data, original_free)
        self.assertEqual(drafts.paid_file_bytes(PAID_FILE), original_paid)
        self.assertIn(FREE_MARK.encode("utf-8"), self.client.get(FREE_URL).data)
        self.assertIn(PAID_MARK.encode("utf-8"), drafts.paid_file_bytes(PAID_FILE))
        members = self._zip(
            _session(PRICE_49, first="gmail", second=PAID_KEY, third="youtube"),
            delivery.ZIP_THREE,
        )
        self.assertEqual(members[PAID_FILE], original_paid)

    def test_missing_disk_refuses_the_save(self):
        prompt_overrides.PERSISTENT = False
        original_free = _repo_free()
        self._admin()
        listing = self.client.get("/admin/prompts")
        self.assertEqual(listing.status_code, 200)
        self.assertIn("no persistent disk", listing.get_data(as_text=True))
        self.assertIn("/var/data", listing.get_data(as_text=True))
        self.assertIn("DATA_DIR", listing.get_data(as_text=True))
        token, editor = self._token(FREE_KEY)
        self.assertIn(site.PROMPT_MSG_DISK, editor)
        res = self.client.post(
            "/admin/prompts/" + FREE_KEY,
            data={"csrf": token, "action": "save", "body": EDITED_FREE},
        )
        self.assertEqual(res.status_code, 409)
        page = res.get_data(as_text=True)
        self.assertIn(site.PROMPT_MSG_DISK, page)
        self.assertIn("EDITED FREE PROMPT FOR THE ADMIN TEST.", page)
        self.assertIsNone(prompt_overrides.read_override(FREE_KEY))
        self.assertFalse(os.path.isdir(prompt_overrides.DIR))
        self.assertEqual(self.client.get(FREE_URL).data, original_free)

    def test_admin_bar_links_the_editor_for_admins_only(self):
        for path in ("/", "/hub", "/starter-prompts"):
            logged_out = self.client.get(path).get_data(as_text=True)
            self.assertNotIn("/admin/prompts", logged_out, path)
            self.assertNotIn(">Agent prompts<", logged_out, path)
        self._admin()
        for path in ("/", "/hub", "/starter-prompts"):
            logged_in = self.client.get(path).get_data(as_text=True)
            self.assertIn('href="/admin/prompts"', logged_in, path)
            self.assertIn("Agent prompts", logged_in, path)


if __name__ == "__main__":
    unittest.main()
