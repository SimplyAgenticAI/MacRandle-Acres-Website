"""Deliver paid prompt packs after Stripe Checkout.

Payment Links should send the buyer here with ?session_id={CHECKOUT_SESSION_ID}.

The match uses STRIPE_PRICE_ID_29, STRIPE_PRICE_ID_49, STRIPE_PRICE_ID_99,
STRIPE_PRICE_ID_UPGRADE_50, and STRIPE_PRICE_ID_UPGRADE_70. The ids below
are the expected live values, written here so a person can set those env
vars. They are not a second way in. A session whose Price id is only in
this comment does not unlock a file when the env vars are set to something
else. STRIPE_PRICE_ID_29 may be unset. When it is unset, the $49 and $99
checkouts still deliver, and a $29 session does not unlock a file.

  $29  STRIPE_PRICE_ID_29  price_1UhHYTKAWBo2NxJs4a9Ot12U
       One catalog file, chosen on the checkout dropdown.
  $49  STRIPE_PRICE_ID_49  price_1UhCaWKAWBo2NxJswMYfPMut
       New checkouts are any three. A paid session with only the two
       dropdowns still delivers those two.
  $99  STRIPE_PRICE_ID_99  price_1UhCaXKAWBo2NxJsoA7pmxWu
       Zip of all ten packs in prompt_pack_draft_files/.
  $70 from a paid $29  STRIPE_PRICE_ID_UPGRADE_70  price_1UhHiDKAWBo2NxJs5VDuHqu6
       Same all-ten zip as $99, only after a paid $29 checkout for the same email.
  $50 from a paid $49  STRIPE_PRICE_ID_UPGRADE_50  price_1UhHiEKAWBo2NxJsvXCDwFKz
       Same all-ten zip as $99, only after a paid $49 checkout for the same email.
       A paid $49 qualifies with two dropdowns or three. The credit stays $50.
  The $50 and $70 prices have no Payment Link. A Checkout Session the site
  creates after a lookup is the only way to pay them. The ids above are not
  a second way in. STRIPE_PRICE_ID_UPGRADE_70 and STRIPE_PRICE_ID_UPGRADE_50
  may be unset. When either is unset, or when either collides with $29, $49,
  or $99, a $50 or $70 session does not unlock a file, and the $29, $49, and
  $99 checkouts still deliver.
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
import time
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

MSG_UPGRADE_EMAIL = "Please enter the email from that checkout."
MSG_UPGRADE_OWNED = (
    "You already have all ten. Open the download link from the receipt for that payment."
)
MSG_UPGRADE_NONE = "We could not find a paid checkout for that email."
MSG_UPGRADE_UNAVAILABLE = "Upgrade checkout is not available right now."
MSG_UPGRADE_RETRY = "We could not confirm that checkout. Please try again."

# Checkout replaces this token. It must stay unescaped in the success URL.
SUCCESS_URL = (
    "https://www.macrandleacres.com/prompt-packs/download?session_id={CHECKOUT_SESSION_ID}"
)
CANCEL_URL = "https://www.macrandleacres.com/starter-prompts#agent-upgrade"
_CHECKOUT_URL = "https://checkout.stripe.com/"

_LIVE_SECRET = re.compile(r"^(sk|rk)_live_[A-Za-z0-9]+$")
_LIVE_SESSION = re.compile(r"^cs_live_[A-Za-z0-9]+$")
_CUSTOMER = re.compile(r"^cus_[A-Za-z0-9]+$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_LIST_PAGES = 10


class StripeLookupError(Exception):
    """Checkout Session could not be read. The message never includes the secret."""


ITEM_ONE = "One Ready-to-Run AI agent"
ITEM_TWO = "Any two Ready-to-Run AI agents"
ITEM_THREE = "Any three Ready-to-Run AI agents"
ITEM_TEN = "All ten Ready-to-Run AI agents"
ITEM_SETUP = "AI agent setup or optimization call"
ITEM_CHECKOUT = "MacRandle Acres checkout"


class Delivery(object):
    def __init__(self, kind, message="", body=b"", filename="", purchase=None):
        self.kind = kind
        self.message = message
        self.body = body
        self.filename = filename
        self.purchase = purchase


def _error(message, purchase=None):
    return Delivery("error", message=message, purchase=purchase)


def _dollars(cents, fallback):
    """Whole dollars when the amount is exact, otherwise two decimal places."""
    if isinstance(cents, int) and not isinstance(cents, bool):
        amount = cents / 100.0
    else:
        amount = float(fallback)
    if amount == int(amount):
        return int(amount)
    return round(amount, 2)


def purchase_for_session(session, item_name, fallback):
    """GA4 purchase fields for a paid Checkout Session. No secrets."""
    if not isinstance(session, dict):
        return None
    currency = session.get("currency")
    if not isinstance(currency, str) or len(currency) != 3:
        currency = "usd"
    txn = session.get("id")
    if not isinstance(txn, str):
        txn = ""
    return {
        "transaction_id": txn,
        "item_name": item_name,
        "value": _dollars(session.get("amount_total"), fallback),
        "currency": currency.upper(),
    }


def describe_paid_checkout(session, price_29, price_49, price_99):
    """Name a paid session that returned to the site, including non-pack payments."""
    if not isinstance(session, dict) or session.get("payment_status") != "paid":
        return None
    prices = set(price_ids_of(session))
    if price_29 and prices == {price_29}:
        return purchase_for_session(session, ITEM_ONE, 29)
    if price_49 and prices == {price_49}:
        item = ITEM_THREE if _custom_field_present(session, THIRD_PACK_KEY) else ITEM_TWO
        return purchase_for_session(session, item, 49)
    if price_99 and prices == {price_99}:
        return purchase_for_session(session, ITEM_TEN, 99)
    amount = session.get("amount_total")
    if isinstance(amount, int) and not isinstance(amount, bool) and _dollars(amount, 0) == 149:
        return purchase_for_session(session, ITEM_SETUP, 149)
    if isinstance(amount, int) and not isinstance(amount, bool) and amount > 0:
        return purchase_for_session(session, ITEM_CHECKOUT, amount / 100.0)
    return None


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


def _http_post(url, secret, body):
    """POST Stripe. The secret stays in the Authorization header, never the URL or body."""
    if not _live_secret(secret):
        return 0, b""
    data = body if isinstance(body, bytes) else str(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Authorization", "Bearer " + secret)
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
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
        urllib.parse.urlencode([("expand[]", "line_items"), ("expand[]", "customer")]),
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


def normalize_email(value):
    """Trimmed, lowercased address, or empty when it is not a whole email."""
    if not isinstance(value, str):
        return ""
    email = value.strip().lower()
    if not email or len(email) > 160 or _EMAIL_RE.match(email) is None:
        return ""
    return email


def _add_email(found, value):
    email = normalize_email(value) if isinstance(value, str) else ""
    if email:
        found.add(email)


def _payload_emails(session):
    """Exact emails on a Checkout Session.

    Payment Link checkouts store the buyer address on customer_details.email.
    customer_email and customer are often null there. A session created by
    the API can set customer_email, and customer.email when a Customer
    exists. Match the whole address after trim and lowercasing. A name or
    a partial address does not count.
    """
    found = set()
    if not isinstance(session, dict):
        return found
    details = session.get("customer_details")
    if isinstance(details, dict):
        _add_email(found, details.get("email"))
    _add_email(found, session.get("customer_email"))
    customer = session.get("customer")
    if isinstance(customer, dict):
        _add_email(found, customer.get("email"))
    return found


def _line_price_set(session):
    """The set of Price ids, or None when a line is missing or the list is partial."""
    items = session.get("line_items") if isinstance(session, dict) else None
    if not isinstance(items, dict) or items.get("has_more"):
        return None
    data = items.get("data")
    if not isinstance(data, list) or not data:
        return None
    found = []
    for item in data:
        if not isinstance(item, dict):
            return None
        price = item.get("price")
        if isinstance(price, str) and price:
            found.append(price)
        elif isinstance(price, dict) and price.get("id"):
            found.append(str(price["id"]))
        else:
            return None
    return set(found)


class _Prices(object):
    def __init__(self):
        self.p29 = _env("STRIPE_PRICE_ID_29")
        self.p49 = _env("STRIPE_PRICE_ID_49")
        self.p99 = _env("STRIPE_PRICE_ID_99")
        self.p50 = _env("STRIPE_PRICE_ID_UPGRADE_50")
        self.p70 = _env("STRIPE_PRICE_ID_UPGRADE_70")

    def base_ok(self):
        if not self.p49 or not self.p99 or self.p49 == self.p99:
            return False
        if self.p29 and self.p29 in (self.p49, self.p99):
            return False
        return True

    def upgrades_ok(self):
        if not self.base_ok():
            return False
        if not self.p50 or not self.p70 or self.p50 == self.p70:
            return False
        base = {self.p49, self.p99}
        if self.p29:
            base.add(self.p29)
        if self.p50 in base or self.p70 in base:
            return False
        return True

    def agent_ids(self):
        ids = {self.p49, self.p99}
        if self.p29:
            ids.add(self.p29)
        if self.upgrades_ok():
            ids.add(self.p50)
            ids.add(self.p70)
        ids.discard("")
        return ids

    def tier_of(self, price):
        if price and price == self.p99:
            return "99"
        if self.upgrades_ok() and price == self.p50:
            return "50"
        if self.upgrades_ok() and price == self.p70:
            return "70"
        if price and price == self.p49:
            return "49"
        if self.p29 and price == self.p29:
            return "29"
        return ""


class UpgradeResult(object):
    def __init__(self, message="", url=""):
        self.message = message or ""
        self.url = url or ""


def _get_json(url, secret):
    status, body = _http_get(url, secret)
    if status != 200 or not body:
        raise StripeLookupError("stripe status %s" % status)
    return _decode_json(body)


def _list_page(secret, params):
    url = "https://api.stripe.com/v1/checkout/sessions?" + urllib.parse.urlencode(params)
    data = _get_json(url, secret)
    chunk = data.get("data") if isinstance(data, dict) else None
    if not isinstance(chunk, list):
        raise StripeLookupError("bad list")
    rows = [item for item in chunk if isinstance(item, dict)]
    return rows, bool(data.get("has_more"))


def _customer_email(customer_id, secret, cache):
    if customer_id in cache:
        return cache[customer_id]
    url = "https://api.stripe.com/v1/customers/" + urllib.parse.quote(customer_id, safe="")
    try:
        data = _get_json(url, secret)
    except StripeLookupError:
        cache[customer_id] = ""
        return ""
    email = ""
    if isinstance(data, dict):
        email = normalize_email(data.get("email") if isinstance(data.get("email"), str) else "")
    cache[customer_id] = email
    return email


def _tier_for(session, email, secret, cfg, agent_ids, cache):
    if not isinstance(session, dict):
        return ""
    if not _live_session_id(session.get("id") or ""):
        return ""
    if session.get("livemode") is not True or session.get("payment_status") != "paid":
        return ""
    if session.get("status") not in (None, "complete"):
        return ""
    prices = _line_price_set(session)
    if not prices or len(prices) != 1:
        return ""
    price = next(iter(prices))
    if price not in agent_ids:
        return ""
    emails = _payload_emails(session)
    if email not in emails:
        customer = session.get("customer")
        if isinstance(customer, str) and _CUSTOMER.match(customer):
            extra = _customer_email(customer, secret, cache)
            if extra:
                emails.add(extra)
        if email not in emails:
            return ""
    return cfg.tier_of(price)


def _paid_matches(email, secret, cfg):
    """Paid live sessions for this exact email whose only price is an agent price.

    Stripe's customer_details email filter is case-sensitive, and Payment
    Link checkouts keep the address on customer_details.email. Page the
    live complete sessions and compare the whole address locally.
    """
    params = [
        ("status", "complete"),
        ("limit", "100"),
        ("expand[]", "data.line_items"),
        ("expand[]", "data.customer"),
    ]
    matched = []
    seen = set()
    cache = {}
    agent_ids = cfg.agent_ids()
    pages = 0
    while pages < _MAX_LIST_PAGES:
        rows, has_more = _list_page(secret, params)
        pages += 1
        for session in rows:
            sid = session.get("id")
            if sid in seen:
                continue
            if sid:
                seen.add(sid)
            tier = _tier_for(session, email, secret, cfg, agent_ids, cache)
            if not tier:
                continue
            matched.append((tier, session))
            if tier in ("99", "50", "70"):
                return matched
        if not has_more:
            return matched
        if not rows or not isinstance(rows[-1].get("id"), str):
            raise StripeLookupError("bad page")
        params = [item for item in params if item[0] != "starting_after"]
        params.append(("starting_after", rows[-1]["id"]))
    raise StripeLookupError("too many sessions")


def _checkout_url_ok(url, secret):
    if not isinstance(url, str) or any(ch in url for ch in "\r\n\t "):
        return False
    if not url.startswith(_CHECKOUT_URL):
        return False
    if "buy.stripe.com" in url or (secret and secret in url):
        return False
    return True


def _form_body(pairs):
    parts = []
    for key, value in pairs:
        parts.append(
            urllib.parse.quote(str(key), safe="[]")
            + "="
            + urllib.parse.quote(str(value), safe="{}")
        )
    return "&".join(parts).encode("utf-8")


def _metadata(session):
    meta = session.get("metadata") if isinstance(session, dict) else None
    return meta if isinstance(meta, dict) else {}


def _reusable(session, email, price_id, prior_ids, prior_token, secret, now):
    if not isinstance(session, dict) or session.get("livemode") is not True:
        return False
    if session.get("status") != "open" or session.get("mode") != "payment":
        return False
    if session.get("payment_status") == "paid":
        return False
    expires = session.get("expires_at")
    if not isinstance(expires, (int, float)) or expires <= now:
        return False
    if _line_price_set(session) != {price_id}:
        return False
    meta = _metadata(session)
    if (meta.get("prior_price") or "").strip() != prior_token:
        return False
    prior_id = (meta.get("prior_session_id") or "").strip()
    if prior_id not in prior_ids:
        return False
    emails = _payload_emails(session)
    if email not in emails:
        return False
    return _checkout_url_ok(session.get("url"), secret)


def _find_open(secret, email, price_id, prior_ids, prior_token):
    try:
        rows, _has_more = _list_page(secret, [
            ("status", "open"),
            ("limit", "100"),
            ("expand[]", "data.line_items"),
            ("expand[]", "data.customer"),
        ])
    except StripeLookupError:
        return None
    now = time.time()
    found = None
    for session in rows:
        if not _reusable(session, email, price_id, prior_ids, prior_token, secret, now):
            continue
        created = session.get("created") if isinstance(session.get("created"), (int, float)) else 0
        previous = found.get("created") if found and isinstance(found.get("created"), (int, float)) else -1
        if found is None or created >= previous:
            found = session
    return found


def _create_checkout(secret, email, price_id, prior_id, prior_token):
    body = _form_body([
        ("mode", "payment"),
        ("customer_email", email),
        ("success_url", SUCCESS_URL),
        ("cancel_url", CANCEL_URL),
        ("line_items[0][price]", price_id),
        ("line_items[0][quantity]", "1"),
        ("automatic_tax[enabled]", "true"),
        ("automatic_tax[liability][type]", "self"),
        ("metadata[prior_session_id]", prior_id),
        ("metadata[prior_price]", prior_token),
    ])
    status, raw = _http_post("https://api.stripe.com/v1/checkout/sessions", secret, body)
    if status != 200 or not raw:
        raise StripeLookupError("stripe status %s" % status)
    data = _decode_json(raw)
    if secret and secret in raw.decode("utf-8", "replace"):
        raise StripeLookupError("bad payload")
    return data


def _newest(sessions):
    def sort_key(session):
        created = session.get("created")
        if not isinstance(created, (int, float)):
            created = 0
        return (created, session.get("id") or "")

    return max(sessions, key=sort_key)


def _start_checkout(email, secret, price_id, sessions, prior_token):
    prior_ids = set()
    usable = []
    for session in sessions:
        sid = session.get("id")
        if _live_session_id(sid or ""):
            prior_ids.add(sid)
            usable.append(session)
    if not prior_ids:
        return UpgradeResult(MSG_UPGRADE_RETRY)
    prior_id = _newest(usable).get("id")
    existing = _find_open(secret, email, price_id, prior_ids, prior_token)
    if existing is not None:
        return UpgradeResult("", existing.get("url") or "")
    try:
        created = _create_checkout(secret, email, price_id, prior_id, prior_token)
    except StripeLookupError:
        return UpgradeResult(MSG_UPGRADE_RETRY)
    if _reusable(created, email, price_id, prior_ids, prior_token, secret, time.time()):
        return UpgradeResult("", created.get("url") or "")
    return UpgradeResult(MSG_UPGRADE_RETRY)


def prepare_upgrade(email):
    """Look up a paid agent checkout and open the matching upgrade session."""
    email = normalize_email(email)
    if not email:
        return UpgradeResult(MSG_UPGRADE_EMAIL)
    secret = _env("STRIPE_SECRET_KEY")
    if not _live_secret(secret):
        return UpgradeResult(MSG_UPGRADE_UNAVAILABLE)
    cfg = _Prices()
    if not cfg.base_ok():
        return UpgradeResult(MSG_UPGRADE_UNAVAILABLE)
    try:
        matched = _paid_matches(email, secret, cfg)
    except StripeLookupError:
        return UpgradeResult(MSG_UPGRADE_RETRY)
    owned = [session for tier, session in matched if tier in ("99", "50", "70")]
    paid_49 = [session for tier, session in matched if tier == "49"]
    paid_29 = [session for tier, session in matched if tier == "29"]
    if owned:
        return UpgradeResult(MSG_UPGRADE_OWNED)
    if paid_49:
        if not cfg.upgrades_ok():
            return UpgradeResult(MSG_UPGRADE_UNAVAILABLE)
        return _start_checkout(email, secret, cfg.p50, paid_49, "49")
    if paid_29:
        if not cfg.upgrades_ok():
            return UpgradeResult(MSG_UPGRADE_UNAVAILABLE)
        return _start_checkout(email, secret, cfg.p70, paid_29, "29")
    return UpgradeResult(MSG_UPGRADE_NONE)


def _upgrade_delivery(session, secret, cfg):
    only = _line_price_set(session)
    if only == {cfg.p70}:
        token = "29"
        expected = cfg.p29
        purchase = purchase_for_session(session, ITEM_TEN, 70)
    elif only == {cfg.p50}:
        token = "49"
        expected = cfg.p49
        purchase = purchase_for_session(session, ITEM_TEN, 50)
    else:
        return _error(MSG_NOT_CONFIRMED, purchase_for_session(session, ITEM_CHECKOUT, 0))
    if session.get("mode") != "payment":
        return _error(MSG_NOT_CONFIRMED, purchase)
    meta = _metadata(session)
    prior_id = (meta.get("prior_session_id") or "").strip()
    prior_token = (meta.get("prior_price") or "").strip()
    if prior_token != token or not expected or not _live_session_id(prior_id):
        return _error(MSG_NOT_CONFIRMED, purchase)
    if prior_id == (session.get("id") or ""):
        return _error(MSG_NOT_CONFIRMED, purchase)
    try:
        prior = fetch_checkout_session(prior_id, secret)
    except StripeLookupError:
        return _error(MSG_NOT_CONFIRMED, purchase)
    if not isinstance(prior, dict) or prior.get("livemode") is not True:
        return _error(MSG_NOT_CONFIRMED, purchase)
    if prior.get("payment_status") != "paid":
        return _error(MSG_NOT_CONFIRMED, purchase)
    if _line_price_set(prior) != {expected}:
        return _error(MSG_NOT_CONFIRMED, purchase)
    left = _payload_emails(session)
    right = _payload_emails(prior)
    customer = prior.get("customer")
    if isinstance(customer, str) and _CUSTOMER.match(customer) and not (left & right):
        extra = _customer_email(customer, secret, {})
        if extra:
            right.add(extra)
    customer = session.get("customer")
    if isinstance(customer, str) and _CUSTOMER.match(customer) and not (left & right):
        extra = _customer_email(customer, secret, {})
        if extra:
            left.add(extra)
    if not left or not right or not (left & right):
        return _error(MSG_NOT_CONFIRMED, purchase)
    return Delivery("zip", body=drafts.zip_bytes(drafts.FILES), filename=ZIP_ALL, purchase=purchase)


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
    cfg = _Prices()
    only = _line_price_set(session)
    if cfg.upgrades_ok() and only in ({cfg.p50}, {cfg.p70}):
        return _upgrade_delivery(session, secret, cfg)
    purchase = describe_paid_checkout(session, price_29, price_49, price_99)
    prices = set(price_ids_of(session))
    pack_prices = {price for price in prices if price in known}
    if prices != pack_prices or len(pack_prices) != 1:
        return _error(MSG_NOT_A_PACK, purchase)
    if price_99 in pack_prices:
        return Delivery("zip", body=drafts.zip_bytes(drafts.FILES), filename=ZIP_ALL, purchase=purchase)
    if price_29 and price_29 in pack_prices:
        name = chosen_one_filename(session)
        if not name:
            return _error(MSG_NEED_ONE, purchase)
        return Delivery("zip", body=drafts.zip_bytes((name,)), filename=ZIP_ONE, purchase=purchase)
    if _custom_field_present(session, THIRD_PACK_KEY):
        names = chosen_three_filenames(session)
        if not names or len(names) != 3:
            return _error(MSG_NEED_THREE, purchase)
        return Delivery("zip", body=drafts.zip_bytes(names), filename=ZIP_THREE, purchase=purchase)
    names = chosen_filenames(session)
    if not names or len(names) != 2:
        return _error(MSG_NEED_TWO, purchase)
    return Delivery("zip", body=drafts.zip_bytes(names), filename=ZIP_TWO, purchase=purchase)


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
