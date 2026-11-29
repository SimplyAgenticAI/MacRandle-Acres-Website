"""Paid prompt pack delivery after Stripe Checkout."""
import io
import json
import os
import re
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
SESSION = "cs_live_unittestsession1"
# Documented live Price ids. They must not unlock a file unless the env var matches.
DOCUMENTED_29 = "price_1UhHYTKAWBo2NxJs4a9Ot12U"
DOCUMENTED_49 = "price_1UhCaWKAWBo2NxJswMYfPMut"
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
        }
        os.environ["STRIPE_SECRET_KEY"] = SECRET
        os.environ["STRIPE_PRICE_ID_49"] = PRICE_49
        os.environ["STRIPE_PRICE_ID_99"] = PRICE_99
        os.environ.pop("STRIPE_PRICE_ID_29", None)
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
        self.assertEqual(html.count(pay_29), 1)
        self.assertEqual(html.count('data-live-check="agent-one-29-2026-11-29"'), 1)
        self.assertEqual(html.count('data-live-check="sp-pack-checkout-linked"'), 1)
        self.assertNotIn("disabled", packs)
        self.assertEqual(html.count('data-live-check="sp-prompt-packs-two-of-ten"'), 1)
        pay_149 = "https://buy.stripe.com/cNicN6c9d7mWfuY8256g801"
        self.assertNotIn(pay_149, packs.split(">Ready-to-Run AI Agents</a>", 1)[0])
        self.assertIn(pay_149, packs.split(">Ready-to-Run AI Agents</a>", 1)[1])
        self.assertNotIn("9B65kE6OT4aK5Uo0zD6g802", packs.split(">Ready-to-Run AI Agents</a>", 1)[1].split("Get any three", 1)[0])
        self.assertIn('href="https://buy.stripe.com/fZu28s1uz0Yy3Mgaad6g803" target="_blank" rel="noopener">Get any three</a>', packs)
        self.assertIn('id="sp-packs-each-title">Any three, $49</h2>', packs)
        self.assertNotIn("Any two", packs)
        self.assertNotIn("Get any two", packs)
        self.assertIn("On this page. No download file yet.", packs)
        self.assertNotIn(".md", packs)
        hrefs = re.findall(r'href="(https://buy\.stripe\.com/[^"]+)"', html)
        self.assertEqual(hrefs.count(pay_149), 2)
        self.assertEqual(html.count('href="%s"' % pay_149), 2)
        nav = html.split("<nav", 1)[1].split("</nav>", 1)[0]
        cta = html.split('id="sp-cta"', 1)[1].split("</section>", 1)[0]
        self.assertEqual(nav.count(pay_149), 0)
        self.assertIn('href="#sp-packs-bundle-title">Ready-to-Run AI Agents</a>', nav)
        self.assertNotIn("9B65kE6OT4aK5Uo0zD6g802", nav)
        self.assertNotIn(pay_29, nav)
        self.assertEqual(cta.count(pay_149), 1)
        self.assertNotIn("9B65kE6OT4aK5Uo0zD6g802", cta)
        self.assertNotIn("fZu28s1uz0Yy3Mgaad6g803", cta)
        self.assertNotIn(pay_29, cta)
        thanks = self.client.get("/thank-you").get_data(as_text=True)
        self.assertIn("Payment received", thanks)
        self.assertNotIn("prompt-packs/download", thanks)
        self.assertNotIn("You are my Gmail Manager", thanks)
