"""The home inventory: what stands in your rooms, with a picture, what it cost, the serial number and the receipt.

things = one row per belonging. Always private: no function here takes anything but the signed-in owner, nothing in Scans,
Share, Homes or Packs reads this table, and copies of a room start without it. When a room is deleted its things stay (with
`place`, the room's name), because the insurer still wants the list.
Pictures and receipts open with a pass made for the owner (scope "o" for "thing" + the row's own token).
"""
import datetime as dt

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import Homes
from . import Scans

MAX_THINGS, MAX_PHOTO, MAX_RECEIPT = 500, 500 * 1024, 900 * 1024


def _table():
    return Homes._table("things")


def _mine(row_id, me):
    return Homes._mine("things", row_id, me)


def _dict(r):
    t = C.ticket("thing" + r["token"], "o")
    url = "_/api/thing/%s/" % r["token"]
    h = C.stamp(r["updated"])
    s = r["scan"]
    return {"id": r.get_id(), "name": r["name"], "place": (s["title"] if s is not None else r["place"]) or "",
            "scan": s.get_id() if s is not None else None, "value": r["value"], "currency": r["currency"] or "",
            "serial": r["serial"] or "", "bought": r["bought"] or "", "note": r["note"] or "", "p": r["p"],
            "photo": "%sphoto?t=%s&h=%s" % (url, t, h) if r["photo"] is not None else None,
            "receipt": "%sreceipt?t=%s&h=%s" % (url, t, h) if r["receipt"] is not None else None,
            "receipt_name": r["receipt_name"] or ""}


@anvil.server.callable(require_user=True)
def get_things(scan_id=None):
    """All my things, or those of one room. rooms = where a new one can be."""
    me = C.require_user()
    t = _table()
    if t is None:
        return C.fail(Homes.NEEDS_SCHEMA)
    room = Scans.own_scan(scan_id, me, allow_admin=False) if scan_id else None
    if scan_id and room is None:
        return C.fail("That room doesn't exist any more, or it isn't yours.")
    find = {"owner": me}
    if room is not None:
        find["scan"] = room
    rows = t.search(tables.order_by("created", ascending=True), **find)
    rooms = [{"id": s.get_id(), "title": s["title"]} for s in
             app_tables.scans.search(tables.order_by("updated", ascending=False), owner=me, status="ready")]
    return C.ok(things=[_dict(r) for r in rows], rooms=rooms, room=Scans.detail(room, me) if room is not None else None, most=MAX_THINGS)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def save_thing(thing_id, values):
    """thing_id None = a new one. Only the fields that are sent change. photo: a JPEG or "" (remove); receipt: {data, name} or ""."""
    me = C.require_user()
    t = _table()
    if t is None:
        return C.fail(Homes.NEEDS_SCHEMA)
    v = values if isinstance(values, dict) else {}
    r = _mine(thing_id, me) if thing_id else None
    if thing_id and r is None:
        return C.fail("That thing isn't on your list any more.")
    new = {}
    if "name" in v or r is None:
        new["name"] = C.text(v.get("name"), 80)
        if not new["name"]:
            return C.fail("What is it? Give it a name.")
    for k, n in (("serial", 60), ("receipt_name", 80)):
        if k in v:
            new[k] = C.text(v[k], n)
    if "note" in v:
        new["note"] = C.text(v["note"], 500, multiline=True)
    if "value" in v:
        x = Scans._num(v["value"]) if v["value"] not in (None, "") else None
        if v["value"] not in (None, "") and (x is None or not 0 <= x < 1e8):
            return C.fail("Type the value as a number, like 450.")
        new["value"] = None if x is None else round(x, 2)
    if "currency" in v:
        cur = C.text(v["currency"], 3).upper()
        new["currency"] = cur if len(cur) == 3 and cur.isalpha() else ""
    if "bought" in v:
        try:
            new["bought"] = dt.date(*[int(x) for x in str(v["bought"]).split("-")]).isoformat() if v["bought"] else ""
        except (TypeError, ValueError):
            return C.fail("That date doesn't look right.")
    if "scan" in v:
        s = Scans.own_scan(v["scan"], me, allow_admin=False) if v["scan"] else None
        if v["scan"] and s is None:
            return C.fail("Choose one of your own rooms.")
        new.update(scan=s, place=s["title"] if s is not None else C.text(v.get("place"), 80))
        if r is not None and r["scan"] != s:
            new["p"] = None   # the spot belonged to the other room
    if "p" in v:
        new["p"] = Scans._point(v["p"])
    if "photo" in v:
        data = C.b64bytes(v["photo"], MAX_PHOTO) if v["photo"] else None
        if v["photo"] and (data is None or not data.startswith(b"\xff\xd8")):
            return C.fail("That picture couldn't be read. Try another one.")
        new["photo"] = C.blob("image/jpeg", data, "photo.jpg") if data else None
    if "receipt" in v:
        rec = v["receipt"] if isinstance(v["receipt"], dict) else {}
        data = C.b64bytes(rec.get("data"), MAX_RECEIPT) if rec.get("data") else None
        kind = None
        for magic, ctype, ext in ((b"\xff\xd8", "image/jpeg", "jpg"), (b"\x89PNG", "image/png", "png"), (b"%PDF-", "application/pdf", "pdf")):
            if data and data.startswith(magic):
                kind = (ctype, ext)
        if rec and kind is None:
            return C.fail("Use a photo (JPEG or PNG) or a PDF of the receipt, up to %d KB." % (MAX_RECEIPT // 1024))
        new["receipt"] = C.blob(kind[0], data, "receipt." + kind[1]) if kind else None
        new["receipt_name"] = C.text(rec.get("name"), 80) if kind else ""
    new["updated"] = C.now()
    if r is None:
        C.lock(me)
        if len(t.search(owner=me)) >= MAX_THINGS:
            return C.fail("The list holds up to %d things." % MAX_THINGS)
        r = t.add_row(owner=me, token=C.new_token(), created=C.now(), **new)
    else:
        r.update(**new)
    return C.ok(thing=_dict(r))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def delete_thing(thing_id):
    r = _mine(thing_id, C.require_user())
    if r is not None:
        r.delete()
    return C.ok()


def forget(scan):
    """The room is being deleted: its things stay on the list, with the room's name."""
    t = _table()
    for r in list(t.search(scan=scan)) if t is not None else []:
        r.update(scan=None, place=scan["title"], p=None)


@anvil.server.http_endpoint("/thing/:token/:what")
def thing_file(token, what, t=None, **ignored):
    token = str(token)[:40]
    table = _table() if C.ticket_scope("thing" + token, t) == "o" else None
    r = table.get(token=token) if table is not None else None
    m = r[what] if r is not None and what in ("photo", "receipt") else None
    if m is None:
        return anvil.server.HttpResponse(403, "This file is private, or the link has expired. Reload the page.")
    res = anvil.server.HttpResponse(200, m)
    res.headers["Content-Type"] = m.content_type
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Cache-Control"] = "private, max-age=3600"
    return res
