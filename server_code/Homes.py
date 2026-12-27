"""Homes and before-and-afters: rooms put together.

A home (table homes) is a list of the member's own rooms with a place and a turn for each: rooms = [{scan (row id), x, z
(metres, the room's centre on the table), a (degrees), show (visitors may see it)}]. A before and after (table compares)
is two of the member's rooms plus align = {a (degrees), x, z, y (metres)}: how the second scan is moved to lie on the first.

Both are private until the owner switches the link on (shared), and the link can be switched off or replaced at any time.
A shared home shows the rooms ticked `show`, also those whose own link is off; it never opens the room's own link.
Files.py asks shows() on every download, so switching off works at once.
"example" instead of a token = the built-in, computer-made example (no database rows).
"""
import anvil.server
import anvil.tables as tables
from anvil.tables import TransactionConflict, app_tables

from . import common as C
from . import DemoScenes
from . import Lifetime
from . import Privacy
from . import Scans

FREE_HOMES, FREE_ROOMS, FREE_COMPARES = 1, 3, 1
MAX_HOMES, MAX_ROOMS, MAX_COMPARES = 20, 30, 50
NEEDS_SCHEMA = "This needs a quick update in the Anvil editor first (accept the new tables). Please try again later."


def _table(name):
    """app_tables.<name>, or None while the new table isn't in the database yet (Schema Mismatch not accepted)."""
    try:
        t = getattr(app_tables, name)
        len(t.search(token="-"))
        return t
    except TransactionConflict:
        raise
    except Exception as e:
        print("table %s not ready: %r" % (name, e))
        return None


def _mine(name, row_id, me):
    t = _table(name)
    row = C.row_by_id(t, row_id) if t is not None else None
    return row if row is not None and row["owner"] == me else None


def _by_token(name, token):
    if not isinstance(token, str) or not 6 <= len(token) <= 40:
        return None
    t = _table(name)
    row = t.get(token=token) if t is not None else None
    return row if row is not None and row["shared"] else None


def _f(x, limit=500.0):
    v = Scans._num(x)
    return 0.0 if v is None else round(max(-limit, min(limit, v)), 3)


# ------------------------------------------------------------------------------------------------ who may see what
def _rooms(home):
    """[(entry, scan row)] for the rooms that still exist, are ready and belong to the home's owner."""
    out = []
    for e in home["rooms"] or []:
        s = C.row_by_id(app_tables.scans, e.get("scan"))
        if s is not None and s["owner"] == home["owner"] and s["status"] == "ready":
            out.append((e, s))
    return out


def shows(scope, scan):
    """May a file ticket "h-<token>" or "c-<token>" still open this scan's files? (Files.py)"""
    kind, _, token = str(scope).partition("-")
    if kind == "h":
        home = _by_token("homes", token)
        return home is not None and any(s == scan and e.get("show", True) for e, s in _rooms(home))
    if kind == "c":
        pair = _by_token("compares", token)
        return pair is not None and scan in (pair["before"], pair["after"])
    return False


def forget(scan):
    """A scan is being deleted: take it out of its owner's homes, and delete before-and-afters and the package that used it.
    What was tagged in it stays on the owner's inventory."""
    from . import Packs, Things
    Packs.forget(scan)
    Things.forget(scan)
    homes, compares = _table("homes"), _table("compares")
    if homes is not None:
        for h in homes.search(owner=scan["owner"]):
            left = [e for e in h["rooms"] or [] if e.get("scan") != scan.get_id()]
            if len(left) != len(h["rooms"] or []):
                h["rooms"] = left
    if compares is not None:
        for c in list(compares.search(before=scan)) + list(compares.search(after=scan)):
            c.delete()


# ------------------------------------------------------------------------------------------------ plain values
def _room(e, s, me, scope):
    c = Scans.card(s, me, scope)
    c.update({"x": _f(e.get("x")), "z": _f(e.get("z")), "a": _f(e.get("a"), 360), "show": bool(e.get("show", True))})
    c["doors"] = [d for d in Scans.clean_doors(Scans.extras_of(s).get("doors")) if d["a"]]   # rooms are joined at these
    if scope != "o":
        c.update({"id": c["token"], "visibility": "", "hearts": 0, "views": 0})
    return c


def home_dict(h, me, owner):
    scope = "o" if owner else "h-" + h["token"]
    rooms = [_room(e, s, me, scope) for e, s in _rooms(h)
             if owner or (e.get("show", True) and Privacy.visible(s))]
    out = {"title": h["title"], "notes": h["notes"] or "", "token": h["token"], "shared": bool(h["shared"]), "rooms": rooms,
           "can_edit": owner, "author": C.public_name(h["owner"]), "updated": C.iso(h["updated"]), "brand": brand_of(h["owner"])}
    if owner:
        out["id"] = h.get_id()
    return out


SIDE = ("title", "created", "size", "area", "points", "scale_k", "scale_source", "scale_ref", "model", "path", "thumb", "mini", "smear", "blur")


def _side(s, me, scope):
    d = Scans.detail(s, me, shared=True, scope=scope)
    out = {k: d.get(k) for k in SIDE}
    out["annotations"], out["measures"], out["fits"], out["frames_url"] = [], [], [], None
    if scope == "o":
        out["id"] = s.get_id()
    return out


def compare_dict(c, me, owner):
    scope = "o" if owner else "c-" + c["token"]
    out = {"title": c["title"], "notes": c["notes"] or "", "token": c["token"], "shared": bool(c["shared"]), "can_edit": owner,
           "before": _side(c["before"], me, scope), "after": _side(c["after"], me, scope), "align": c["align"] or None,
           "names": [e if owner or not e.get("out") else dict(e, name="") for e in c["names"] or []],
           "author": C.public_name(c["owner"]), "updated": C.iso(c["updated"]), "brand": brand_of(c["owner"])}
    if owner:
        out["id"] = c.get_id()
    return out


# ------------------------------------------------------------------------------------------------ the built-in examples
EXAMPLE_DOORS = [{"id": "d1", "kind": "door", "label": "Front door", "w": 0.8, "h": 2.03, "w2": None, "a": None, "b": None},
                 {"id": "d2", "kind": "turn", "label": "Hallway corner", "w": 1.05, "h": 2.4, "w2": 0.95, "a": None, "b": None}]


def example_scan(slug):
    """An example room as detail() would give it. Computer-made (tools/make_demo_scans.py), and labelled so on the page."""
    i = DemoScenes.SCENES[slug]
    w, d, h = i["size"]
    return {"id": "example-" + slug, "token": "example-" + slug, "title": i["title"], "room": i["room"], "status": "ready",
            "room_label": C.ROOMS.get(i["room"], "Other"), "notes": i["notes"], "size": [w, d, h], "area": round(w * d, 1),
            "points": i["points"], "path": i["path"], "annotations": [], "measures": [], "fits": [], "doors": EXAMPLE_DOORS if slug == "loft" else [], "scale_k": 1.0,
            "scale_source": "demo", "scale_ref": None, "can_edit": False, "frames_url": None, "demo": True, "created": None,
            "thumb": "_/theme/demo-%s.jpg" % slug, "mini": "_/theme/demo-%s-mini.bin" % slug, "author": "Logsteps",
            "model": {"cloud": "_/theme/demo-%s.ply" % slug, "mesh": None, "n": 1, "stats": {"points": i["points"], "size": [w, d, h]}}}


EXAMPLE_HOME = [("loft", 0, 0, 0), ("kitchen", 5.3, -0.6, 0), ("bedroom", 0.0, 4.75, 0), ("office", 4.95, 3.0, 0)]


@anvil.server.callable
def get_example():
    """What the landing page shows: a room to walk into, the example home's small rooms, and the price of the extras
    (None while everything is free)."""
    from . import lifetime_config
    return {"scan": example_scan("loft"), "home": example_home()["rooms"], "price": lifetime_config.PRICE if Lifetime.gate_on() else None}


def example_home():
    rooms = [dict(example_scan(slug), x=x, z=z, a=a, show=True) for slug, x, z, a in EXAMPLE_HOME]
    return {"title": "An example flat", "notes": "Four example rooms made on a computer, put together like a member would.",
            "token": "example", "shared": True, "rooms": rooms, "can_edit": False, "author": "", "example": True, "brand": None}


def example_compare():
    a, b = example_scan("loft"), example_scan("loft-after")
    a["title"], b["title"] = "Before", "After"
    return {"title": "The loft, before and after", "notes": "", "token": "example", "shared": True, "can_edit": False,
            "before": a, "after": b, "align": None, "author": "", "example": True}


# ------------------------------------------------------------------------------------------------ the member's list
def _limits(me):
    full = Lifetime.unlocked(me)
    return {"full": full, "homes": MAX_HOMES if full else FREE_HOMES, "rooms": MAX_ROOMS if full else FREE_ROOMS,
            "compares": MAX_COMPARES if full else FREE_COMPARES}


@anvil.server.callable(require_user=True)
def get_homes():
    """The member's homes and before-and-afters (the strip on Home and the dialogs that start one)."""
    me = C.require_user()
    homes, compares = _table("homes"), _table("compares")
    if homes is None or compares is None:
        return {"ready": False, "homes": [], "compares": [], "limits": _limits(me)}
    out = []
    for h in homes.search(tables.order_by("updated", ascending=False), owner=me):
        rooms = [Scans.card(s, me, "o") for _, s in _rooms(h)]
        out.append({"id": h.get_id(), "title": h["title"], "shared": bool(h["shared"]), "count": len(rooms),
                    "area": round(sum(float(r["area"] or 0) for r in rooms), 1), "names": [r["title"] for r in rooms]})
    pairs = [{"id": c.get_id(), "title": c["title"], "shared": bool(c["shared"]), "before": c["before"]["title"],
              "after": c["after"]["title"]} for c in compares.search(tables.order_by("updated", ascending=False), owner=me)
             if c["before"] is not None and c["after"] is not None]
    return {"ready": True, "homes": out, "compares": pairs, "limits": _limits(me)}


# ------------------------------------------------------------------------------------------------ homes
@anvil.server.callable(require_user=True)
@tables.in_transaction
def create_home(title, scan_ids=None):
    me = C.require_user()
    C.lock(me)
    t = _table("homes")
    if t is None:
        return C.fail(NEEDS_SCHEMA)
    lim, n = _limits(me), len(t.search(owner=me))
    if n >= lim["homes"]:
        return dict(C.fail("That's the limit of %d homes." % MAX_HOMES if lim["full"] else
                           "You can keep one home for free. More homes are part of lifetime access."), locked=not lim["full"])
    h = t.add_row(owner=me, title=C.text(title, 80) or "My home", notes="", token=C.new_token(), shared=False, rooms=[],
                  created=C.now(), updated=C.now())
    for sid in (scan_ids if isinstance(scan_ids, list) else [])[:lim["rooms"]]:
        _add(h, sid, me)
    return C.ok(home=home_dict(h, me, True))


def _add(h, scan_id, me):
    """Put one of my rooms in the home, to the right of what is there. Returns an error text or None."""
    s = Scans.own_scan(scan_id, me, allow_admin=False)
    if s is None or s["status"] != "ready":
        return "Choose one of your rooms that is ready in 3D."
    rooms = list(h["rooms"] or [])
    if any(e.get("scan") == scan_id for e in rooms):
        return "That room is already in this home."
    right = None
    for e, other in _rooms(h):
        w = (Scans.card(other, me, "o")["size"] or [3, 3, 3])
        half = (w[1] if round(_f(e.get("a"), 360) / 90) % 2 else w[0]) / 2
        right = max(right if right is not None else -1e9, _f(e.get("x")) + half)
    size = Scans.card(s, me, "o")["size"] or [3, 3, 3]
    rooms.append({"scan": scan_id, "x": 0 if right is None else round(right + 0.1 + size[0] / 2, 3), "z": 0, "a": 0, "show": True})
    h.update(rooms=rooms, updated=C.now())
    return None


@anvil.server.callable(require_user=True)
def get_home(home_id):
    me = C.require_user()
    h = _mine("homes", home_id, me)
    if h is None:
        return C.fail("This home doesn't exist, or it isn't yours.")
    rooms_in = {e.get("scan") for e in h["rooms"] or []}
    free = [{"id": s.get_id(), "title": s["title"]} for s in
            app_tables.scans.search(tables.order_by("updated", ascending=False), owner=me, status="ready") if s.get_id() not in rooms_in]
    return C.ok(home=home_dict(h, me, True), others=free, limits=_limits(me))


@anvil.server.callable
def get_shared_home(token):
    """A home for anyone with its link."""
    if token == "example":
        return C.ok(home=example_home())
    h = _by_token("homes", token)
    if h is None:
        return C.fail("This home isn't shared (any more), or the link is wrong.")
    return C.ok(home=home_dict(h, C.me(), False))


@anvil.server.callable
def get_home_room(token, scan_token):
    """One room of a shared home, opened in full (its own link may be off: the home's link is what allows it)."""
    if token == "example":
        slug = str(scan_token).replace("example-", "", 1)
        if slug not in DemoScenes.SCENES:
            return C.fail("That example doesn't exist.")
        home = example_home()
        return C.ok(scan=example_scan(slug), home=home["title"], rooms=[{"id": r["id"], "title": r["title"]} for r in home["rooms"]])
    h = _by_token("homes", token)
    shown = [s for e, s in _rooms(h) if e.get("show", True) and Privacy.visible(s)] if h is not None else []
    for s in shown:
        if s["token"] == scan_token:
            d = Scans.detail(s, C.me(), shared=True, scope="h-" + token)
            d["agent"] = agent_of(s)
            d.update({"id": s["token"], "can_edit": False, "visibility": "", "hearts": 0, "views": 0})
            return C.ok(scan=d, home=h["title"], rooms=[{"id": r["token"], "title": r["title"]} for r in shown])
    return C.fail("This room isn't shared (any more).")


@anvil.server.callable(require_user=True)
@tables.in_transaction
def update_home(home_id, changes):
    """changes: title, notes, shared, place {scan id: {x, z, a}}, show {scan id: bool}, add (scan id), remove (scan id).
    Places are merged into what is stored now, so a second open tab can't bring back or lose a room."""
    me = C.require_user()
    h = _mine("homes", home_id, me)
    if h is None:
        return C.fail("This home doesn't exist, or it isn't yours.")
    changes = changes if isinstance(changes, dict) else {}
    if "title" in changes:
        t = C.text(changes["title"], 80)
        if len(t) < 2:
            return C.fail("Give the home a name (at least 2 characters).")
        h["title"] = t
    if "notes" in changes:
        h["notes"] = C.text(changes["notes"], 1000, multiline=True)
    if changes.get("add"):
        lim = _limits(me)
        if len(h["rooms"] or []) >= lim["rooms"]:
            return dict(C.fail("A home can hold up to %d rooms." % MAX_ROOMS if lim["full"] else
                               "A free home holds %d rooms. Bigger homes are part of lifetime access." % FREE_ROOMS), locked=not lim["full"])
        err = _add(h, changes["add"], me)
        if err:
            return C.fail(err)
    rooms = [dict(e) for e in h["rooms"] or []]
    if changes.get("remove"):
        rooms = [e for e in rooms if e.get("scan") != changes["remove"]]
    place = changes["place"] if isinstance(changes.get("place"), dict) else {}
    show = changes["show"] if isinstance(changes.get("show"), dict) else {}
    for e in rooms:
        p = place.get(e.get("scan"))
        if isinstance(p, dict):
            e.update(x=_f(p.get("x")), z=_f(p.get("z")), a=_f(p.get("a"), 1e6) % 360)
        if e.get("scan") in show:
            e["show"] = bool(show[e["scan"]])
    if rooms != (h["rooms"] or []):
        h["rooms"] = rooms
    if "shared" in changes:
        h["shared"] = bool(changes["shared"])
    h["updated"] = C.now()
    return C.ok(home=home_dict(h, me, True))


# ------------------------------------------------------------------------------------------------ before and after
@anvil.server.callable(require_user=True)
@tables.in_transaction
def create_compare(before_id, after_id, title=""):
    me = C.require_user()
    C.lock(me)
    t = _table("compares")
    if t is None:
        return C.fail(NEEDS_SCHEMA)
    a, b = Scans.own_scan(before_id, me, allow_admin=False), Scans.own_scan(after_id, me, allow_admin=False)
    if a is None or b is None or a["status"] != "ready" or b["status"] != "ready":
        return C.fail("Choose two of your rooms that are ready in 3D.")
    if a == b:
        return C.fail("Choose two different scans: one from before, one from after.")
    lim = _limits(me)
    if len(t.search(owner=me)) >= lim["compares"]:
        return dict(C.fail("That's the limit of %d." % MAX_COMPARES if lim["full"] else
                           "You can keep one before and after for free. More are part of lifetime access."), locked=not lim["full"])
    c = t.add_row(owner=me, title=C.text(title, 80) or C.text("%s, before and after" % a["title"], 80), notes="", token=C.new_token(),
                  shared=False, before=a, after=b, align=None, names=None, created=C.now(), updated=C.now())
    return C.ok(id=c.get_id())


def _whole(c):
    return c is not None and all(s is not None and s["status"] == "ready" and s["owner"] == c["owner"] for s in (c["before"], c["after"]))


@anvil.server.callable(require_user=True)
def get_compare(compare_id):
    me = C.require_user()
    c = _mine("compares", compare_id, me)
    if not _whole(c):
        return C.fail("This before and after doesn't exist (any more), or one of its rooms is being processed again.")
    return C.ok(pair=compare_dict(c, me, True))


@anvil.server.callable
def get_shared_compare(token):
    if token == "example":
        return C.ok(pair=example_compare())
    c = _by_token("compares", token)
    if not _whole(c):
        return C.fail("This before and after isn't shared (any more), or the link is wrong.")
    if not Privacy.visible(c["before"]) or not Privacy.visible(c["after"]):
        return C.fail(Privacy.CHECKING)
    return C.ok(pair=compare_dict(c, C.me(), False))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def update_compare(compare_id, changes):
    """changes: title, notes, shared, names [{kind, c, name, out}], align {a, x, z, y, k} (or None: line up automatically again), swap (True)."""
    me = C.require_user()
    c = _mine("compares", compare_id, me)
    if c is None:
        return C.fail("This before and after doesn't exist, or it isn't yours.")
    changes = changes if isinstance(changes, dict) else {}
    if "title" in changes:
        t = C.text(changes["title"], 80)
        if len(t) < 2:
            return C.fail("Give it a name (at least 2 characters).")
        c["title"] = t
    if "notes" in changes:
        c["notes"] = C.text(changes["notes"], 1000, multiline=True)
    if "align" in changes:
        al = changes["align"]
        c["align"] = {"a": _f(al.get("a"), 1e6) % 360, "x": _f(al.get("x")), "z": _f(al.get("z")), "y": _f(al.get("y")),
                      "k": max(0.7, min(1.4, _f(al.get("k") or 1)))} if isinstance(al, dict) else None
    if "names" in changes:
        c["names"] = _names(changes["names"])
    if changes.get("swap"):
        c.update(before=c["after"], after=c["before"], align=None, names=None)
    if "shared" in changes:
        c["shared"] = bool(changes["shared"])
    c["updated"] = C.now()
    return C.ok(shared=bool(c["shared"]), title=c["title"], notes=c["notes"], token=c["token"], names=c["names"] or [])


def _names(entries):
    """The owner's words for single changes, and the ones left out: [{kind, c (where, metres), name, out}]."""
    out = []
    for e in (entries if isinstance(entries, list) else [])[:40]:
        c = e.get("c") if isinstance(e, dict) else None
        if isinstance(e, dict) and e.get("kind") in ("new", "gone") and isinstance(c, list) and len(c) == 3:
            out.append({"kind": e["kind"], "c": [_f(v) for v in c], "name": C.text(e.get("name"), 40), "out": bool(e.get("out"))})
    return out or None


@anvil.server.callable(require_user=True)
@tables.in_transaction
def renew_link(kind, row_id):
    """A new link for a home or a before and after; the old one stops working."""
    me = C.require_user()
    row = _mine("homes" if kind == "home" else "compares", row_id, me)
    if row is None:
        return C.fail("That isn't yours to change.")
    row.update(token=C.new_token(), updated=C.now())
    return C.ok(token=row["token"])


@anvil.server.callable(require_user=True)
@tables.in_transaction
def delete_group(kind, row_id):
    """Delete a home or a before and after. The rooms themselves stay."""
    me = C.require_user()
    row = _mine("homes" if kind == "home" else "compares", row_id, me)
    if row is not None:
        row.delete()
    return C.ok()


# ------------------------------------------------------------------------------------------------ your name on the sheets
def _brand(user):
    try:
        b = user["brand"] if user is not None else None
    except TransactionConflict:
        raise
    except Exception as e:  # column not in the database yet
        print("brand not read: %r" % (e,))
        return None
    return dict(b) if isinstance(b, dict) and b.get("name") else None


def brand_of(owner):
    """What a printed sheet shows at the bottom: the owner's own name, line and logo, while they have lifetime access."""
    b = _brand(owner)
    return b if b and Lifetime.unlocked(owner) else None


@anvil.server.callable(require_user=True)
def get_brand():
    me = C.require_user()
    return {"brand": _brand(me), "sheets": Lifetime.unlocked(me)}


def phone(value):
    """A phone number as it was typed, if it is one: digits, spaces, + ( ) - . and 5 to 15 digits. Else ""."""
    import re
    p = C.text(value, 30)
    return p if re.match(r"^\+?[0-9 ().-]+$", p) and 5 <= len(re.sub(r"[^0-9]", "", p)) <= 15 else ""


def agent_of(scan):
    """The owner's card on a shared room, when they ticked it for this room: {name, line, logo, photo, phone, listing, host}."""
    share = Scans.share_of(scan)
    b = _brand(scan["owner"]) if share["agent"] else None
    if not b:
        return None
    link = C.web_link(share["listing"]) or ""
    return {"name": b["name"], "line": b.get("line") or "", "logo": b.get("logo") or "", "photo": b.get("photo") or "",
            "phone": phone(b.get("phone")), "listing": link, "host": link.split("/")[2].replace("www.", "", 1) if link else ""}


def may_show_card(scan, me):
    """Inside update_scan's transaction: the card is free on one room, on more with lifetime access. An error or None."""
    if not _brand(scan["owner"]):
        return C.fail("Fill in your card first: your name, photo and number.")
    if scan["owner"] != me:
        return C.fail("Only the owner can put their card on a room.")
    C.lock(me)
    if Lifetime.unlocked(me):
        return None
    for s in app_tables.scans.search(owner=me):
        if s != scan and Scans.share_of(s)["agent"]:
            return dict(C.fail("Your card is free on one room. It's on \"%s\" now. More rooms are part of lifetime access." % s["title"]), locked=True)
    return None


@anvil.server.callable(require_user=True)
@tables.in_transaction
def save_brand(brand):
    """brand: {name, line, logo, photo (small PNG or JPEG data URLs, or ""), phone}, or None to remove it. Saving is free: it is the
    card on a shared room (agent_of). On printed sheets it shows with lifetime access (brand_of)."""
    me = C.require_user()
    clean = None
    if isinstance(brand, dict) and C.text(brand.get("name"), 60):
        pics = {}
        for what in ("logo", "photo"):
            pics[what] = raw = brand.get(what) or ""
            if raw:
                data = C.b64bytes(raw, 80 * 1024)
                png = data is not None and data.startswith(b"\x89PNG")
                if data is None or not (png or data.startswith(b"\xff\xd8")):
                    return C.fail("Use a PNG or JPEG %s." % what)
                pics[what] = "data:image/%s;base64,%s" % ("png" if png else "jpeg", str(raw).split(",", 1)[-1])
        if brand.get("phone") and not phone(brand["phone"]):
            return C.fail("That phone number doesn't look right. Use digits, spaces and +.")
        clean = {"name": C.text(brand["name"], 60), "line": C.text(brand.get("line"), 80), "logo": pics["logo"],
                 "photo": pics["photo"], "phone": phone(brand.get("phone"))}
    try:
        me["brand"] = clean
    except TransactionConflict:
        raise
    except Exception as e:
        print("brand not saved: %r" % (e,))
        return C.fail(NEEDS_SCHEMA)
    return C.ok(brand=clean)
