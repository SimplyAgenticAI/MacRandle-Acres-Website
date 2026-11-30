"""Paid prompt pack delivery after Stripe Checkout."""
import io
import json
import os
import re
import time
import urllib.parse
import zipfile

os.environ["RUN_REMINDERS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_PASSWORD"] = "test-admin"

import unittest

import app as site
import prompt_pack_drafts as drafts
import prompt_pack_fulfillment as delivery


# Not a real Stripe key. It only has to look like a live key to the format check.
SECRET = "sk_live_unittestnotarealkey"
PRICE_29 = "price_env_29"
PRICE_49 = "price_env_49"
PRICE_99 = "price_env_99"
PRICE_50 = "price_env_50"
PRICE_70 = "price_env_70"
SESSION = "cs_live_unittestsession1"
# Documented live Price ids. They must not unlock a file unless the env var matches.
DOCUMENTED_29 = "price_1UhHYTKAWBo2NxJs4a9Ot12U"
DOCUMENTED_49 = "price_1UhCaWKAWBo2NxJswMYfPMut"
DOCUMENTED_50 = "price_1UhHiEKAWBo2NxJsvXCDwFKz"
DOCUMENTED_70 = "price_1UhHiDKAWBo2NxJs5VDuHqu6"
DRAFT_LINE = b"Draft for review. Not part of a live product yet."

EXPECTED_H1 = {
    "gmail-manager-pack.md": "Gmail Manager Prompt Pack",
    "linkedin-manager-pack.md": "LinkedIn Manager Prompt Pack",
    "tiktok-manager-pack.md": "TikTok Manager Prompt Pack",
    "meta-manager-pack.md": "Meta Manager Prompt Pack",
    "youtube-manager-pack.md": "YouTube Manager Prompt Pack",
    "skool-manager-pack.md": "Skool Manager Prompt Pack",
    "gpt-manager-pack.md": "Graphics Manager Prompt Pack (GPT Manager)",
    "stripe-manager-pack.md": "Stripe Manager Prompt Pack",
    "gohighlevel-manager-pack.md": "GoHighLevel Manager Prompt Pack",
    "google-business-manager-pack.md": "Google Business Manager Prompt Pack",
}


def _session(payment_status="paid", price=PRICE_49, first="gmail", second="linkedin",
             livemode=True, extra_prices=(), agent=None, third=None):
    fields = []
    if first is not None:
        fields.append({"key": "firstpack", "type": "dropdown", "dropdown": {"value": first}})
    if second is not None:
        fields.append({"key": "secondpack", "type": "dropdown", "dropdown": {"value": second}})
    if third is not None:
        fields.append({"key": "thirdpack", "type": "dropdown", "dropdown": {"value": third}})
    if agent is not None:
        fields.append({"key": "agent", "type": "dropdown", "dropdown": {"value": agent}})
    data = [{"price": {"id": price, "object": "price"}, "quantity": 1}]
    for extra in extra_prices:
        data.append({"price": {"id": extra, "object": "price"}, "quantity": 1})
    return {
        "id": SESSION,
        "object": "checkout.session",
        "payment_status": payment_status,
        "livemode": livemode,
        "custom_fields": fields,
        "line_items": {"object": "list", "data": data},
    }


class PromptPackDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()
        self._saved_fetch = delivery.fetch_checkout_session
        self._saved_http = delivery._http_get
        self._env = {
            "STRIPE_SECRET_KEY": os.environ.get("STRIPE_SECRET_KEY"),
            "STRIPE_PRICE_ID_29": os.environ.get("STRIPE_PRICE_ID_29"),
            "STRIPE_PRICE_ID_49": os.environ.get("STRIPE_PRICE_ID_49"),
            "STRIPE_PRICE_ID_99": os.environ.get("STRIPE_PRICE_ID_99"),
            "STRIPE_PRICE_ID_UPGRADE_50": os.environ.get("STRIPE_PRICE_ID_UPGRADE_50"),
            "STRIPE_PRICE_ID_UPGRADE_70": os.environ.get("STRIPE_PRICE_ID_UPGRADE_70"),
        }
        os.environ["STRIPE_SECRET_KEY"] = SECRET
        os.environ["STRIPE_PRICE_ID_49"] = PRICE_49
        os.environ["STRIPE_PRICE_ID_99"] = PRICE_99
        os.environ.pop("STRIPE_PRICE_ID_29", None)
        os.environ.pop("STRIPE_PRICE_ID_UPGRADE_50", None)
        os.environ.pop("STRIPE_PRICE_ID_UPGRADE_70", None)
        self.session = _session()
        self.fetched = []

        def fake(session_id, secret):
            self.fetched.append((session_id, secret))
            if isinstance(self.session, Exception):
                raise self.session
            return self.session

        delivery.fetch_checkout_session = fake

    def tearDown(self):
        delivery.fetch_checkout_session = self._saved_fetch
        delivery._http_get = self._saved_http
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _get(self, session_id=SESSION):
        return self.client.get("/prompt-packs/download?session_id=" + session_id)

    def _forbid_fetch(self):
        def fake(session_id, secret):
            raise AssertionError("Stripe was called")

        delivery.fetch_checkout_session = fake

    def _assert_no_file(self, res, message):
        self.assertEqual(res.status_code, 200)
        body = res.get_data(as_text=True)
        self.assertIn(message, body)
        self.assertEqual(body.count('data-live-check="sp-pack-paid-download"'), 1)
        self.assertIn('<meta name="robots" content="noindex">', body)
        disposition = res.headers.get("Content-Disposition") or ""
        self.assertNotIn("attachment", disposition.lower())
        self.assertFalse(res.data.startswith(b"PK"))
        self.assertNotIn("You are my", body)
        self.assertNotIn(SECRET, body)
        self.assertNotIn(DRAFT_LINE.decode("utf-8"), body)
        self.assertNotIn("\u2014", body)
        self.assertNotIn("\u2013", body)
        for name in drafts.FILES:
            self.assertNotIn(name, body)

    def _members(self, res, filename):
        self.assertEqual(res.status_code, 200)
        self.assertIn("application/zip", res.headers.get("Content-Type", ""))
        disposition = res.headers.get("Content-Disposition", "")
        self.assertIn("attachment", disposition.lower())
        self.assertIn('filename="%s"' % filename, disposition)
        self.assertNotIn(SECRET, disposition)
        archive = zipfile.ZipFile(io.BytesIO(res.data))
        return {name: archive.read(name) for name in archive.namelist()}

    def test_choice_tokens_cover_the_ten_h1_labels(self):
        pairs = delivery.PACK_VALUE_TO_FILE
        self.assertEqual([name for _value, name in pairs], list(drafts.FILES))
        values = [value for value, _name in pairs]
        self.assertEqual(len(values), len(set(values)))
        self.assertEqual(drafts.option_labels(), tuple(EXPECTED_H1[name] for name in drafts.FILES))
        for value, name in pairs:
            self.assertRegex(value, r"^[A-Za-z0-9]+$")
            self.assertEqual(drafts.title_of(name), EXPECTED_H1[name])
            self.assertLessEqual(len(EXPECTED_H1[name]), 100)
        self.assertRegex(delivery.ONE_PACK_KEY, r"^[A-Za-z0-9]+$")
        self.assertRegex(delivery.FIRST_PACK_KEY, r"^[A-Za-z0-9]+$")
        self.assertRegex(delivery.SECOND_PACK_KEY, r"^[A-Za-z0-9]+$")
        self.assertEqual(delivery.ONE_PACK_KEY, "agent")
        self.assertEqual(delivery.ONE_PACK_LABEL, "Which agent")
        self.assertEqual(delivery.FIRST_PACK_KEY, "firstpack")
        self.assertEqual(delivery.FIRST_PACK_LABEL, "First agent")
        self.assertEqual(delivery.SECOND_PACK_KEY, "secondpack")
        self.assertEqual(delivery.SECOND_PACK_LABEL, "Second agent")
        self.assertRegex(delivery.THIRD_PACK_KEY, r"^[A-Za-z0-9]+$")
        self.assertEqual(delivery.THIRD_PACK_KEY, "thirdpack")
        self.assertEqual(delivery.THIRD_PACK_LABEL, "Third agent")
        self.assertLessEqual(len(delivery.ONE_PACK_LABEL), 50)
        self.assertLessEqual(len(delivery.FIRST_PACK_LABEL), 50)
        self.assertLessEqual(len(delivery.SECOND_PACK_LABEL), 50)
        self.assertLessEqual(len(delivery.THIRD_PACK_LABEL), 50)
        self.assertIn("key thirdpack", delivery.__doc__)
        self.assertIn("label Third agent", delivery.__doc__)
        self.assertIn("New checkouts are any three.", delivery.__doc__)
        self.assertIn("only the two dropdowns still delivers those two.", delivery.__doc__)
        self.assertEqual(delivery.ZIP_TWO, "macrandle-acres-any-two.zip")
        self.assertEqual(delivery.ZIP_THREE, "macrandle-acres-any-three.zip")
        self.assertIn(DOCUMENTED_49, delivery.__doc__)
        self.assertIn("STRIPE_PRICE_ID_29", delivery.__doc__)
        self.assertIn(DOCUMENTED_29, delivery.__doc__)
        self.assertIn("not a second way in", delivery.__doc__)

    def test_paid_bytes_drop_only_the_draft_line(self):
        for name in drafts.FILES:
            raw = drafts.file_bytes(name)
            paid = drafts.paid_file_bytes(name)
            expected = "".join(
                line for line in raw.decode("utf-8").splitlines(keepends=True)
                if line.rstrip("\r\n") != DRAFT_LINE.decode("utf-8")
            ).encode("utf-8")
            self.assertEqual(paid, expected, name)
            self.assertNotIn(DRAFT_LINE, paid, name)
            if name in drafts.FILES_WITHOUT_DRAFT_LINE:
                self.assertEqual(paid, raw, name)
            else:
                self.assertIn(DRAFT_LINE, raw, name)
                self.assertNotEqual(paid, raw, name)

    def test_missing_secret_serves_no_file(self):
        os.environ.pop("STRIPE_SECRET_KEY", None)
        self._forbid_fetch()
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_CONFIGURED)

    def test_test_mode_key_serves_no_file(self):
        os.environ["STRIPE_SECRET_KEY"] = "sk_test_unittestnotarealkey"
        self._forbid_fetch()
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_CONFIGURED)
        self.assertNotIn("sk_test_unittestnotarealkey", res.get_data(as_text=True))

    def test_missing_price_env_serves_no_file(self):
        os.environ.pop("STRIPE_PRICE_ID_99", None)
        self._forbid_fetch()
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_CONFIGURED)

    def test_unpaid_session_serves_no_file(self):
        self.session = _session(payment_status="unpaid", first="gmail", second="meta")
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_PAID)
        self.assertEqual(self.fetched, [(SESSION, SECRET)])

    def test_paid_49_two_distinct_packs_serves_only_those_files(self):
        self.session = _session(first="gmail", second="linkedin")
        res = self._get()
        members = self._members(res, delivery.ZIP_TWO)
        self.assertEqual(set(members), {"gmail-manager-pack.md", "linkedin-manager-pack.md"})
        for name in members:
            self.assertEqual(members[name], drafts.file_bytes(name), name)
            self.assertEqual(members[name], drafts.paid_file_bytes(name), name)
            self.assertNotIn(DRAFT_LINE, members[name], name)
        self.assertNotIn(b"You are my TikTok Manager", res.data)
        self.assertNotIn(b"You are my Meta Manager", res.data)

    def test_paid_49_strips_the_draft_line_and_keeps_the_rest(self):
        self.session = _session(first="meta", second="tiktok")
        res = self._get()
        members = self._members(res, delivery.ZIP_TWO)
        self.assertEqual(set(members), {"meta-manager-pack.md", "tiktok-manager-pack.md"})
        for name in members:
            self.assertEqual(members[name], drafts.paid_file_bytes(name), name)
            self.assertNotIn(DRAFT_LINE, members[name], name)
            self.assertIn(DRAFT_LINE, drafts.file_bytes(name), name)
        joined = b"\n".join(members.values())
        self.assertNotIn(b"You are my Gmail Manager", joined)
        self.assertNotIn(b"You are my YouTube Manager", joined)

    def test_paid_49_three_distinct_packs_serves_only_those_files(self):
        self.session = _session(first="gmail", second="linkedin", third="meta")
        res = self._get()
        members = self._members(res, delivery.ZIP_THREE)
        self.assertEqual(set(members), {
            "gmail-manager-pack.md",
            "linkedin-manager-pack.md",
            "meta-manager-pack.md",
        })
        for name in members:
            self.assertEqual(members[name], drafts.paid_file_bytes(name), name)
            self.assertNotIn(DRAFT_LINE, members[name], name)
        self.assertIn(DRAFT_LINE, drafts.file_bytes("meta-manager-pack.md"))
        self.assertNotIn(b"You are my TikTok Manager", res.data)
        self.assertNotIn(delivery.ZIP_TWO, res.headers.get("Content-Disposition", ""))
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_29
        self.session = _session(first=" youtube ", second="skool", third="stripe")
        res = self._get()
        members = self._members(res, delivery.ZIP_THREE)
        self.assertEqual(set(members), {
            "youtube-manager-pack.md",
            "skool-manager-pack.md",
            "stripe-manager-pack.md",
        })

    def test_thirdpack_present_but_not_three_distinct_serves_nothing(self):
        cases = (
            _session(first="gmail", second="linkedin", third="gmail"),
            _session(first="gmail", second="gmail", third="linkedin"),
            _session(first="gmail", second="linkedin", third="all"),
            _session(first="gmail", second="linkedin", third=""),
            _session(first="gmail", second=None, third="tiktok"),
            _session(first=None, second=None, third="tiktok"),
            _session(first="Gmail", second="linkedin", third="meta"),
            _session(first="youtube", second="skool", third="youtube"),
        )
        for session in cases:
            self.session = session
            res = self._get()
            self._assert_no_file(res, delivery.MSG_NEED_THREE)
            self.assertNotIn(delivery.ZIP_TWO, res.headers.get("Content-Disposition", ""))
            self.assertNotIn(delivery.ZIP_THREE, res.headers.get("Content-Disposition", ""))
        self.session = _session(first="gmail", second="linkedin", third="tiktok")
        self.session["custom_fields"].append(
            {"key": "thirdpack", "type": "dropdown", "dropdown": {"value": "meta"}}
        )
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NEED_THREE)
        self.session = _session(first="gmail", second="linkedin")
        self.session["custom_fields"].append(
            {"key": "thirdpack", "type": "text", "text": {"value": "tiktok"}}
        )
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NEED_THREE)

    def test_paid_99_and_149_ignore_a_third_dropdown(self):
        self.session = _session(price=PRICE_99, first="gmail", second="linkedin", third="tiktok")
        res = self._get()
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))
        self.session = _session(
            price="price_149_setup_call", first="gmail", second="linkedin", third="tiktok"
        )
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_A_PACK)

    def test_same_pack_twice_serves_nothing(self):
        self.session = _session(first="gmail", second="gmail")
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NEED_TWO)
        self.assertFalse(res.data.startswith(b"PK"))

    def test_missing_choice_serves_nothing(self):
        self.session = _session(first="youtube", second=None)
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NEED_TWO)

    def test_invalid_choice_serves_nothing(self):
        for first, second in (
            ("gmail", "all"),
            ("Gmail Manager Prompt Pack", "linkedin"),
            ("gmail-manager-pack.md", "linkedin"),
            ("Gmail", "linkedin"),
            ("gmail", ""),
        ):
            self.session = _session(first=first, second=second)
            res = self._get()
            self._assert_no_file(res, delivery.MSG_NEED_TWO)

    def test_duplicate_field_does_not_guess(self):
        self.session = _session(first="gmail", second="skool")
        self.session["custom_fields"].append(
            {"key": "firstpack", "type": "dropdown", "dropdown": {"value": "meta"}}
        )
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NEED_TWO)

    def test_paid_99_zip_contains_all_ten_without_the_draft_line(self):
        self.session = _session(price=PRICE_99, first=None, second=None)
        res = self._get()
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))
        self.assertEqual(len(members), 10)
        for name, payload in members.items():
            self.assertEqual(payload, drafts.paid_file_bytes(name), name)
            self.assertNotIn(DRAFT_LINE, payload, name)
            if name in drafts.FILES_WITHOUT_DRAFT_LINE:
                self.assertEqual(payload, drafts.file_bytes(name), name)
            else:
                self.assertNotEqual(payload, drafts.file_bytes(name), name)

    def test_paid_99_does_not_shrink_to_the_dropdown_choices(self):
        self.session = _session(price=PRICE_99, first="gmail", second="gmail")
        res = self._get()
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))

    def test_test_mode_session_serves_nothing(self):
        self.session = _session(livemode=False, first="gmail", second="linkedin")
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_CONFIRMED)

    def test_unknown_and_setup_call_prices_serve_nothing(self):
        for price in ("price_149_setup_call", "price_unknown", DOCUMENTED_49, DOCUMENTED_29):
            self.session = _session(price=price, first="gmail", second="linkedin", agent="gmail")
            res = self._get()
            self._assert_no_file(res, delivery.MSG_NOT_A_PACK)
        self.session = _session(price=PRICE_49, extra_prices=("price_149_setup_call",))
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_A_PACK)

    def test_paid_29_serves_only_the_chosen_file(self):
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_29
        for value, name in delivery.PACK_VALUE_TO_FILE:
            self.session = _session(price=PRICE_29, first=None, second=None, agent=value)
            res = self._get()
            members = self._members(res, delivery.ZIP_ONE)
            self.assertEqual(set(members), {name})
            self.assertEqual(members[name], drafts.paid_file_bytes(name), name)
            self.assertNotIn(DRAFT_LINE, members[name], name)
        self.session = _session(price=PRICE_29, first=None, second=None, agent=" gmail ")
        res = self._get()
        members = self._members(res, delivery.ZIP_ONE)
        self.assertEqual(set(members), {"gmail-manager-pack.md"})

    def test_paid_29_uses_the_agent_field_not_the_49_dropdowns(self):
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_29
        self.session = _session(price=PRICE_29, first="gmail", second="linkedin", agent="meta")
        res = self._get()
        members = self._members(res, delivery.ZIP_ONE)
        self.assertEqual(set(members), {"meta-manager-pack.md"})
        self.assertEqual(members["meta-manager-pack.md"], drafts.paid_file_bytes("meta-manager-pack.md"))
        self.assertNotIn(DRAFT_LINE, members["meta-manager-pack.md"])
        self.assertIn(DRAFT_LINE, drafts.file_bytes("meta-manager-pack.md"))

    def test_paid_29_missing_or_bad_choice_serves_nothing(self):
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_29
        cases = (
            _session(price=PRICE_29, first=None, second=None),
            _session(price=PRICE_29, first="gmail", second="linkedin"),
            _session(price=PRICE_29, first=None, second=None, agent=""),
            _session(price=PRICE_29, first=None, second=None, agent="all"),
            _session(price=PRICE_29, first=None, second=None, agent="Gmail"),
            _session(price=PRICE_29, first=None, second=None, agent="gmail-manager-pack.md"),
        )
        for session in cases:
            self.session = session
            res = self._get()
            self._assert_no_file(res, delivery.MSG_NEED_ONE)
        self.session = _session(price=PRICE_29, first=None, second=None, agent="gmail")
        self.session["custom_fields"].append(
            {"key": "agent", "type": "dropdown", "dropdown": {"value": "meta"}}
        )
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NEED_ONE)
        self.session = _session(price=PRICE_29, first=None, second=None, agent="gmail")
        self.session["custom_fields"] = [{"key": "agent", "type": "text", "text": {"value": "gmail"}}]
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NEED_ONE)

    def test_49_and_99_keep_working_when_29_is_set(self):
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_29
        self.session = _session(price=PRICE_49, first="gmail", second="linkedin", agent="tiktok")
        res = self._get()
        members = self._members(res, delivery.ZIP_TWO)
        self.assertEqual(set(members), {"gmail-manager-pack.md", "linkedin-manager-pack.md"})
        self.session = _session(price=PRICE_99, first="gmail", second="gmail", agent="tiktok")
        res = self._get()
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))
        self.session = _session(price=PRICE_49, first=None, second=None, agent="gmail")
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NEED_TWO)
        self.session = _session(price="price_149_setup_call", first=None, second=None, agent="gmail")
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_A_PACK)
        self.session = _session(
            price=PRICE_29, extra_prices=(PRICE_49,), first=None, second=None, agent="gmail"
        )
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_A_PACK)

    def test_unset_29_leaves_49_and_99_and_blocks_a_29_session(self):
        self.assertIsNone(os.environ.get("STRIPE_PRICE_ID_29"))
        self.session = _session(price=DOCUMENTED_29, first=None, second=None, agent="gmail")
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_A_PACK)
        self.session = _session(price=PRICE_29, first=None, second=None, agent="gmail")
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_A_PACK)
        self.session = _session(first="skool", second="gpt")
        res = self._get()
        members = self._members(res, delivery.ZIP_TWO)
        self.assertEqual(set(members), {"skool-manager-pack.md", "gpt-manager-pack.md"})
        self.session = _session(price=PRICE_99, first=None, second=None)
        res = self._get()
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))

    def test_env_29_price_is_what_matches(self):
        os.environ["STRIPE_PRICE_ID_29"] = "price_from_env_not_the_comment"
        self.session = _session(
            price="price_from_env_not_the_comment", first=None, second=None, agent="youtube"
        )
        res = self._get()
        members = self._members(res, delivery.ZIP_ONE)
        self.assertEqual(set(members), {"youtube-manager-pack.md"})
        self.assertNotIn(DRAFT_LINE, members["youtube-manager-pack.md"])
        self.session = _session(price=DOCUMENTED_29, first=None, second=None, agent="youtube")
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_A_PACK)

    def test_29_colliding_with_another_price_serves_nothing(self):
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_49
        self._forbid_fetch()
        res = self._get()
        self._assert_no_file(res, delivery.MSG_NOT_CONFIGURED)

    def test_env_price_is_what_matches(self):
        os.environ["STRIPE_PRICE_ID_49"] = "price_from_env_not_the_comment"
        self.session = _session(price="price_from_env_not_the_comment", first="gpt", second="stripe")
        res = self._get()
        members = self._members(res, delivery.ZIP_TWO)
        self.assertEqual(set(members), {"gpt-manager-pack.md", "stripe-manager-pack.md"})
        self.assertNotIn(DRAFT_LINE, members["gpt-manager-pack.md"])
        self.assertNotIn(DRAFT_LINE, members["stripe-manager-pack.md"])

    def test_missing_session_id_does_not_call_stripe(self):
        self._forbid_fetch()
        res = self.client.get("/prompt-packs/download")
        self._assert_no_file(res, delivery.MSG_NEED_SESSION)
        other = self.client.get("/prompt-packs/download?checkout_session_id=" + SESSION)
        self._assert_no_file(other, delivery.MSG_NEED_SESSION)

    def test_test_mode_session_id_does_not_call_stripe(self):
        self._forbid_fetch()
        res = self._get("cs_test_unittestsession1")
        self._assert_no_file(res, delivery.MSG_NOT_CONFIRMED)

    def test_fetch_keeps_the_secret_out_of_the_url_and_errors(self):
        seen = {}

        def fake_http(url, secret):
            seen.setdefault("urls", []).append(url)
            seen["secret"] = secret
            if len(seen["urls"]) == 1:
                payload = {
                    "id": SESSION,
                    "livemode": True,
                    "payment_status": "paid",
                    "line_items": {"data": []},
                }
            else:
                payload = {"data": [{"price": {"id": PRICE_99}}]}
            return 200, json.dumps(payload).encode("utf-8")

        delivery._http_get = fake_http
        delivery.fetch_checkout_session = self._saved_fetch
        data = delivery.fetch_checkout_session(SESSION, SECRET)
        self.assertEqual(delivery.price_ids_of(data), [PRICE_99])
        self.assertEqual(seen["secret"], SECRET)
        self.assertEqual(len(seen["urls"]), 2)
        for url in seen["urls"]:
            self.assertNotIn(SECRET, url)
            self.assertIn("https://api.stripe.com/v1/checkout/sessions/", url)
        self.assertIn("expand", seen["urls"][0])

        def missing(url, secret):
            return 404, b'{"error":{"message":"No such checkout.session"}}'

        delivery._http_get = missing
        with self.assertRaises(delivery.StripeLookupError) as caught:
            delivery.fetch_checkout_session(SESSION, SECRET)
        self.assertNotIn(SECRET, str(caught.exception))
        self.assertNotIn("sk_live", str(caught.exception))

    def test_starter_prompts_checkout_stays_unlinked(self):
        html = self.client.get("/starter-prompts").get_data(as_text=True)
        packs = html.split('id="sp-prompt-packs"', 1)[1].split('id="sp-cta"', 1)[0]
        self.assertIn('id="sp-cta"', html)
        self.assertEqual(packs.count("Checkout is not linked yet."), 0)
        pay_29 = "https://buy.stripe.com/cNi5kEb5936G0A41DH6g804"
        self.assertIn('href="%s"' % pay_29, packs)
        self.assertIn('href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802"', packs)
        self.assertIn('href="https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803"', packs)
        self.assertEqual(html.count(pay_29), 2)
        self.assertEqual(html.count('data-live-check="agent-one-29-2026-11-29"'), 1)
        self.assertEqual(html.count('data-live-check="sp-pack-checkout-linked"'), 1)
        self.assertNotIn("disabled", packs)
        self.assertEqual(html.count('data-live-check="sp-prompt-packs-two-of-ten"'), 1)
        pay_149 = "https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"
        self.assertNotIn(pay_149, packs.split(">Get all ten, $99</a>", 1)[0])
        self.assertIn(pay_149, packs.split(">Get all ten, $99</a>", 1)[1])
        self.assertNotIn("9B65kE6OT4aK5Uo0zD6g802", packs.split(">Get all ten, $99</a>", 1)[1].split("Get any three", 1)[0])
        self.assertIn('href="https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803" target="_blank" rel="noopener">Get any three, $49</a>', packs)
        self.assertIn('id="sp-packs-each-title">Any three, $49</h2>', packs)
        self.assertNotIn("Any two", packs)
        self.assertNotIn("Get any two", packs)
        self.assertNotIn("No download file yet.", packs)
        self.assertIn('href="/downloads/free-gmail-starter.md"', packs)
        self.assertEqual(packs.count(".md"), 1)
        self.assertNotIn("gmail-manager-pack.md", packs)
        self.assertEqual(html.count('data-live-check="free-gmail-starter-download-2026-11-29"'), 1)
        hrefs = re.findall(r'href="(https://buy\.stripe\.com/[^"]+)"', html)
        self.assertEqual(hrefs.count(pay_149), 2)
        self.assertEqual(html.count('href="%s"' % pay_149), 2)
        nav = html.split("<nav", 1)[1].split("</nav>", 1)[0]
        cta = html.split('id="sp-cta"', 1)[1].split("</section>", 1)[0]
        self.assertEqual(nav.count(pay_149), 0)
        self.assertIn('href="#sp-packs-bundle-title">Get all ten, $99</a>', nav)
        self.assertNotIn("9B65kE6OT4aK5Uo0zD6g802", nav)
        self.assertNotIn(pay_29, nav)
        self.assertEqual(cta.count(pay_149), 1)
        self.assertIn("9B65kE6OT4aK5Uo0zD6g802", cta)
        self.assertNotIn("fZu28s1uz0Yy3Mgaad6g803", cta)
        self.assertIn(pay_29, cta)
        self.assertIn(">or start with one for $29</a>", cta)
        self.assertNotIn("btn btn-gold pay-149", cta)
        thanks = self.client.get("/thank-you").get_data(as_text=True)
        self.assertIn("Payment received", thanks)
        self.assertNotIn("prompt-packs/download", thanks)
        self.assertNotIn("You are my Gmail Manager", thanks)

    def _enable_upgrades(self):
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_29
        os.environ["STRIPE_PRICE_ID_UPGRADE_50"] = PRICE_50
        os.environ["STRIPE_PRICE_ID_UPGRADE_70"] = PRICE_70

    def _serve(self, sessions):
        by_id = {item["id"]: item for item in sessions}

        def fake(session_id, secret):
            self.fetched.append((session_id, secret))
            if session_id not in by_id:
                raise delivery.StripeLookupError("missing")
            return by_id[session_id]

        delivery.fetch_checkout_session = fake

    def test_paid_upgrade_70_delivers_all_ten_when_prior_29_email_matches(self):
        self._enable_upgrades()
        prior_id = "cs_live_prior29aaaa"
        upgrade_id = "cs_live_upgrade70aa"
        prior = _session(price=PRICE_29, first=None, second=None, agent="gmail")
        prior["id"] = prior_id
        prior["customer_details"] = {"email": "buyer@example.com", "name": "Buyer Example"}
        upgrade = _session(price=PRICE_70, first=None, second=None)
        upgrade["id"] = upgrade_id
        upgrade["mode"] = "payment"
        upgrade["customer_email"] = "Buyer@Example.com"
        upgrade["metadata"] = {"prior_session_id": prior_id, "prior_price": "29"}
        self._serve([prior, upgrade])
        res = self._get(upgrade_id)
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))
        self.assertNotIn(SECRET.encode(), res.data)
        self.assertEqual([item[0] for item in self.fetched], [upgrade_id, prior_id])

    def test_paid_upgrade_50_delivers_all_ten_when_prior_49_email_matches(self):
        self._enable_upgrades()
        prior_id = "cs_live_prior49aaaa"
        upgrade_id = "cs_live_upgrade50aa"
        prior = _session(price=PRICE_49, first="gmail", second="linkedin")
        prior["id"] = prior_id
        prior["customer_email"] = "buyer@example.com"
        upgrade = _session(price=PRICE_50, first=None, second=None)
        upgrade["id"] = upgrade_id
        upgrade["mode"] = "payment"
        upgrade["customer_details"] = {"email": "buyer@example.com"}
        upgrade["metadata"] = {"prior_session_id": prior_id, "prior_price": "49"}
        self._serve([prior, upgrade])
        res = self._get(upgrade_id)
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))
        joined = b"\n".join(members.values())
        self.assertNotIn(DRAFT_LINE, joined)

    def test_upgrade_prior_check_blocks_the_file(self):
        self._enable_upgrades()
        prior_29 = _session(price=PRICE_29, first=None, second=None, agent="gmail")
        prior_29["id"] = "cs_live_prior29aaaa"
        prior_29["customer_details"] = {"email": "buyer@example.com"}
        prior_49 = _session(price=PRICE_49, first="gmail", second="meta")
        prior_49["id"] = "cs_live_prior49aaaa"
        prior_49["customer_details"] = {"email": "buyer@example.com"}
        other = _session(price="price_149_setup_call", first=None, second=None)
        other["id"] = "cs_live_priorother1"
        other["customer_details"] = {"email": "buyer@example.com"}
        unpaid = _session(price=PRICE_29, first=None, second=None, agent="gmail", payment_status="unpaid")
        unpaid["id"] = "cs_live_priorunpaid"
        unpaid["customer_details"] = {"email": "buyer@example.com"}
        cases = [
            ("cs_live_upgrade70aa", PRICE_70, "cs_live_prior49aaaa", "29", "buyer@example.com"),
            ("cs_live_upgrade50aa", PRICE_50, "cs_live_prior29aaaa", "49", "buyer@example.com"),
            ("cs_live_upgrade70bb", PRICE_70, "cs_live_prior29aaaa", "29", "other@example.com"),
            ("cs_live_upgrade70cc", PRICE_70, "cs_live_priorother1", "29", "buyer@example.com"),
            ("cs_live_upgrade70dd", PRICE_70, "cs_live_priorunpaid", "29", "buyer@example.com"),
            ("cs_live_upgrade70ee", PRICE_70, "", "29", "buyer@example.com"),
            ("cs_live_upgrade70ff", PRICE_70, "cs_live_prior29aaaa", "49", "buyer@example.com"),
        ]
        sessions = [prior_29, prior_49, other, unpaid]
        for upgrade_id, price, prior_id, token, email in cases:
            upgrade = _session(price=price, first=None, second=None)
            upgrade["id"] = upgrade_id
            upgrade["mode"] = "payment"
            upgrade["customer_email"] = email
            upgrade["metadata"] = {"prior_session_id": prior_id, "prior_price": token}
            sessions.append(upgrade)
        self._serve(sessions)
        for upgrade_id, _price, _prior_id, _token, _email in cases:
            res = self._get(upgrade_id)
            self._assert_no_file(res, delivery.MSG_NOT_CONFIRMED)

    def test_upgrade_without_payment_mode_does_not_unlock(self):
        self._enable_upgrades()
        prior = _session(price=PRICE_29, first=None, second=None, agent="gmail")
        prior["id"] = "cs_live_prior29aaaa"
        prior["customer_details"] = {"email": "buyer@example.com"}
        upgrade = _session(price=PRICE_70, first=None, second=None)
        upgrade["id"] = "cs_live_upgrade70aa"
        upgrade["customer_email"] = "buyer@example.com"
        upgrade["metadata"] = {"prior_session_id": prior["id"], "prior_price": "29"}
        self._serve([prior, upgrade])
        res = self._get(upgrade["id"])
        self._assert_no_file(res, delivery.MSG_NOT_CONFIRMED)

    def test_29_49_and_99_still_deliver_when_upgrade_prices_are_set(self):
        self._enable_upgrades()
        self.session = _session(price=PRICE_29, first=None, second=None, agent="skool")
        res = self._get()
        members = self._members(res, delivery.ZIP_ONE)
        self.assertEqual(set(members), {"skool-manager-pack.md"})
        self.session = _session(price=PRICE_49, first="gmail", second="youtube")
        res = self._get()
        members = self._members(res, delivery.ZIP_TWO)
        self.assertEqual(set(members), {"gmail-manager-pack.md", "youtube-manager-pack.md"})
        self.session = _session(price=PRICE_99, first=None, second=None)
        res = self._get()
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))

    def test_unset_upgrade_env_does_not_unlock_and_leaves_49_and_99(self):
        self.assertIsNone(os.environ.get("STRIPE_PRICE_ID_UPGRADE_50"))
        self.assertIsNone(os.environ.get("STRIPE_PRICE_ID_UPGRADE_70"))
        for price in (PRICE_50, PRICE_70, DOCUMENTED_50, DOCUMENTED_70):
            self.session = _session(price=price, first=None, second=None)
            self.session["mode"] = "payment"
            self.session["customer_email"] = "buyer@example.com"
            self.session["metadata"] = {
                "prior_session_id": "cs_live_prior29aaaa",
                "prior_price": "29",
            }
            res = self._get()
            self._assert_no_file(res, delivery.MSG_NOT_A_PACK)
        self.session = _session(first="gmail", second="linkedin")
        res = self._get()
        members = self._members(res, delivery.ZIP_TWO)
        self.assertEqual(set(members), {"gmail-manager-pack.md", "linkedin-manager-pack.md"})
        self.session = _session(price=PRICE_99, first=None, second=None)
        res = self._get()
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))

    def test_upgrade_price_colliding_with_99_still_delivers_99(self):
        os.environ["STRIPE_PRICE_ID_UPGRADE_50"] = PRICE_50
        os.environ["STRIPE_PRICE_ID_UPGRADE_70"] = PRICE_99
        self.session = _session(price=PRICE_99, first=None, second=None)
        res = self._get()
        members = self._members(res, delivery.ZIP_ALL)
        self.assertEqual(set(members), set(drafts.FILES))
        self.assertEqual(len(self.fetched), 1)


def _paid(session_id, price, email=None, customer_email=None, customer=None,
          livemode=True, payment_status="paid", status="complete", extra_prices=(),
          created=100):
    data = [{"price": {"id": price}, "quantity": 1}]
    for extra in extra_prices:
        data.append({"price": {"id": extra}, "quantity": 1})
    return {
        "id": session_id,
        "livemode": livemode,
        "payment_status": payment_status,
        "status": status,
        "mode": "payment",
        "customer_details": None if email is None else {"email": email, "name": "Buyer Example"},
        "customer_email": customer_email,
        "customer": customer,
        "created": created,
        "line_items": {"object": "list", "has_more": False, "data": data},
    }


class _StripeBox(object):
    def __init__(self):
        self.complete = []
        self.open_sessions = []
        self.customers = {}
        self.posts = []
        self.gets = []
        self.always_more = False
        self.fail = False

    def get(self, url, secret):
        self.gets.append(url)
        if SECRET in url or secret != SECRET:
            raise AssertionError("secret leaked into a Stripe URL")
        if self.fail:
            return 500, b""
        if self.always_more:
            row = _paid("cs_live_unrelated01", "price_other", email="other@example.com")
            return 200, json.dumps({"data": [row], "has_more": True}).encode()
        parsed = urllib.parse.urlparse(url)
        if parsed.path.startswith("/v1/customers/"):
            cid = parsed.path.rsplit("/", 1)[-1]
            cust = self.customers.get(cid)
            if not cust:
                return 404, b""
            return 200, json.dumps(cust).encode()
        qs = urllib.parse.parse_qs(parsed.query)
        status = (qs.get("status") or [""])[0]
        if status == "complete":
            rows = list(self.complete)
        elif status == "open":
            rows = list(self.open_sessions)
        else:
            rows = []
        return 200, json.dumps({"data": rows, "has_more": False}).encode()

    def post(self, url, secret, body):
        text = body.decode("utf-8")
        if SECRET in url or SECRET in text or secret != SECRET:
            raise AssertionError("secret leaked into a Stripe request")
        self.posts.append(text)
        fields = urllib.parse.parse_qs(text)
        session = {
            "id": "cs_live_newupgrade1",
            "url": "https://checkout.stripe.com/c/pay/cs_live_newupgrade1",
            "livemode": True,
            "status": "open",
            "payment_status": "unpaid",
            "mode": "payment",
            "customer_email": fields["customer_email"][0],
            "expires_at": int(time.time()) + 3600,
            "created": int(time.time()),
            "metadata": {
                "prior_session_id": fields["metadata[prior_session_id]"][0],
                "prior_price": fields["metadata[prior_price]"][0],
            },
            "line_items": {
                "object": "list",
                "has_more": False,
                "data": [{
                    "price": {"id": fields["line_items[0][price]"][0]},
                    "quantity": 1,
                }],
            },
        }
        self.open_sessions.append(session)
        return 200, json.dumps(session).encode()


class UpgradeLookupTests(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()
        self.box = _StripeBox()
        self._saved_get = delivery._http_get
        self._saved_post = delivery._http_post
        self._env = {
            "STRIPE_SECRET_KEY": os.environ.get("STRIPE_SECRET_KEY"),
            "STRIPE_PRICE_ID_29": os.environ.get("STRIPE_PRICE_ID_29"),
            "STRIPE_PRICE_ID_49": os.environ.get("STRIPE_PRICE_ID_49"),
            "STRIPE_PRICE_ID_99": os.environ.get("STRIPE_PRICE_ID_99"),
            "STRIPE_PRICE_ID_UPGRADE_50": os.environ.get("STRIPE_PRICE_ID_UPGRADE_50"),
            "STRIPE_PRICE_ID_UPGRADE_70": os.environ.get("STRIPE_PRICE_ID_UPGRADE_70"),
        }
        os.environ["STRIPE_SECRET_KEY"] = SECRET
        os.environ["STRIPE_PRICE_ID_29"] = PRICE_29
        os.environ["STRIPE_PRICE_ID_49"] = PRICE_49
        os.environ["STRIPE_PRICE_ID_99"] = PRICE_99
        os.environ["STRIPE_PRICE_ID_UPGRADE_50"] = PRICE_50
        os.environ["STRIPE_PRICE_ID_UPGRADE_70"] = PRICE_70
        delivery._http_get = self.box.get
        delivery._http_post = self.box.post
        site._RL.pop("upgrade", None)
        site._RL.pop("upgrade-email", None)

    def tearDown(self):
        delivery._http_get = self._saved_get
        delivery._http_post = self._saved_post
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        site._RL.pop("upgrade", None)
        site._RL.pop("upgrade-email", None)

    def _token(self):
        html = self.client.get("/starter-prompts").get_data(as_text=True)
        match = re.search(r'name="csrf" value="([^"]+)"', html)
        self.assertIsNotNone(match)
        self.assertNotIn("__UPGRADE_CSRF__", html)
        self.assertNotIn("__UPGRADE_NOTICE__", html)
        return match.group(1)

    def _post(self, email, token=None):
        if token is None:
            token = self._token()
        return self.client.post(
            "/starter-prompts/upgrade",
            data={"csrf": token, "email": email},
        )

    def _page_after(self, res):
        self.assertEqual(res.status_code, 303)
        self.assertNotIn(SECRET, res.headers.get("Location", ""))
        page = self.client.get("/starter-prompts")
        return page.get_data(as_text=True)

    def _fields(self):
        self.assertEqual(len(self.box.posts), 1)
        parsed = urllib.parse.parse_qs(self.box.posts[0], keep_blank_values=True)
        return {key: values[0] for key, values in parsed.items()}

    def test_paid_29_opens_the_70_checkout(self):
        self.box.complete = [
            _paid("cs_live_prior29aaaa", PRICE_29, email="Buyer@Example.com", created=20),
            _paid("cs_live_otherperson1", PRICE_29, email="other@example.com"),
            _paid("cs_live_setupcall01", "price_149_setup_call", email="buyer@example.com"),
        ]
        res = self._post("  buyer@example.com  ")
        self.assertEqual(res.status_code, 303)
        self.assertEqual(
            res.headers["Location"],
            "https://checkout.stripe.com/c/pay/cs_live_newupgrade1",
        )
        self.assertNotIn("cs_live_prior29aaaa", res.headers["Location"])
        self.assertNotIn("cs_live_otherperson1", res.get_data(as_text=True))
        fields = self._fields()
        self.assertEqual(fields["mode"], "payment")
        self.assertEqual(fields["customer_email"], "buyer@example.com")
        self.assertEqual(fields["line_items[0][price]"], PRICE_70)
        self.assertEqual(fields["line_items[0][quantity]"], "1")
        self.assertEqual(fields["automatic_tax[enabled]"], "true")
        self.assertEqual(fields["automatic_tax[liability][type]"], "self")
        self.assertEqual(fields["metadata[prior_session_id]"], "cs_live_prior29aaaa")
        self.assertEqual(fields["metadata[prior_price]"], "29")
        self.assertEqual(fields["success_url"], delivery.SUCCESS_URL)
        self.assertEqual(fields["cancel_url"], delivery.CANCEL_URL)
        self.assertNotIn("payment_method_types", self.box.posts[0])
        self.assertNotIn("buy.stripe.com", self.box.posts[0])
        self.assertNotIn(SECRET, self.box.posts[0])
        for url in self.box.gets:
            self.assertNotIn(SECRET, url)

    def test_paid_49_with_two_or_three_dropdowns_still_charges_50(self):
        two = _paid("cs_live_prior49two1", PRICE_49, email="buyer@example.com", created=10)
        two["custom_fields"] = [
            {"key": "firstpack", "type": "dropdown", "dropdown": {"value": "gmail"}},
            {"key": "secondpack", "type": "dropdown", "dropdown": {"value": "linkedin"}},
        ]
        three = _paid("cs_live_prior49three", PRICE_49, email="buyer@example.com", created=30)
        three["custom_fields"] = [
            {"key": "firstpack", "type": "dropdown", "dropdown": {"value": "gmail"}},
            {"key": "secondpack", "type": "dropdown", "dropdown": {"value": "linkedin"}},
            {"key": "thirdpack", "type": "dropdown", "dropdown": {"value": "meta"}},
        ]
        self.box.complete = [two]
        self._post("buyer@example.com")
        fields = self._fields()
        self.assertEqual(fields["line_items[0][price]"], PRICE_50)
        self.assertEqual(fields["line_items[0][quantity]"], "1")
        self.assertEqual(fields["metadata[prior_price]"], "49")
        self.assertEqual(fields["metadata[prior_session_id]"], "cs_live_prior49two1")
        self.box.posts = []
        self.box.open_sessions = []
        self.box.complete = [three]
        self._post("buyer@example.com")
        fields = self._fields()
        self.assertEqual(fields["line_items[0][price]"], PRICE_50)
        self.assertEqual(fields["metadata[prior_session_id]"], "cs_live_prior49three")
        self.box.posts = []
        self.box.open_sessions = []
        self.box.complete = [two, three]
        self._post("buyer@example.com")
        self.assertEqual(len(self.box.posts), 1)
        fields = self._fields()
        self.assertEqual(fields["line_items[0][price]"], PRICE_50)
        self.assertEqual(fields["metadata[prior_session_id]"], "cs_live_prior49three")

    def test_paid_49_opens_the_50_checkout(self):
        self.box.complete = [_paid("cs_live_prior49aaaa", PRICE_49, customer_email="buyer@example.com")]
        res = self._post("buyer@example.com")
        self.assertEqual(res.headers["Location"], "https://checkout.stripe.com/c/pay/cs_live_newupgrade1")
        fields = self._fields()
        self.assertEqual(fields["line_items[0][price]"], PRICE_50)
        self.assertEqual(fields["metadata[prior_price]"], "49")
        self.assertEqual(fields["metadata[prior_session_id]"], "cs_live_prior49aaaa")

    def test_both_29_and_49_charge_50_only(self):
        self.box.complete = [
            _paid("cs_live_prior29aaaa", PRICE_29, email="buyer@example.com", created=10),
            _paid("cs_live_prior49old1", PRICE_49, email="buyer@example.com", created=20),
            _paid("cs_live_prior49new1", PRICE_49, email="buyer@example.com", created=40),
        ]
        res = self._post("buyer@example.com")
        self.assertEqual(len(self.box.posts), 1)
        fields = self._fields()
        self.assertEqual(fields["line_items[0][price]"], PRICE_50)
        self.assertEqual(fields["metadata[prior_session_id]"], "cs_live_prior49new1")
        self.assertNotEqual(fields["metadata[prior_session_id]"], "cs_live_prior29aaaa")
        self.assertNotIn("cs_live_prior29aaaa", res.headers["Location"])

    def test_existing_99_or_upgrade_does_not_open_checkout(self):
        for price, session_id in (
            (PRICE_99, "cs_live_prior99aaaa"),
            (PRICE_50, "cs_live_prior50aaaa"),
            (PRICE_70, "cs_live_prior70aaaa"),
        ):
            self.box.posts = []
            self.box.complete = [
                _paid(session_id, price, email="buyer@example.com"),
                _paid("cs_live_prior29aaaa", PRICE_29, email="buyer@example.com"),
            ]
            res = self._post("buyer@example.com")
            self.assertEqual(self.box.posts, [])
            page = self._page_after(res)
            self.assertIn(delivery.MSG_UPGRADE_OWNED, page)
            self.assertNotIn(session_id, page)
            self.assertNotIn("cs_live_prior29aaaa", page)
            self.assertNotIn(SECRET, page)

    def test_customer_email_and_customer_object_match_without_a_partial(self):
        self.box.complete = [_paid(
            "cs_live_mailonly0001",
            PRICE_29,
            customer_email="buyer@example.com",
        )]
        self._post("buyer@example.com")
        self.assertEqual(self._fields()["line_items[0][price]"], PRICE_70)
        self.box.posts = []
        self.box.complete = [_paid(
            "cs_live_customerobj1",
            PRICE_49,
            customer={"id": "cus_buyer12345", "email": "Buyer@Example.com", "name": "Buyer Example"},
        )]
        self._post("buyer@example.com")
        self.assertEqual(self._fields()["line_items[0][price]"], PRICE_50)
        self.box.posts = []
        self.box.complete = [_paid(
            "cs_live_customerid01",
            PRICE_29,
            customer="cus_buyer12345",
        )]
        self.box.customers["cus_buyer12345"] = {"id": "cus_buyer12345", "email": "Buyer@Example.com"}
        self._post("buyer@example.com")
        self.assertEqual(self._fields()["metadata[prior_session_id]"], "cs_live_customerid01")
        self.assertTrue(any("/v1/customers/cus_buyer12345" in url for url in self.box.gets))

    def test_name_partial_other_price_and_unpaid_do_not_match(self):
        self.box.complete = [
            _paid("cs_live_nameonly0001", PRICE_29, email="other@example.com"),
            _paid("cs_live_partial00001", PRICE_29, email="buyer@example.com.extra"),
            _paid("cs_live_shorter00001", PRICE_49, email="buyer@example.co"),
            _paid("cs_live_twoprices001", PRICE_29, email="buyer@example.com", extra_prices=(PRICE_49,)),
            _paid("cs_live_unpaid000001", PRICE_29, email="buyer@example.com", payment_status="unpaid"),
            _paid("cs_live_testmode0001", PRICE_49, email="buyer@example.com", livemode=False),
            _paid("cs_live_documented01", DOCUMENTED_29, email="buyer@example.com"),
            _paid("cs_live_setupcall01", "price_149_setup_call", email="buyer@example.com"),
        ]
        self.box.complete[0]["customer_details"]["name"] = "buyer@example.com"
        res = self._post("buyer@example.com")
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn(delivery.MSG_UPGRADE_NONE, page)
        self.assertNotIn("cs_live_", page)
        self.assertNotIn("other@example.com", page)

    def test_repeat_submit_reuses_the_open_checkout(self):
        self.box.complete = [_paid("cs_live_prior29aaaa", PRICE_29, email="buyer@example.com")]
        token = self._token()
        first = self._post("buyer@example.com", token=token)
        second = self._post("buyer@example.com", token=token)
        self.assertEqual(len(self.box.posts), 1)
        self.assertEqual(first.headers["Location"], second.headers["Location"])

    def test_open_70_session_is_not_reused_for_a_50_upgrade(self):
        self.box.complete = [
            _paid("cs_live_prior29aaaa", PRICE_29, email="buyer@example.com", created=10),
            _paid("cs_live_prior49aaaa", PRICE_49, email="buyer@example.com", created=20),
        ]
        self.box.open_sessions = [{
            "id": "cs_live_open70aaaaaa",
            "url": "https://checkout.stripe.com/c/pay/cs_live_open70aaaaaa",
            "livemode": True,
            "status": "open",
            "payment_status": "unpaid",
            "mode": "payment",
            "customer_email": "buyer@example.com",
            "expires_at": int(time.time()) + 3600,
            "created": 10,
            "metadata": {"prior_session_id": "cs_live_prior29aaaa", "prior_price": "29"},
            "line_items": {"has_more": False, "data": [{"price": {"id": PRICE_70}, "quantity": 1}]},
        }]
        self._post("buyer@example.com")
        fields = self._fields()
        self.assertEqual(fields["line_items[0][price]"], PRICE_50)
        self.assertEqual(fields["metadata[prior_session_id]"], "cs_live_prior49aaaa")

    def test_missing_csrf_or_bad_email_does_not_call_stripe(self):
        res = self.client.post(
            "/starter-prompts/upgrade",
            data={"csrf": "not-the-token", "email": "buyer@example.com"},
        )
        self.assertEqual(self.box.gets, [])
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn("Your session expired. Please refresh the page and try again.", page)
        token = self._token()
        self.box.gets.clear()
        res = self._post("not-an-email", token=token)
        self.assertEqual(self.box.gets, [])
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn(delivery.MSG_UPGRADE_EMAIL, page)

    def test_rate_limit_stops_email_grinding(self):
        token = self._token()
        for _n in range(5):
            res = self._post("buyer@example.com", token=token)
            self.assertEqual(res.status_code, 303)
        self.box.gets.clear()
        res = self._post("buyer@example.com", token=token)
        self.assertEqual(self.box.gets, [])
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn("Please try again in a few minutes.", page)

    def test_stripe_error_does_not_open_checkout(self):
        self.box.fail = True
        self.box.complete = [_paid("cs_live_prior29aaaa", PRICE_29, email="buyer@example.com")]
        res = self._post("buyer@example.com")
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn(delivery.MSG_UPGRADE_RETRY, page)
        self.assertNotIn(SECRET, page)

    def test_too_many_pages_does_not_open_checkout(self):
        self.box.always_more = True
        self.box.complete = [_paid("cs_live_prior29aaaa", PRICE_29, email="buyer@example.com")]
        res = self._post("buyer@example.com")
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn(delivery.MSG_UPGRADE_RETRY, page)

    def test_unset_or_colliding_upgrade_prices_do_not_open_checkout(self):
        self.box.complete = [
            _paid("cs_live_prior49aaaa", PRICE_49, email="buyer@example.com"),
            _paid("cs_live_prior99aaaa", PRICE_99, email="buyer@example.com"),
        ]
        os.environ.pop("STRIPE_PRICE_ID_UPGRADE_50", None)
        res = self._post("buyer@example.com")
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn(delivery.MSG_UPGRADE_OWNED, page)
        self.box.complete = [_paid("cs_live_prior49aaaa", PRICE_49, email="buyer@example.com")]
        res = self._post("buyer@example.com")
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn(delivery.MSG_UPGRADE_UNAVAILABLE, page)
        os.environ["STRIPE_PRICE_ID_UPGRADE_50"] = PRICE_50
        os.environ["STRIPE_PRICE_ID_UPGRADE_70"] = PRICE_99
        res = self._post("buyer@example.com")
        self.assertEqual(self.box.posts, [])
        page = self._page_after(res)
        self.assertIn(delivery.MSG_UPGRADE_UNAVAILABLE, page)

    def test_upgrade_block_follows_the_149_line_and_keeps_the_payment_links(self):
        html = self.client.get("/starter-prompts").get_data(as_text=True)
        packs = html.split('id="sp-prompt-packs"', 1)[1].split('id="sp-cta"', 1)[0]
        self.assertEqual(html.count('data-live-check="agent-upgrade-2026-11-29"'), 1)
        self.assertEqual(html.count("<ul class=\"pack-list\">"), 1)
        self.assertEqual(html.count('id="sp-free-starter"'), 1)
        self.assertIn(">Get the free starter pack</a>", packs)
        self.assertIn('href="/downloads/free-gmail-starter.md"', packs)
        self.assertNotIn("No download file yet.", packs)
        self.assertEqual(html.count('data-live-check="free-gmail-starter-download-2026-11-29"'), 1)
        self.assertLess(packs.index("Starter pack, free"), packs.index("One agent, $29"))
        self.assertLess(packs.index('id="sp-free-starter"'), packs.index("One agent, $29"))
        self.assertLess(packs.index("One agent, $29"), packs.index("Any three, $49"))
        self.assertLess(packs.index("Any three, $49"), packs.index("All ten, $99"))
        self.assertLess(packs.index('id="sp-free-starter"'), packs.index('id="agent-upgrade"'))
        self.assertLess(html.index("One agent, $29"), html.index('id="business"'))
        self.assertLess(html.index("Any three, $49"), html.index('id="channel"'))
        self.assertLess(html.index("All ten, $99"), html.index('id="cheaper"'))
        self.assertLess(html.index('id="sp-free-starter"'), html.index('id="agent-upgrade"'))
        self.assertNotIn('id="sp-prompt-builder"', html)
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
        self.assertLess(
            packs.index('<ul class="pack-list">'),
            packs.index('href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802"'),
        )
        quiet = packs.split('class="pack-quiet"', 1)[1]
        self.assertLess(quiet.index("Pay $149 and get started"), quiet.index('id="agent-upgrade"'))
        upgrade = packs.split('id="agent-upgrade"', 1)[1]
        self.assertIn(
            "Already paid for one or any three? Enter the email from that checkout to upgrade to all ten.",
            upgrade,
        )
        self.assertIn("This is not the $149 setup call.", upgrade)
        self.assertIn(">Check for an upgrade</button>", upgrade)
        self.assertIn("Email from that checkout", upgrade)
        self.assertNotIn("buy.stripe.com", upgrade)
        self.assertNotIn("Prompt Pack", upgrade)
        self.assertNotIn("$50", upgrade)
        self.assertNotIn("$70", upgrade)
        self.assertNotIn("$159", upgrade)
        self.assertNotIn("\u2014", upgrade)
        self.assertNotIn("\u2013", upgrade)
        nav = html.split("<nav", 1)[1].split("</nav>", 1)[0]
        self.assertIn('href="#sp-packs-bundle-title">Get all ten, $99</a>', nav)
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
        self.assertEqual(html.count('href="https://buy.stripe.com/cNi5kEb5936G0A41DH6g804"'), 2)
        self.assertEqual(html.count('href="https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803"'), 1)
        self.assertEqual(html.count('href="https://buy.stripe.com/9B65kE6OT4aK5Uo0zD6g802"'), 2)
        self.assertEqual(html.count('href="https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"'), 2)
