"""Shared server helpers: time, permissions, input cleaning, rate limits, app settings.

Every other server module imports this as `from . import common as C`.
Rules every callable follows:
  - check who is calling (C.me() / C.require_user() / C.require_admin()) before touching data
  - return JSON-friendly values only (dicts, lists, str, numbers, bools, None); dates via C.iso()
  - expected problems return C.fail("Message the user can read"); the page shows it
"""
import datetime as dt
import re

import anvil.server
import anvil.users
from anvil.tables import TransactionConflict, app_tables


def now():
    return dt.datetime.now(dt.timezone.utc)


def iso(v):
    """date/datetime -> ISO string (datetimes in UTC), anything else unchanged."""
    if isinstance(v, dt.datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=dt.timezone.utc)
        return v.astimezone(dt.timezone.utc).isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    return v


def fail(message):
    return {"ok": False, "error": message}


def ok(**data):
    data["ok"] = True
    return data


def text(value, limit=200, multiline=False):
    """Clean user text: str, trimmed, length-capped; single-line unless multiline."""
    s = "" if value is None else str(value)
    s = s.replace("\r\n", "\n").strip()
    if not multiline:
        s = re.sub(r"\s+", " ", s)
    else:
        s = re.sub(r"\n{3,}", "\n\n", s)
    return s[:limit]


def me():
    return anvil.users.get_user()


def require_user():
    u = anvil.users.get_user()
    if u is None:
        raise anvil.server.PermissionDenied("Please sign in first.")
    return u


def is_admin(user):
    return bool(user is not None and user["is_admin"])


def require_admin():
    u = require_user()
    if not is_admin(u):
        raise anvil.server.PermissionDenied("Only admins can do that.")
    return u


def name_of(user):
    if user is None:
        return "Someone"
    return user["display_name"] or (user["email"] or "Someone").split("@")[0].capitalize()


def public_name(user):
    """The name strangers may see: only one the person typed (never built from their email address)."""
    return ((user["display_name"] if user is not None else "") or "").strip() or "a member"


def row_by_id(table, row_id):
    """get_by_id that returns None for a missing or malformed id (ids come from the browser)."""
    if not isinstance(row_id, str) or not row_id:
        return None
    try:
        return table.get_by_id(row_id)
    except TransactionConflict:
        raise  # swallowed here, one of two saves at the same moment would be lost
    except Exception:
        return None


def rate_limited(key, limit, seconds):
    """True if this browser session already did `key` `limit` times in the last `seconds`."""
    stamp = now()
    store = "rate_" + key
    recent = [t for t in (anvil.server.session.get(store) or [])
              if (stamp - dt.datetime.fromisoformat(t)).total_seconds() < seconds]
    if len(recent) >= limit:
        return True
    getattr(anvil.server, "session")[store] = recent + [stamp.isoformat()]
    return False


def get_setting(key, default=None):
    row = app_tables.app_settings.get(key=key)
    return default if row is None else row["value"]


def set_setting(key, value):
    row = app_tables.app_settings.get(key=key)
    if row is None:
        app_tables.app_settings.add_row(key=key, value=value)
    else:
        row["value"] = value


# ----------------------------------------------------------------------------------------------- Logsteps helpers
import base64 as _b64
import hashlib as _hashlib
import hmac as _hmac
import secrets as _secrets
import time as _time

import anvil

ROOMS = {"living": "Living room", "kitchen": "Kitchen", "bedroom": "Bedroom", "office": "Office", "bathroom": "Bathroom",
         "hallway": "Hallway", "studio": "Studio", "shop": "Shop or café", "outdoor": "Outdoors", "other": "Other"}
VISIBILITY = ("private", "link", "public")


def new_token(n=12):
    """A random, URL-safe id (share links, file URLs, upload keys)."""
    return _secrets.token_urlsafe(n).replace("-", "x").replace("_", "y")


def secret():
    """The app's private key for signing file links (made on first use, kept in app_settings)."""
    s = get_setting("file_secret")
    if not s:
        s = _secrets.token_hex(32)
        set_setting("file_secret", s)
    return s


def _sig(text):
    mac = _hmac.new(secret().encode("utf-8"), text.encode("utf-8"), _hashlib.sha256).digest()
    return _b64.urlsafe_b64encode(mac[:18]).decode("ascii").rstrip("=")


def ticket(token, scope="s", hours=8):
    """A signed, expiring pass for one scan's files: "<expiry>.<scope>.<signature>", rounded to the hour so URLs stay
    cacheable. scope says why this person may see the room, and Files.py checks it again on every download:
    "o" the owner (or an admin) · "s" the room's own share link · "h-<token>" a shared home · "c-<token>" a shared
    before and after. So turning sharing off also stops links that were already handed out."""
    exp = (int(_time.time()) // 3600 + hours + 1) * 3600
    return "%d.%s.%s" % (exp, scope, _sig("%s|%d|%s" % (token, exp, scope)))


def ticket_scope(token, t):
    """The scope of a valid ticket, or None (forged, expired, or from before scopes existed)."""
    try:
        exp, scope, sig = str(t).split(".", 2)
        exp = int(exp)
    except (ValueError, AttributeError):
        return None
    if exp < _time.time():
        return None
    return scope if _hmac.compare_digest(sig, _sig("%s|%d|%s" % (token, exp, scope))) else None


def b64bytes(s, limit):
    """Bytes from a base64 string (a data: URL prefix is fine); None if it isn't valid or is bigger than `limit` bytes."""
    if not isinstance(s, str) or not s:
        return None
    if s.startswith("data:"):
        s = s.split(",", 1)[-1]
    if len(s) > limit * 4 // 3 + 8:
        return None
    try:
        data = _b64.b64decode(s, validate=True)
    except Exception:
        return None
    return data if len(data) <= limit else None


def blob(content_type, data, name):
    return anvil.BlobMedia(content_type, data, name=name)


NEEDS_EXTRAS = "This needs a quick update in the Anvil editor first (accept the new extras column). Please try again later."


def extras_of(row):
    """scans.extras ({measures, fits, doors, blur, share}), or {} (also before the user accepts the column in the Anvil editor)."""
    try:
        x = row["extras"]
    except TransactionConflict:
        raise
    except Exception as e:  # column not created yet; printed so a real read error is traceable
        print("extras not read: %r" % (e,))
        return {}
    return dict(x) if isinstance(x, dict) else {}


def set_extras(row, **parts):
    """Merge parts into scans.extras. False while the column doesn't exist yet (Schema Mismatch not accepted).
    Call it inside @tables.in_transaction: it reads the whole column and writes it back."""
    x = extras_of(row)
    x.update(parts)
    try:
        row["extras"] = x
        return True
    except TransactionConflict:
        raise
    except Exception as e:
        print("extras not saved: %r" % (e,))
        return False


def item_id(value, i):
    """The id of an entry in a list kept in extras. Entries from before ids existed are "o<place>" until the next save."""
    return value if isinstance(value, str) and re.match(r"^[A-Za-z0-9]{1,16}$", value) else "o%d" % i


def web_link(value):
    """An https address a visitor may press, or None. No scripts, no user names in it, no odd characters."""
    from urllib.parse import urlsplit
    s = str(value or "").strip()
    if not s or len(s) > 400 or re.search(r"[\s<>\"'`\\\\{}|^\x00-\x1f\x7f]", s):
        return None
    if "://" not in s and re.match(r"^[\w-]+(\.[\w-]+)+([/?#]|$)", s):
        s = "https://" + s
    try:
        u = urlsplit(s)
        port = u.port
    except ValueError:
        return None
    host = u.hostname or ""
    if u.scheme != "https" or u.username or u.password or "@" in u.netloc or port not in (None, 443):
        return None
    if not re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z][a-z0-9-]+$", host):
        return None
    return s


def lock(user):
    """Inside a transaction: makes two calls of the same member wait for each other (limits like "one for free")."""
    user["last_seen"] = now()


def stamp(dt_value):
    """A short cache-buster from a datetime."""
    return str(int(dt_value.timestamp())) if dt_value else "0"
