"""Logsteps' JavaScript engines (theme/assets/ls-*.js, window.LS) seen from Python.

The engines draw and run the 3D rooms (three.js viewer, measuring, replay, pins), the camera walk (Capture) and the
desktop editor (Studio). Python reaches them only through this module and two components:

    ls.setup()               once at start-up: the server bridge (UI.api in the engines) and LS.host (toasts, yes/no)
    Components/Viewer        the 3D view + its control bar on the scan and share pages (LS.mountView)
    Components/Screen        a whole editor engine (capture, studio) mounted into a page (UI.mountScreen)
    ls.room_art(seed)        the isometric room drawing shown on cards without a picture (SVG text)
    ls.py_value / js_value   JS <-> plain Python
Room types, badges and number formats used by the Forms live here too (same words as the old pages).
"""
import json

import anvil
import anvil.js
import anvil.server
from anvil import confirm
from anvil.js import window

from . import router, state

LS = window.LS
UI = window.UI
NULL = anvil.js.call(window.Function("return null"))  # "no JS object yet", typed for the validator

ROOMS = [("living", "Living room"), ("kitchen", "Kitchen"), ("bedroom", "Bedroom"), ("office", "Office"),
         ("bathroom", "Bathroom"), ("hallway", "Hallway"), ("studio", "Studio"), ("shop", "Shop or café"),
         ("outdoor", "Outdoors"), ("other", "Other")]
ROOM_LABEL = dict(ROOMS)
QUALITY = [("Fast", "fast"), ("Balanced", "balanced"), ("Detailed", "detailed")]
# status badge: (text, icon, role)
STATUS = {"capturing": ("Upload unfinished", "upload", "badge-warn"), "queued": ("In the queue", "clock", "badge"),
          "processing": ("Processing", "cpu", "badge-brand"), "failed": ("Didn't work", "info", "badge-bad")}
VIS = {"public": ("Public", "globe", "badge-accent"), "link": ("Link", "link", "badge"), "private": ("Private", "lock", "badge")}


def py_value(x):
    """JS -> plain Python (dicts, lists, str, numbers). None stays None."""
    if x is None:
        return None
    return json.loads(window.JSON.stringify(x))


def js_value(x):
    """Python -> a real JS object (not a proxy of a Python dict)."""
    return window.JSON.parse(json.dumps(x))


def room_art(seed):
    return str(LS.roomArt(str(seed or "x")))


def fmt_num(n):
    return "{:,}".format(int(n or 0))


def fmt_big(n):
    n = int(n or 0)
    if n > 999999:
        return "%.1fM" % (n / 1e6)
    if n > 999:
        return "%dk" % round(n / 1000)
    return str(n)


def status_badge(scan):
    """(text, icon, role) for a scan on its way or failed, else None."""
    return STATUS.get(scan.get("status") or "")


def vis_badge(visibility):
    return VIS.get(visibility or "private", VIS["private"])


def badge_html(info):
    """A small badge as HTML (inside cards: the picture's corners). info = (text, icon, role)."""
    text, icon, role = info
    return '<span class="ui-badge %s"><i class="ic ic-%s"></i>%s</span>' % (role.replace("badge-", "").replace("badge", ""), icon,
                                                                         str(UI.esc(text)))


def fmt_date(iso):
    """'2026-11-02T...' -> '2 Nov 2026'."""
    if not iso:
        return ""
    return "%s %s" % (state.short_date(iso), iso[:4])


def units():
    """'m' or 'ft' (the m | ft-in switch, remembered per browser: LS.units in ls-viewer.js)."""
    return "ft" if str(LS.units or "m") == "ft" else "m"


def set_units(u):
    LS.setUnits("ft" if u == "ft" else "m")


def fmt_m(x):
    """A room size in the chosen units: '4.80' (metres; the page shows the unit beside it) or '15′ 9″'."""
    return str(LS.fmtDim(float(x or 0)))


def fmt_len(x):
    """A length with its unit: '2.14 m', '45 cm' or '7′ ½″'."""
    return str(LS.fmtLen(float(x or 0)))


def fmt_area(a):
    return str(LS.fmtArea(float(a or 0)))


def fmt_box(w, d, h=None):
    return str(LS.fmtBox(w, d, h))


def dim_unit(word):
    """The caption under a size box: 'wide · m' (metres) or 'wide' (feet and inches carry their marks)."""
    return word + " · m" if units() == "m" else word


def measure_rows(scan, can_edit):
    """Items/MeasureRow items for the Measurements card: saved measurements (each with how far it may be off), kept furniture
    boxes, then the doorways of the way in."""
    k, src = float(scan.get("scale_k") or 1), scan.get("scale_source") or "estimated"
    rows = []
    for i, m in enumerate(scan.get("measures") or []):
        a, b = m.get("a") or [0, 0, 0], m.get("b") or [0, 0, 0]
        raw = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5
        rows.append({"kind": "measure", "id": m.get("id"), "i": i, "label": m.get("label") or "", "text": str(LS.fmtPm(raw * k, src)),
                     "can_edit": can_edit, "raw": raw * k})
    for i, f in enumerate(scan.get("fits") or []):
        rows.append({"kind": "fit", "id": f.get("id"), "i": i, "label": f.get("label") or "Box",
                     "text": fmt_box(f.get("w"), f.get("d"), f.get("h")), "can_edit": can_edit})
    for i, d in enumerate(scan.get("doors") or []):
        rows.append({"kind": "door", "id": d.get("id"), "i": i, "label": d.get("label") or DOOR_NAMES.get(d.get("kind") or "", "Doorway"),
                     "text": door_size(d, k, src), "can_edit": can_edit})
    return rows


DOOR_NAMES = {"door": "Doorway", "hall": "Hallway", "turn": "Hallway corner"}


def door_size(d, k, src):
    """'82 cm wide, 2.03 m high' as typed from a tape measure, '81 cm ± 9 cm wide' when it was marked in the scan."""
    w = LS.doorWidth(js_value(d), k, src)
    text = fmt_len(w[0]) + ("" if d.get("w") else " " + str(LS.fmtTol(w[1])))
    if d.get("w2"):
        text += " into " + fmt_len(d["w2"])
    return text + " wide" + (", %s high" % fmt_len(d["h"]) if d.get("h") else "")


# ---------------------------------------------------------------- server calls for the engines (UI.api)
def _bridge(kind, payload_json):
    """Called from JS. Always returns a JSON string: {"result": ...} or {"error": ...}."""
    p = json.loads(payload_json) if payload_json else {}
    try:
        if kind == "call":
            call = anvil.server.call_s if p.get("quiet") else anvil.server.call
            return json.dumps({"result": call(p["fn"], *(p.get("args") or []))})
        return json.dumps({"error": "Unknown request: %s" % kind})
    except Exception as e:
        kind_of = type(e).__name__  # (some of Anvil's exception classes aren't in the validator's stubs)
        if kind_of == "SessionExpiredError":
            return json.dumps({"error": "Your session expired. Reload the page and sign in again.", "reload": True})
        if kind_of == "AppOfflineError":
            return json.dumps({"error": "You seem to be offline. Check your connection and try again."})
        if kind_of == "PermissionDenied":
            return json.dumps({"error": str(e) or "You don't have access to that.", "denied": True})
        print("bridge %s %s failed: %r" % (kind, p.get("fn", ""), e))
        return json.dumps({"error": "Something went wrong. Please try again.", "detail": repr(e)[:300]})


# ---------------------------------------------------------------- LS.host: what the engines ask Python to show
def _toast(message, kind=""):
    state.toast(message, kind or None)


def _confirm(options_json):
    o = json.loads(options_json or "{}")
    return bool(confirm(o.get("text") or "", title=o.get("title") or "Are you sure?",
                        buttons=[(o.get("cancel") or "Cancel", False), (o.get("ok") or "OK", True)], role="app-dialog"))


def _go(target_hash):
    router.show()


def setup():
    window.LS_BRIDGE = _bridge
    LS.host = js_value({})
    for name, fn in (("toast", _toast), ("confirm", _confirm), ("go", _go)):
        LS.host[name] = fn


def set_me(me):
    """The engines read UI.me (Studio checks who owns a room)."""
    UI.me = js_value(me) if me else None


def ask(text, title, ok, danger=False):
    """Yes/no in the app's dialog look."""
    return bool(confirm(text, title=title, buttons=[("Cancel", False), (ok, True)], role="app-dialog"))


def call_or_offer(fn, *args):
    """A server call that may say "that's part of lifetime access" (locked: True): shows the offer then, or the message
    as a toast. Returns the reply, or None when it didn't work."""
    r = anvil.server.call(fn, *args)
    if isinstance(r, dict) and r.get("ok") is False:
        show_problem(r)
        return None
    return r


def may_share(scan):
    """Before the first time others can see a room: has the owner looked for faces, papers and screens? True = go on."""
    if scan.get("checked") or scan.get("source") == "sample":
        return True
    answer = confirm("Others will be able to walk through this room. Look for faces, letters and screens first: you can blur them. "
                     "We help you search, but we don't find everything.", title="Have you looked for private things?",
                     buttons=[("Cancel", None), ("Share without looking", True), ("Look now", False)], role="app-dialog")
    if answer is False:
        router.go("privacy", scan["id"])
    return bool(answer)


def show_problem(r):
    """The server said no: the reason, and the offer when it is part of lifetime access."""
    if r.get("locked"):
        from . import lifetime
        state.toast(r.get("error") or "")
        lifetime.offer()
    else:
        state.toast(r.get("error") or "That didn't work.", "error")


def csv_text(rows):
    """Rows of values -> CSV text for a spreadsheet. A cell somebody typed that starts like a formula gets a ' in front, so
    opening the file can't run it."""
    out = []
    for row in rows:
        cells = []
        for v in row:
            if isinstance(v, (int, float)):
                cells.append(str(v))
                continue
            text = str(v if v is not None else "")
            if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
                text = "'" + text
            cells.append('"' + text.replace('"', '""') + '"')
        out.append(",".join(cells))
    return "\r\n".join(out) + "\r\n"


def copy_link(url):
    if LS.copy(url):
        state.toast("Link copied", "ok")
    else:
        state.toast(url)


def page_url(hash_text):
    return str(window.location.origin) + str(window.location.pathname) + hash_text


def busy_frame():
    """Let the page draw before a long piece of work (a picture, a sheet)."""
    LS.nextFrame()


def size_line(scan):
    """'4.80 × 6.20 × 2.60 m high' for a room card with a size, or ''."""
    s = scan.get("size")
    return fmt_box(s[0], s[1], s[2]) if s else ""
