"""Deliver paid prompt packs after Stripe Checkout.

Payment Links should send the buyer here with ?session_id={CHECKOUT_SESSION_ID}.

The match uses STRIPE_PRICE_ID_29, STRIPE_PRICE_ID_49, and STRIPE_PRICE_ID_99.
The ids below are the expected live values, written here so a person can set
those env vars. They are not a second way in. A session whose Price id is
only in this comment does not unlock a file when the env vars are set to
something else. STRIPE_PRICE_ID_29 may be unset. When it is unset, the $49
and $99 checkouts still deliver, and a $29 session does not unlock a file.

  $29  STRIPE_PRICE_ID_29  price_1UhHYTKAWBo2NxJs4a9Ot12U
       One catalog file, chosen on the checkout dropdown.
  $49  STRIPE_PRICE_ID_49  price_1UhCaWKAWBo2NxJswMYfPMut
       New checkouts are any three. A paid session with only the two
       dropdowns still delivers those two.
  $99  STRIPE_PRICE_ID_99  price_1UhCaXKAWBo2NxJsoA7pmxWu
       Zip of all ten packs in prompt_pack_draft_files/.
  The $149 setup-call Price is a different id and must never deliver a pack.

$29 Payment Link custom field. Required dropdown. Stripe option values must
be alphanumeric, so the value is the token below and the label shown to the
buyer is that file's H1.

  key agent
  label Which agent

Allowed values are the same tokens as the $49 dropdowns, mapped to the same
files. Do not change the firstpack or secondpack keys.

$49 Payment Link custom fields. New checkouts have three required dropdowns.
A paid session with only the two dropdowns still delivers those two. Stripe
option values must be alphanumeric, so the value is the token below and the
label shown to the buyer is that file's H1. Product name is Any three AI
agents. Checkout note: Pick three different agents above. You run them in
your own AI account. This is not the $149 setup call.

  key firstpack
  label First agent
  key secondpack
  label Second agent
  key thirdpack
  label Third agent

Allowed values, exactly, for the $29 dropdown and the $49 dropdowns. The
label is the short name. The value stays the token. Do not change the keys.

  value gmail           label Gmail Manager
  value linkedin        label LinkedIn Manager
  value tiktok          label TikTok Manager
  value meta            label Meta Manager
  value youtube         label YouTube Manager
  value skool           label Skool Manager
  value gpt             label Graphics Manager (GPT Manager)
  value stripe          label Stripe Manager
  value gohighlevel     label GoHighLevel Manager
  value googlebusiness  label Google Business Manager
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from html import escape

import prompt_pack_drafts as drafts

# Not a Payment Link URL. The redirect query uses this name.
SESSION_PARAM = "session_id"

ONE_PACK_KEY = "agent"
ONE_PACK_LABEL = "Which agent"
FIRST_PACK_KEY = "firstpack"
FIRST_PACK_LABEL = "First agent"
SECOND_PACK_KEY = "secondpack"
SECOND_PACK_LABEL = "Second agent"
THIRD_PACK_KEY = "thirdpack"
THIRD_PACK_LABEL = "Third agent"

# Stripe dropdown values are alphanumeric. The label the buyer sees is the H1.
# Order matches prompt_pack_draft_files catalog order.
PACK_VALUE_TO_FILE = (
    ("gmail", "gmail-manager-pack.md"),
    ("linkedin", "linkedin-manager-pack.md"),
    ("tiktok", "tiktok-manager-pack.md"),
    ("meta", "meta-manager-pack.md"),
    ("youtube", "youtube-manager-pack.md"),
    ("skool", "skool-manager-pack.md"),
    ("gpt", "gpt-manager-pack.md"),
    ("stripe", "stripe-manager-pack.md"),
    ("gohighlevel", "gohighlevel-manager-pack.md"),
    ("googlebusiness", "google-business-manager-pack.md"),
)

ZIP_ONE = "macrandle-acres-one-agent.zip"
ZIP_TWO = "macrandle-acres-any-two.zip"
ZIP_THREE = "macrandle-acres-any-three.zip"
ZIP_ALL = "macrandle-acres-ready-to-run-ai-agents.zip"

MSG_NOT_CONFIGURED = "Delivery is not configured."
MSG_NEED_SESSION = "Open this page from the link you get after you pay."
MSG_NOT_CONFIRMED = "We could not confirm this checkout."
MSG_NOT_PAID = "This checkout is not paid, so no file is available."
MSG_NOT_A_PACK = "This payment is not a Ready-to-Run AI Agents purchase, so no file is available."
MSG_NEED_ONE = "We will confirm which one you chose. No file is attached on this page."
MSG_NEED_TWO = "We will confirm which two you chose. No file is attached on this page."
MSG_NEED_THREE = "We will confirm which three you chose. No file is attached on this page."

_LIVE_SECRET = re.compile(r"^(sk|rk)_live_[A-Za-z0-9]+$")
_LIVE_SESSION = re.compile(r"^cs_live_[A-Za-z0-9]+$")


class StripeLookupError(Exception):
    """Checkout Session could not be read. The message never includes the secret."""


class Delivery(object):
    def __init__(self, kind, message="", body=b"", filename=""):
        self.kind = kind
        self.message = message
        self.body = body
        self.filename = filename


def _error(message):
    return Delivery("error", message=message)


def _live_secret(secret):
    return isinstance(secret, str) and _LIVE_SECRET.match(secret) is not None


def _live_session_id(session_id):
    return isinstance(session_id, str) and _LIVE_SESSION.match(session_id) is not None


def _env(name):
    return (os.environ.get(name) or "").strip()


def price_ids_of(session):
    items = session.get("line_items") if isinstance(session, dict) else None
    data = items.get("data") if isinstance(items, dict) else None
    if not isinstance(data, list):
        return []
    found = []
    for item in data:
        if not isinstance(item, dict):
            continue
        price = item.get("price")
        if isinstance(price, str) and price:
            found.append(price)
        elif isinstance(price, dict) and price.get("id"):
            found.append(str(price["id"]))
    return found


def _http_get(url, secret):
    """GET Stripe. The secret stays in the Authorization header, never the URL."""
    if not _live_secret(secret):
        return 0, b""
    req = urllib.request.Request(url, method="GET")
    req.add_header("Authorization", "Bearer " + secret)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        try:
            exc.read()
        except Exception:
            pass
        return exc.code, b""
    except urllib.error.URLError:
        return 0, b""


def _decode_json(body):
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeError, AttributeError):
        raise StripeLookupError("bad json")
    if not isinstance(data, dict):
        raise StripeLookupError("bad payload")
    return data


def fetch_checkout_session(session_id, secret):
    """Retrieve a live Checkout Session, including its line items."""
    if not _live_session_id(session_id) or not _live_secret(secret):
        raise StripeLookupError("invalid session")
    quoted = urllib.parse.quote(session_id, safe="")
    url = "https://api.stripe.com/v1/checkout/sessions/%s?%s" % (
        quoted,
        urllib.parse.urlencode([("expand[]", "line_items")]),
    )
    status, body = _http_get(url, secret)
    if status != 200 or not body:
        raise StripeLookupError("stripe status %s" % status)
    data = _decode_json(body)
    if not price_ids_of(data):
        line_url = "https://api.stripe.com/v1/checkout/sessions/%s/line_items?limit=20" % quoted
        status, body = _http_get(line_url, secret)
        if status == 200 and body:
            try:
                lines = _decode_json(body)
            except StripeLookupError:
                lines = None
            if isinstance(lines, dict):
                data["line_items"] = lines
    return data


def _one_dropdown(session, key):
    """The single dropdown value for key, or None when it is missing or repeated."""
    fields = session.get("custom_fields") if isinstance(session, dict) else None
    if not isinstance(fields, list):
        return None
    found = []
    for field in fields:
        if not isinstance(field, dict) or field.get("key") != key:
            continue
        dropdown = field.get("dropdown")
        value = dropdown.get("value") if isinstance(dropdown, dict) else None
        if isinstance(value, str):
            found.append(value.strip())
        else:
            found.append(None)
    if len(found) != 1 or not found[0]:
        return None
    return found[0]


def pack_value_map():
    return {value: filename for value, filename in PACK_VALUE_TO_FILE}


def _custom_field_present(session, key):
    """True when a custom field with this key is on the session at all."""
    fields = session.get("custom_fields") if isinstance(session, dict) else None
    if not isinstance(fields, list):
        return False
    return any(isinstance(field, dict) and field.get("key") == key for field in fields)


def chosen_filenames(session):
    """Two distinct catalog files, or None when the choice is not exact."""
    mapping = pack_value_map()
    first = mapping.get(_one_dropdown(session, FIRST_PACK_KEY) or "")
    second = mapping.get(_one_dropdown(session, SECOND_PACK_KEY) or "")
    if not first or not second or first == second:
        return None
    picked = {first, second}
    return tuple(name for name in drafts.FILES if name in picked)


def chosen_three_filenames(session):
    """Three distinct catalog files, or None when the choice is not exact."""
    mapping = pack_value_map()
    first = mapping.get(_one_dropdown(session, FIRST_PACK_KEY) or "")
    second = mapping.get(_one_dropdown(session, SECOND_PACK_KEY) or "")
    third = mapping.get(_one_dropdown(session, THIRD_PACK_KEY) or "")
    if not first or not second or not third:
        return None
    picked = {first, second, third}
    if len(picked) != 3:
        return None
    names = tuple(name for name in drafts.FILES if name in picked)
    if len(names) != 3:
        return None
    return names


def chosen_one_filename(session):
    """One catalog file from the agent dropdown, or None when it is not exact."""
    name = pack_value_map().get(_one_dropdown(session, ONE_PACK_KEY) or "")
    if not name:
        return None
    picked = tuple(item for item in drafts.FILES if item == name)
    if len(picked) != 1:
        return None
    return picked[0]


def fulfill(session_id):
    """Return a zip delivery, or an error that includes no pack file."""
    secret = _env("STRIPE_SECRET_KEY")
    price_49 = _env("STRIPE_PRICE_ID_49")
    price_99 = _env("STRIPE_PRICE_ID_99")
    price_29 = _env("STRIPE_PRICE_ID_29")
    known = [price_49, price_99]
    if price_29:
        known.append(price_29)
    if not _live_secret(secret) or not price_49 or not price_99 or len(set(known)) != len(known):
        return _error(MSG_NOT_CONFIGURED)
    session_id = (session_id or "").strip()
    if not session_id:
        return _error(MSG_NEED_SESSION)
    if not _live_session_id(session_id):
        return _error(MSG_NOT_CONFIRMED)
    try:
        session = fetch_checkout_session(session_id, secret)
    except StripeLookupError:
        return _error(MSG_NOT_CONFIRMED)
    if not isinstance(session, dict) or session.get("livemode") is not True:
        return _error(MSG_NOT_CONFIRMED)
    if session.get("payment_status") != "paid":
        return _error(MSG_NOT_PAID)
    prices = set(price_ids_of(session))
    pack_prices = {price for price in prices if price in known}
    if prices != pack_prices or len(pack_prices) != 1:
        return _error(MSG_NOT_A_PACK)
    if price_99 in pack_prices:
        return Delivery("zip", body=drafts.zip_bytes(drafts.FILES), filename=ZIP_ALL)
    if price_29 and price_29 in pack_prices:
        name = chosen_one_filename(session)
        if not name:
            return _error(MSG_NEED_ONE)
        return Delivery("zip", body=drafts.zip_bytes((name,)), filename=ZIP_ONE)
    if _custom_field_present(session, THIRD_PACK_KEY):
        names = chosen_three_filenames(session)
        if not names or len(names) != 3:
            return _error(MSG_NEED_THREE)
        return Delivery("zip", body=drafts.zip_bytes(names), filename=ZIP_THREE)
    names = chosen_filenames(session)
    if not names or len(names) != 2:
        return _error(MSG_NEED_TWO)
    return Delivery("zip", body=drafts.zip_bytes(names), filename=ZIP_TWO)


def error_page(message):
    safe = escape(message or MSG_NOT_CONFIRMED, quote=True)
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ready-to-Run AI Agents | Lucid Marketing, by MacRandle Acres</title>
<meta name="robots" content="noindex">
<meta name="description" content="Ready-to-Run AI Agents after checkout.">
<link rel="icon" href="/favicon.ico">
<style>
body{font-family:Inter,system-ui,sans-serif;background:#F8F7F3;color:#2D2D2D;margin:0;min-height:100vh;display:grid;place-items:center;text-align:center;padding:28px}
main{max-width:560px;background:#fff;border:1px solid rgba(35,79,61,.12);border-radius:22px;padding:36px 28px}
h1{color:#234F3D;font-size:32px;margin:0 0 12px;font-weight:600}
p{color:#5c635e;font-size:17px;line-height:1.6}
a{color:#a97f2a;font-weight:700}
</style>
</head>
<body>
<main data-live-check="sp-pack-paid-download">
<h1>Ready-to-Run AI Agents</h1>
<p>%s</p>
<p><a href="/">Back to MacRandle Acres</a></p>
</main>
</body>
</html>
""" % safe
