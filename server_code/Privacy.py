"""Privacy blur: what the owner marked in a room (faces, papers, screens) never reaches anybody else.

The marks are balls in the 3D model, kept per version in scans.extras["blur"]:
    {"v": {"<version n>": [{id, p: [x, y, z] (the file's own coordinates), r (file units), kind}]}, "looked": [n, ...], "frames": bool}
looked = versions the owner has gone through and called fine; frames = every camera picture has been looked at.

Visitors get copies with the colours inside every ball smeared into a few flat patches: scan_versions.safe_cloud / safe_mesh /
safe_mini, made here on the server from the original, the first time one is needed. The copy's file name carries the key of
the marks it was made with, so a changed mark makes a new copy. The original only opens with the owner's own pass (scope "o"
in C.ticket); Files.py asks this module on every download, whatever address was used.

Fails closed: a new version of a room that had marks (processed again, or another version chosen) is not shown to visitors
until the owner has looked at it ("redo"), because the marks would sit in the wrong place.

Camera pictures (scan_frames): look = "ok" (nothing to hide) | "safe" (the blurred copy in `safe` is what visitors get) |
"out" (left out) | None (not looked at). Visitors never get a picture nobody looked at.

Example rooms are public files that were made on a computer: there the browser does the smearing (LS.Viewer.blur).
"""
import hashlib
import json
import re
import struct

import anvil.server
import anvil.tables as tables
from anvil.tables import TransactionConflict, app_tables

from . import common as C
from . import Minis

KINDS = ("face", "paper", "screen", "other")
MAX_MARKS = 60
CHECKING = "The owner is checking this room again before sharing it. Please try later."


# ------------------------------------------------------------------------------------------------ the marks
def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) < 10000 else None


def clean_marks(items):
    out = []
    for i, m in enumerate((items if isinstance(items, list) else [])[:MAX_MARKS]):
        p = m.get("p") if isinstance(m, dict) else None
        p = [_f(x) for x in p] if isinstance(p, (list, tuple)) and len(p) == 3 else [None]
        if None in p:
            continue
        r = _f(m.get("r")) or 0.2
        out.append({"id": C.item_id(m.get("id"), i), "p": [round(x, 4) for x in p], "r": round(max(0.03, min(3.0, r)), 4),
                    "kind": m.get("kind") if m.get("kind") in KINDS else "other"})
    return out


def book(scan):
    b = C.extras_of(scan).get("blur")
    b = dict(b) if isinstance(b, dict) else {}
    b["v"] = dict(b["v"]) if isinstance(b.get("v"), dict) else {}
    b["looked"] = [n for n in b["looked"] if isinstance(n, (int, float))] if isinstance(b.get("looked"), list) else []
    return b


def key_of(marks):
    if not marks:
        return ""
    return hashlib.sha1(json.dumps([[m["p"], m["r"]] for m in marks], sort_keys=True).encode("utf-8")).hexdigest()[:12]


def state(scan):
    """(state, marks, key) of the version in use: "none" nothing marked, "ok" marked, "redo" an earlier version was marked
    and nobody has looked at this one yet."""
    v, b = scan["current"], book(scan)
    n = str(int(v["n"])) if v is not None else "0"
    marks = clean_marks(b["v"].get(n))
    if marks:
        return "ok", marks, key_of(marks)
    if n not in b["v"] and int(n) not in b["looked"] and (b.get("had") or any(b["v"].values())):
        return "redo", [], "redo"
    return "none", [], ""


def visible(scan):
    """May visitors see this room at all right now? (Whether it is shared is asked elsewhere.)"""
    return state(scan)[0] != "redo"


def forget_version(scan, n):
    """A version is deleted. Its number can come back, its marks must not; that there were some is remembered."""
    b, n = book(scan), int(n)
    if str(n) in b["v"] or n in b["looked"]:
        if b["v"].pop(str(n), None):
            b["had"] = True
        b["looked"] = [x for x in b["looked"] if x != n]
        C.set_extras(scan, blur=b)


def frames_done(scan):
    return bool(book(scan).get("frames"))


# ------------------------------------------------------------------------------------------------ smearing a PLY file
def smear(data, marks):
    """PLY bytes -> the same file with the colours inside the marks smeared into flat patches. None if it can't be read
    (then visitors get nothing, never the original)."""
    end = data.find(b"end_header")
    if end < 0 or end > 8000:
        return None
    start = data.index(b"\n", end) + 1
    head = data[:end].decode("ascii", "replace")
    first = re.search(r"element\s+(\w+)\s+(\d+)([\s\S]*?)(?=element\s|$)", head)
    if "binary_little_endian" not in head or not first or first.group(1) != "vertex":
        return None
    n, props = int(first.group(2)), re.findall(r"property\s+(\w+)\s+(\w+)", first.group(3))
    if any(t not in Minis.TYPES for t, _ in props):
        return None
    names = [p for _, p in props]
    if not all(c in names for c in "xyz"):
        return None
    colours = [i for i, (t, p) in enumerate(props) if p not in ("x", "y", "z", "nx", "ny", "nz")]
    if not colours:
        return bytes(data)          # no colour, nothing to read off it
    if any(c not in names for c in ("red", "green", "blue")) or any(Minis.TYPES[props[i][0]] != "B" for i in colours):
        return None
    codes = [Minis.TYPES[t] for t, _ in props]
    st = struct.Struct("<" + "".join(codes))
    offs, o = [], 0
    for c in codes:
        offs.append(o)
        o += struct.calcsize("<" + c)
    n = min(n, (len(data) - start) // st.size)
    ix, iy, iz = names.index("x"), names.index("y"), names.index("z")
    g = max(0.25, max(m["r"] for m in marks))
    near = {}                       # coarse cell -> the marks that reach into it
    for j, m in enumerate(marks):
        lo = [int((c - m["r"]) // g) for c in m["p"]]
        hi = [int((c + m["r"]) // g) for c in m["p"]]
        for a in range(lo[0], hi[0] + 1):
            for b in range(lo[1], hi[1] + 1):
                for c in range(lo[2], hi[2] + 1):
                    near.setdefault((a, b, c), []).append(j)
    out = bytearray(data)
    patches = {}
    view = memoryview(data)[start:start + n * st.size]
    for i, row in enumerate(st.iter_unpack(view)):
        x, y, z = row[ix], row[iy], row[iz]
        try:
            hit = near.get((int(x // g), int(y // g), int(z // g)))
        except (ValueError, OverflowError):   # a broken point (not a number)
            continue
        if hit is None:
            continue
        for j in hit:
            m = marks[j]
            p, r = m["p"], m["r"]
            if (x - p[0]) ** 2 + (y - p[1]) ** 2 + (z - p[2]) ** 2 <= r * r:
                s = r / 1.4
                patches.setdefault((j, int((x - p[0]) // s), int((y - p[1]) // s), int((z - p[2]) // s)), []).append((i, row))
                break
    for pts in patches.values():
        for k in colours:
            mean = sum(row[k] for _, row in pts) // len(pts)
            for i, _ in pts:
                out[start + i * st.size + offs[k]] = mean
    return bytes(out)


def _kept(ver, col, name):
    """The stored copy if it was made with today's marks; (copy or None, does the column exist)."""
    try:
        m = ver[col]
    except TransactionConflict:
        raise
    except Exception as e:  # the column isn't in the database yet: the copy is made each time
        print("%s not read: %r" % (col, e))
        return None, False
    return (m if m is not None and m.name == name else None), True


def safe_file(scan, ver, what):
    """What a visitor gets for cloud, mesh or mini of this version (Media), or None. Never the original while marks exist."""
    kind, marks, key = state(scan)
    if kind == "redo" or ver is None:
        return None
    if not marks:
        return Minis.of_version(ver) if what == "mini" else ver[what]
    ext = "bin" if what == "mini" else "ply"
    name = "%s-%s.%s" % (what, key, ext)
    kept, can_keep = _kept(ver, "safe_" + what, name)
    if kept is not None:
        return kept
    if what == "mini":
        src = safe_file(scan, ver, "cloud") or safe_file(scan, ver, "mesh")
        data = Minis.build(src.get_bytes()) if src is not None else None
    else:
        data = smear(ver[what].get_bytes(), marks) if ver[what] is not None else None
    if data is None:
        return None
    m = C.blob("application/octet-stream", data, name)
    if can_keep:
        ver["safe_" + what] = m
    return m


# ------------------------------------------------------------------------------------------------ what the owner does
def _own(scan_id, me):
    s = C.row_by_id(app_tables.scans, scan_id)
    return s if s is not None and s["owner"] == me else None


def _changed(s, b):
    """New marks or a fresh look: the card's picture was drawn from the old ones, so it goes."""
    if not C.set_extras(s, blur=b):
        return C.fail(C.NEEDS_EXTRAS)
    s["updated"] = C.now()
    return None


def info(scan):
    kind, marks, key = state(scan)
    b, v = book(scan), scan["current"]
    n = int(v["n"]) if v is not None else 0
    return {"state": kind, "marks": marks, "key": key, "n": n, "looked": n in b["looked"], "frames_done": bool(b.get("frames"))}


@anvil.server.callable(require_user=True)
@tables.in_transaction
def change_mark(scan_id, op, item):
    """op: "put" (new, or changed by id) or "del". One mark at a time, so two open tabs can't undo each other."""
    s = _own(scan_id, C.require_user())
    if s is None or s["current"] is None:
        return C.fail("You can only change your own rooms.")
    b, n = book(s), str(int(s["current"]["n"]))
    marks = clean_marks(b["v"].get(n))
    new = clean_marks([item])
    if op == "del":
        gone = item.get("id") if isinstance(item, dict) else None
        marks = [m for m in marks if m["id"] != gone]
    elif op == "put" and new:
        if new[0]["id"] in [m["id"] for m in marks]:
            marks = [new[0] if m["id"] == new[0]["id"] else m for m in marks]
        elif len(marks) >= MAX_MARKS:
            return C.fail("A room can have up to %d blurred spots. Make one bigger, or cut that part out in Studio." % MAX_MARKS)
        else:
            marks = marks + new
    else:
        return C.fail("That spot can't be blurred. Tap right on the room.")
    b["v"][n] = marks
    s["thumb"] = None
    return _changed(s, b) or C.ok(blur=info(s))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def looked_at_room(scan_id, n):
    """The owner has gone through this version and says it can be shown to others."""
    s = _own(scan_id, C.require_user())
    if s is None or s["current"] is None:
        return C.fail("You can only change your own rooms.")
    if n != s["current"]["n"]:
        return C.fail("The room has changed since. Reload the page and look again.")
    b, now_n = book(s), int(s["current"]["n"])
    b["v"].setdefault(str(now_n), [])
    if now_n not in b["looked"]:
        b["looked"] = (b["looked"] + [now_n])[-40:]
    return _changed(s, b) or C.ok(blur=info(s))


def _look(row):
    try:
        return row["look"]
    except TransactionConflict:
        raise
    except Exception as e:
        print("look not read: %r" % (e,))
        return None


@anvil.server.callable(require_user=True)
def get_pictures(scan_id):
    """The camera pictures of a room for the check page: [{i, look}] in order."""
    me = C.require_user()
    s = _own(scan_id, me)
    if s is None:
        return C.fail("You can only check your own rooms.")
    rows = app_tables.scan_frames.search(tables.order_by("idx", ascending=True), scan=s)
    base = "_/api/file/%s/frame?t=%s" % (s["token"], C.ticket(s["token"], "o"))
    return C.ok(title=s["title"], url=base, blur=info(s), pictures=[{"i": int(r["idx"]), "look": _look(r)} for r in rows])


@anvil.server.callable(require_user=True)
@tables.in_transaction
def look_pictures(scan_id, items):
    """items: up to 40 of {i, look: "ok" | "safe" | "out", image (the blurred JPEG for "safe")}."""
    me = C.require_user()
    s = _own(scan_id, me)
    if s is None:
        return C.fail("You can only check your own rooms.")
    for it in (items if isinstance(items, list) else [])[:40]:
        if not isinstance(it, dict) or it.get("look") not in ("ok", "safe", "out") or not isinstance(it.get("i"), (int, float)):
            return C.fail("That picture couldn't be saved. Reload the page and try again.")
        row = app_tables.scan_frames.get(scan=s, idx=it["i"])
        if row is None:
            continue
        safe = None
        if it["look"] == "safe":
            data = C.b64bytes(it.get("image"), 700 * 1024)
            if data is None or not data.startswith(b"\xff\xd8"):
                return C.fail("The blurred picture didn't arrive whole. Please try again.")
            safe = C.blob("image/jpeg", data, "safe-%04d.jpg" % int(it["i"]))
        try:
            row.update(look=it["look"], safe=safe)
        except TransactionConflict:
            raise
        except Exception as e:
            print("look not saved: %r" % (e,))
            return C.fail("This needs a quick update in the Anvil editor first (accept the new columns). Please try again later.")
    return C.ok()


@anvil.server.callable(require_user=True)
@tables.in_transaction
def pictures_done(scan_id, done=True):
    """Every picture has been looked at (checked here, not taken on trust), or start over (done = False)."""
    s = _own(scan_id, C.require_user())
    if s is None:
        return C.fail("You can only check your own rooms.")
    b = book(s)
    if done:
        rows = list(app_tables.scan_frames.search(scan=s))
        left = len([r for r in rows if _look(r) not in ("ok", "safe", "out")])
        if left or not rows:
            return C.fail("%d pictures haven't been looked at yet." % left if left else "This room has no camera pictures.")
    b["frames"] = bool(done)
    return _changed(s, b) or C.ok(blur=info(s))


def frame_for(row, owner):
    """The picture behind one frame address: the original for the owner, for everybody else only what was looked at."""
    if row is None:
        return None
    if owner:
        return row["image"]
    look = _look(row)
    return row["image"] if look == "ok" else row["safe"] if look == "safe" else None


@anvil.server.callable(require_user=True)
def make_safe_copies(scan_id):
    """Make the blurred copies now, so the first visitor doesn't wait for them."""
    s = _own(scan_id, C.require_user())
    if s is None:
        return C.fail("You can only change your own rooms.")
    v = s["current"]
    if v is not None and not v["asset"] and state(s)[1]:
        for what in ("cloud", "mesh", "mini"):
            if v["mesh"] is None and what == "mesh":
                continue
            if safe_file(s, v, what) is None:
                return C.fail("The blurred copy couldn't be made, so visitors don't see this room. Try fewer or smaller spots.")
    return C.ok()
