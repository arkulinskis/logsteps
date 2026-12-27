"""The listing package: one room's 3D link, floor plan and still pictures behind one link, and in one download.

packs = one row per room (scan) with its own token and switch; pack_pics = its pictures (idx 0..), taken from the 3D model in
the owner's browser. Every picture remembers which version of the room (n) and which blurred spots (key, Privacy.py) it was
taken with, and whether the owner has looked at it.

The link only opens while all of that is true: switched on, at least one picture, every picture looked at and taken from the
room as it is now. Blur something later and the package closes by itself until its pictures are taken again.
A visitor gets the room's title, sizes, the package's own text and pictures. The room's notes, pins, measurements and furniture
stay out. Files.py asks shows() on every download. Free: one package; more with lifetime access (checked here).
"""
import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import Homes
from . import Lifetime
from . import Privacy
from . import Scans

FREE_PACKS, MAX_PACKS, MAX_PICS, MAX_PIC_BYTES = 1, 100, 10, 900 * 1024


def _mine(pack_id, me):
    return Homes._mine("packs", pack_id, me)


def _pics(pack):
    return list(app_tables.pack_pics.search(tables.order_by("idx", ascending=True), pack=pack))


def _fits_room(pic, scan):
    """Was this picture taken from the room as it is now?"""
    v = scan["current"]
    return v is not None and pic["n"] == v["n"] and (pic["key"] or "") == Privacy.state(scan)[2]


def _problem(pack, pics=None):
    """Why this package can't be shown to others right now, or None."""
    s = pack["scan"]
    if s is None or s["status"] != "ready" or s["owner"] != pack["owner"]:
        return "The room of this package isn't there any more, or it is being processed again."
    if not Privacy.visible(s):
        return "This room has a new version. Look for faces, papers and screens in it first."
    pics = _pics(pack) if pics is None else pics
    if not pics:
        return "Take the pictures first."
    if any(not _fits_room(p, s) for p in pics):
        return "The room or its blurred spots changed. Take the pictures again."
    left = len([p for p in pics if not p["looked"]])
    if left:
        return "Look at every picture first: %d to go." % left
    return None


def _open(token):
    pack = Homes._by_token("packs", token)
    return pack if pack is not None and _problem(pack) is None else None


def shows(scope, scan):
    """May a file ticket "p-<token>" still open this room's model? (Files.py)"""
    pack = _open(str(scope).partition("-")[2])
    return pack is not None and pack["scan"] == scan


def forget(scan):
    """The room is being deleted: its package goes with it."""
    t = Homes._table("packs")
    for p in list(t.search(scan=scan)) if t is not None else []:
        _delete(p)


def _delete(pack):
    for r in _pics(pack):
        r.delete()
    pack.delete()


def _dict(pack, me, owner):
    s, pics = pack["scan"], _pics(pack)
    base = "_/api/pack/%s/" % pack["token"]
    t = C.ticket("pack" + pack["token"], "o" if owner else "s")
    out = {"title": pack["title"], "notes": pack["notes"] or "", "token": pack["token"], "can_edit": owner,
           "author": C.public_name(pack["owner"]), "updated": C.iso(pack["updated"]),
           "pictures": [{"i": int(p["idx"]), "caption": p["caption"] or "", "looked": bool(p["looked"]), "fresh": _fits_room(p, s),
                         "url": "%s%d?t=%s&h=%s" % (base, p["idx"], t, C.stamp(p["created"]))} for p in pics]}
    d = Homes._side(s, me, "o" if owner else "p-" + pack["token"])
    d["room_label"] = C.ROOMS.get(s["room"] or "other", "Other")
    out.update(scan=d, agent=Homes.agent_of(s), brand=Homes.brand_of(pack["owner"]))
    if owner:
        out.update(id=pack.get_id(), shared=bool(pack["shared"]), problem=_problem(pack, pics))
    return out


# ------------------------------------------------------------------------------------------------ the owner
@anvil.server.callable(require_user=True)
def get_pack(scan_id):
    """The owner's package page: the package of this room if there is one, else just the room."""
    me = C.require_user()
    s = Scans.own_scan(scan_id, me, allow_admin=False)
    if s is None or s["status"] != "ready" or s["current"] is None:
        return C.fail("Choose one of your rooms that is ready in 3D.")
    t = Homes._table("packs")
    if t is None:
        return C.fail(Homes.NEEDS_SCHEMA)
    rows = list(t.search(scan=s, owner=me))
    return C.ok(pack=_dict(rows[0], me, True) if rows else None, scan=dict(Homes._side(s, me, "o"), blur=Privacy.info(s)),
                free=not Lifetime.unlocked(me), count=len(t.search(owner=me)))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def make_pack(scan_id):
    me = C.require_user()
    C.lock(me)
    s = Scans.own_scan(scan_id, me, allow_admin=False)
    t = Homes._table("packs")
    if t is None:
        return C.fail(Homes.NEEDS_SCHEMA)
    if s is None or s["status"] != "ready" or s["current"] is None:
        return C.fail("Choose one of your rooms that is ready in 3D.")
    rows = list(t.search(scan=s, owner=me))
    if not rows:
        full, n = Lifetime.unlocked(me), len(t.search(owner=me))
        if n >= (MAX_PACKS if full else FREE_PACKS):
            return dict(C.fail("That's the limit of %d packages." % MAX_PACKS if full else
                               "Your first listing package is free. More are part of lifetime access."), locked=not full)
        rows = [t.add_row(owner=me, scan=s, token=C.new_token(), shared=False, title=s["title"], notes="", created=C.now(), updated=C.now())]
    return C.ok(pack=_dict(rows[0], me, True))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def save_pack_picture(pack_id, idx, image, caption="", n=None, key=""):
    """One picture as JPEG, with the version and the blurred spots it was taken with. A new picture has to be looked at again."""
    me = C.require_user()
    p = _mine(pack_id, me)
    if p is None or p["scan"] is None:
        return C.fail("This package doesn't exist, or it isn't yours.")
    if not isinstance(idx, (int, float)) or not 0 <= idx < MAX_PICS:
        return C.fail("A package holds up to %d pictures." % MAX_PICS)
    data = C.b64bytes(image, MAX_PIC_BYTES)
    if data is None or not data.startswith(b"\xff\xd8"):
        return C.fail("That picture didn't arrive whole. Please try again.")
    v = p["scan"]["current"]
    if v is None or n != v["n"] or (key or "") != Privacy.state(p["scan"])[2]:
        return C.fail("The room changed while the picture was taken. Reload the page and take it again.")
    idx = int(idx)
    old = app_tables.pack_pics.get(pack=p, idx=idx)
    vals = {"image": C.blob("image/jpeg", data, "picture-%d.jpg" % (idx + 1)), "caption": C.text(caption, 80), "looked": False,
            "n": n, "key": key or "", "created": C.now()}
    if old is not None:
        for k, x in vals.items():
            old[k] = x
    else:
        app_tables.pack_pics.add_row(pack=p, idx=idx, **vals)
    p["updated"] = C.now()
    return C.ok(pack=_dict(p, me, True))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def update_pack(pack_id, changes):
    """changes: title, notes, shared, looked {i, h (the stamp of the picture that was looked at), on}, caption {i, text}, drop (i),
    renew (True: a new link)."""
    me = C.require_user()
    p = _mine(pack_id, me)
    if p is None:
        return C.fail("This package doesn't exist, or it isn't yours.")
    changes = changes if isinstance(changes, dict) else {}
    if "title" in changes:
        title = C.text(changes["title"], 80)
        if len(title) < 2:
            return C.fail("Give the package a name (at least 2 characters).")
        p["title"] = title
    if "notes" in changes:
        p["notes"] = C.text(changes["notes"], 1500, multiline=True)
    for name in ("looked", "caption"):
        c = changes[name] if isinstance(changes.get(name), dict) else {}
        r = app_tables.pack_pics.get(pack=p, idx=c["i"]) if isinstance(c.get("i"), (int, float)) else None
        if r is None:
            continue
        if name == "caption":
            r["caption"] = C.text(c.get("text"), 80)
        elif C.stamp(r["created"]) != str(c.get("h")):
            return C.fail("That picture was taken again. Look at the new one.")
        else:
            r["looked"] = bool(c.get("on", True))
    if isinstance(changes.get("drop"), (int, float)):
        r = app_tables.pack_pics.get(pack=p, idx=changes["drop"])
        if r is not None:
            r.delete()
    if changes.get("renew"):
        p["token"] = C.new_token()
    if "shared" in changes:
        why = _problem(p) if changes["shared"] else None
        if why:
            return C.fail(why)
        p["shared"] = bool(changes["shared"])
    p["updated"] = C.now()
    return C.ok(pack=_dict(p, me, True))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def delete_pack(pack_id):
    p = _mine(pack_id, C.require_user())
    if p is not None:
        _delete(p)
    return C.ok()


# ------------------------------------------------------------------------------------------------ visitors
@anvil.server.callable
def get_shared_pack(token):
    if token == "example":
        return C.ok(pack=example_pack())
    p = _open(token)
    if p is None:
        return C.fail("This listing package isn't shared (any more), or the link is wrong.")
    return C.ok(pack=_dict(p, C.me(), False))


def example_pack():
    """The computer-made loft as a package; its pictures are taken in the visitor's browser."""
    s = Homes.example_scan("loft")
    return {"title": s["title"], "notes": "An example room, made on a computer. Yours comes from a walk with your phone.", "token": "example",
            "can_edit": False, "example": True, "author": "", "updated": None, "pictures": [], "agent": None, "brand": None,
            "scan": dict(s, notes="")}


@anvil.server.http_endpoint("/pack/:token/:i")
def pack_picture(token, i, t=None, **ignored):
    scope = C.ticket_scope("pack" + str(token)[:40], t)
    table = Homes._table("packs") if scope else None
    p = table.get(token=str(token)[:40]) if table is not None else None
    if p is None or (scope != "o" and (not p["shared"] or _problem(p))):
        return anvil.server.HttpResponse(403, "This picture isn't shared, or the link has expired. Reload the page.")
    r = app_tables.pack_pics.get(pack=p, idx=int(i)) if str(i).isdigit() else None
    if r is None:
        return anvil.server.HttpResponse(404, "Not found")
    res = anvil.server.HttpResponse(200, r["image"])
    res.headers["Content-Type"] = "image/jpeg"
    res.headers["Cache-Control"] = "private, max-age=3600"
    return res
