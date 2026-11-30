"""Saved copies of the agent prompt files.

Buyer downloads read a saved edit when one exists and otherwise use the
markdown in the repo. Files live under the app data directory, which is the
Render persistent disk when one is mounted. Nothing here is served as a
public static file.
"""
import os
import threading
from collections import namedtuple


BASE = os.path.dirname(os.path.abspath(__file__))
DIR = None
PERSISTENT = False
MAX_CHARS = 200000
_LOCK = threading.Lock()

Agent = namedtuple("Agent", "key label kind repo_rel paid_name")

# Free starter first, then the ten paid agents in catalog order.
AGENTS = (
    Agent("free-gmail", "Free Gmail starter", "free", "downloads/free-gmail-starter.md", ""),
    Agent("gmail", "Gmail Manager", "paid", "prompt_pack_draft_files/gmail-manager-pack.md", "gmail-manager-pack.md"),
    Agent("linkedin", "LinkedIn Manager", "paid", "prompt_pack_draft_files/linkedin-manager-pack.md", "linkedin-manager-pack.md"),
    Agent("tiktok", "TikTok Manager", "paid", "prompt_pack_draft_files/tiktok-manager-pack.md", "tiktok-manager-pack.md"),
    Agent("meta", "Meta Manager", "paid", "prompt_pack_draft_files/meta-manager-pack.md", "meta-manager-pack.md"),
    Agent("youtube", "YouTube Manager", "paid", "prompt_pack_draft_files/youtube-manager-pack.md", "youtube-manager-pack.md"),
    Agent("skool", "Skool Manager", "paid", "prompt_pack_draft_files/skool-manager-pack.md", "skool-manager-pack.md"),
    Agent("gpt", "Graphics Manager (GPT Manager)", "paid", "prompt_pack_draft_files/gpt-manager-pack.md", "gpt-manager-pack.md"),
    Agent("stripe", "Stripe Manager", "paid", "prompt_pack_draft_files/stripe-manager-pack.md", "stripe-manager-pack.md"),
    Agent("gohighlevel", "GoHighLevel Manager", "paid", "prompt_pack_draft_files/gohighlevel-manager-pack.md", "gohighlevel-manager-pack.md"),
    Agent("googlebusiness", "Google Business Manager", "paid", "prompt_pack_draft_files/google-business-manager-pack.md", "google-business-manager-pack.md"),
)

_BY_KEY = {agent.key: agent for agent in AGENTS}
_BY_PAID = {agent.paid_name: agent.key for agent in AGENTS if agent.paid_name}


def configure(data_dir, persistent):
    """Point saves at data_dir/prompt_overrides. persistent is the app disk flag."""
    global DIR, PERSISTENT
    root = os.path.abspath(data_dir)
    DIR = os.path.join(root, "prompt_overrides")
    PERSISTENT = bool(persistent)


def agent(key):
    return _BY_KEY.get(key)


def can_save():
    """True only when saves land on the durable data dir, not the app folder."""
    return bool(PERSISTENT and DIR)


def normalize_text(value):
    if not isinstance(value, str):
        return ""
    return value.replace("\r\n", "\n").replace("\r", "\n")


def repo_path(item):
    parts = item.repo_rel.split("/")
    return os.path.join(BASE, *parts)


def repo_bytes(key):
    item = _BY_KEY.get(key)
    if item is None:
        raise KeyError(key)
    with open(repo_path(item), "rb") as handle:
        return handle.read()


def override_path(key):
    if key not in _BY_KEY or not DIR:
        return None
    return os.path.join(DIR, key + ".md")


def read_override(key):
    """Saved bytes, or None when this agent still uses the repo file."""
    path = override_path(key)
    if not path:
        return None
    try:
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def read_override_for_paid_file(filename):
    key = _BY_PAID.get(filename)
    if not key:
        return None
    return read_override(key)


def has_override(key):
    path = override_path(key)
    try:
        return bool(path and os.path.isfile(path))
    except OSError:
        return False


def write_override(key, text):
    """Store UTF-8 text. True only when a read-back matches."""
    if not can_save() or key not in _BY_KEY or not isinstance(text, str):
        return False
    path = override_path(key)
    if not path:
        return False
    data = text.encode("utf-8")
    tmp = path + ".tmp"
    with _LOCK:
        try:
            os.makedirs(DIR, exist_ok=True)
            with open(tmp, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
            with open(path, "rb") as handle:
                return handle.read() == data
        except OSError:
            return False
        finally:
            try:
                if os.path.isfile(tmp):
                    os.remove(tmp)
            except OSError:
                pass


def delete_override(key):
    """Remove a saved edit so downloads fall back to the repo file."""
    if not can_save() or key not in _BY_KEY:
        return False
    path = override_path(key)
    if not path:
        return False
    with _LOCK:
        try:
            os.remove(path)
        except FileNotFoundError:
            return True
        except OSError:
            return False
    return not os.path.isfile(path)
