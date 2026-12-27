"""Scans: a member's rooms. Capture (frames in), status, the scan page, versions, sharing settings, uploads.

Life of a scan (scans.status):
  capturing  the browser is sending frames (create_scan -> add_frames ... -> finish_capture)
  queued     waiting for the scan station (server_code/Station.py), which runs lingbot-map on a GPU
  processing the station has it; stage + progress say where it is
  ready      it has a current version (scan_versions: cloud = points, mesh = optional surface)
  failed     the station gave up (error says why); reprocess() queues it again if the frames are still there

Files never travel through server calls as Media: the pages get signed links to Files.py (C.ticket).
"""
import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import DemoData
from . import Privacy

MAX_FRAMES = 600
MAX_FRAME_BYTES = 700 * 1024
MAX_PART_BYTES = 900 * 1024        # one upload part (base64 from the browser is about 1.2 MB)
MAX_MODEL_BYTES = 80 * 1024 * 1024
QUALITY = {"fast": "Fast", "balanced": "Balanced", "detailed": "Detailed"}
STATION_ONLINE_SECONDS = 150
# The station scales every room as if the phone was held at this height (station/logsteps_station.py EYE_HEIGHT).
# Sizes are corrected without touching the stored geometry: a factor in the current version's stats.
#   stats["kh"]  from the phone height given at capture (capture["held"] / STATION_EYE), set when the station delivers
#   stats["k"] + stats["ref"] {label, real, raw}  "It's really..." on the scan page (raw = the length in the file)
# Studio bakes the factor into the points when it saves a version (clean_stats drops k/kh there).
STATION_EYE = 1.4
K_MIN, K_MAX = 0.5, 2.0
MAX_MEASURES, MAX_FITS, MAX_DOORS, MAX_PINS = 40, 20, 20, 60


# ----------------------------------------------------------------------------------------------- shared views
def file_url(scan, what, extra="", scope="s"):
    return "_/api/file/%s/%s?t=%s%s" % (scan["token"], what, C.ticket(scan["token"], scope), extra)


def share_of(scan):
    """What the owner picked for people with the link: {footage, preview, search, agent (their card), listing (a link)}.
    Footage (the camera pictures, only after every one was looked at: Privacy.py) and search engines are off until chosen; the link preview is on for public rooms only, unless the owner says otherwise."""
    x = extras_of(scan).get("share")
    x = x if isinstance(x, dict) else {}
    public = scan["visibility"] == "public"
    return {"footage": bool(x.get("footage") and Privacy.frames_done(scan)), "preview": bool(x.get("preview", public)),
            "search": bool(public and x.get("search")), "agent": bool(x.get("agent")), "listing": x.get("listing") or ""}


def scope_for(scan, me):
    return "o" if me is not None and (scan["owner"] == me or C.is_admin(me)) else "s"


def version_urls(scan, v, scope="s"):
    if v is None:
        return None, None
    key = Privacy.state(scan)[2] if scope != "o" else ""
    if key and not v["asset"] and not v["mesh_asset"]:   # another address for another blur, so no old copy is reused
        return tuple(file_url(scan, what, "&v=%d&b=%s" % (v["n"], key), scope) if v[what] else None for what in ("cloud", "mesh"))
    cloud = ("_/theme/" + v["asset"]) if v["asset"] else (file_url(scan, "cloud", "&v=%d" % v["n"], scope) if v["cloud"] else None)
    mesh = ("_/theme/" + v["mesh_asset"]) if v["mesh_asset"] else (file_url(scan, "mesh", "&v=%d" % v["n"], scope) if v["mesh"] else None)
    return cloud, mesh


def mini_url(scan, scope="s"):
    """The small copy of the room (Minis.py: about 9,000 points, 80 KB) for the 3D models on Home and in homes."""
    v = scan["current"]
    if v is None:
        return None
    if v["asset"]:
        return "_/theme/" + v["asset"].replace(".ply", "-mini.bin")
    key = Privacy.state(scan)[2]
    return file_url(scan, "mini", "&v=%d%s" % (v["n"], "&b=" + key if key else ""), scope) if v["cloud"] or v["mesh"] else None


def thumb_url(scan, scope="s"):
    if scan["thumb"] is not None:
        return file_url(scan, "thumb", "&h=" + C.stamp(scan["updated"]), scope)
    if scan["thumb_asset"]:
        return "_/theme/" + scan["thumb_asset"]
    return None


def cover_url(scan, scope="s"):
    """A picture from the camera, as it was taken: only for the owner."""
    if scan["cover"] is None or scope != "o":
        return None
    return file_url(scan, "cover", "", scope)


def station_state():
    st = C.get_setting("station") or {}
    seen = st.get("seen")
    online = False
    if seen:
        try:
            import datetime as dt
            online = (C.now() - dt.datetime.fromisoformat(seen)).total_seconds() < STATION_ONLINE_SECONDS
        except Exception:
            online = False
    return {"online": online, "seen": seen, "name": st.get("name") or "", "gpu": st.get("gpu") or "",
            "queue": len(app_tables.scans.search(status="queued")), "busy": len(app_tables.scans.search(status="processing"))}


COACH = ("fast", "dark", "blur", "round", "ends", "redone")


def _num(x):
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) < 1e9 else None


def clean_ref(ref):
    """The reference behind a size fix: {label, real, raw} (metres), or None."""
    ref = ref if isinstance(ref, dict) else {}
    real, raw = _num(ref.get("real")), _num(ref.get("raw"))
    if not real or not raw or real <= 0 or raw <= 0:
        return None
    return {"label": C.text(ref.get("label"), 40) or "a length you measured", "real": round(real, 4), "raw": round(raw, 4)}


def scale_info(scan, stats):
    """(k, source, ref) for a scan's current version: k multiplies every length in the file."""
    k, source, ref = 1.0, scan["scale_source"] or "estimated", None
    kh = _num(stats.get("kh"))
    if kh and K_MIN <= kh <= K_MAX:
        k, source = kh, "height"
        ref = {"label": "your phone height", "real": round(kh * STATION_EYE, 3), "raw": STATION_EYE}
    kk = _num(stats.get("k"))
    if kk and K_MIN <= kk <= K_MAX:
        k, source, ref = kk, "phone", clean_ref(stats.get("ref"))
    return k, source, ref


extras_of, set_extras = C.extras_of, C.set_extras


def card(scan, me=None, scope=None):
    scope = scope or scope_for(scan, me)
    seen = Privacy.info(scan) if scope == "o" else None
    v = scan["current"]
    stats = (v["stats"] if v is not None else None) or {}
    k, _, _ = scale_info(scan, stats)
    size = stats.get("size")
    if isinstance(size, list) and len(size) == 3 and k != 1:
        size = [round(float(x) * k, 3) for x in size]
    area = stats.get("area")
    if area is not None and k != 1:
        area = round(float(area) * k * k, 1)
    return {"id": scan.get_id(), "token": scan["token"], "title": scan["title"], "room": scan["room"] or "other",
            "room_label": C.ROOMS.get(scan["room"] or "other", "Other"), "status": scan["status"], "stage": scan["stage"] or "",
            "progress": scan["progress"] or 0, "visibility": scan["visibility"] or "private", "source": scan["source"] or "capture",
            "created": C.iso(scan["created"]), "updated": C.iso(scan["updated"]), "frames": scan["frame_count"] or 0,
            "points": stats.get("points") or 0, "faces": stats.get("faces") or 0, "size": size,
            "area": area, "has_mesh": bool(v is not None and (v["mesh"] or v["mesh_asset"])),
            "thumb": thumb_url(scan, scope), "cover": cover_url(scan, scope), "mini": mini_url(scan, scope),
            "scale_k": k, "hearts": scan["hearts"] or 0, "views": scan["views"] or 0,
            "author": C.public_name(scan["owner"]), "demo": bool(scan["is_demo"]),
            "mine": me is not None and scan["owner"] == me,
            "checked": seen is not None and (seen["state"] == "ok" or seen["looked"]), "closed": seen is not None and seen["state"] == "redo"}


def versions_of(scan):
    return list(app_tables.scan_versions.search(tables.order_by("n", ascending=False), scan=scan))


def detail(scan, me, shared=False, scope=None):
    scope = scope or scope_for(scan, me)
    d = card(scan, me, scope)
    v = scan["current"]
    cloud, mesh = version_urls(scan, v, scope)
    share = share_of(scan)
    can_edit = me is not None and (scan["owner"] == me or (C.is_admin(me) and not shared))
    k, source, ref = scale_info(scan, (v["stats"] if v is not None else None) or {})
    ex = extras_of(scan)
    d.update({"notes": scan["notes"] or "", "error": scan["error"] or "", "path": scan["path"] or [],
              "annotations": clean_annotations(scan["annotations"]), "scale_source": source, "scale_k": k, "scale_ref": ref,
              "measures": clean_measures(ex.get("measures")), "fits": clean_fits(ex.get("fits")), "doors": clean_doors(ex.get("doors")),
              "can_edit": bool(can_edit),
              "model": {"cloud": cloud, "mesh": mesh, "n": v["n"] if v is not None else None,
                        "stats": (v["stats"] if v is not None else None) or {}},
              "frames_url": file_url(scan, "frame", "", scope) if (scan["frame_count"] or 0) and (scope == "o" or share["footage"]) else None})
    if scope == "o":
        d.update({"settings": scan["settings"] or {}, "process_ms": scan["process_ms"], "capture": scan["capture"] or {},
                  "share": share, "blur": Privacy.info(scan)})
    elif v is not None and v["asset"]:
        d["smear"] = Privacy.state(scan)[1]   # an example room: a public file, so the browser smears it
    if can_edit and not shared:
        d["versions"] = [{"n": x["n"], "source": x["source"], "note": x["note"] or "", "created": C.iso(x["created"]),
                          "author": C.public_name(x["author"]), "stats": x["stats"] or {}, "current": v is not None and x == v,
                          "has_mesh": bool(x["mesh"] or x["mesh_asset"])} for x in versions_of(scan)]
        d["share_url_part"] = "#s/" + scan["token"]
    if scan["status"] in ("queued", "processing"):
        d["station"] = station_state()
        if scan["status"] == "queued":
            ahead = [s for s in app_tables.scans.search(status="queued") if s["created"] and scan["created"] and s["created"] < scan["created"]]
            d["queue_position"] = len(ahead) + 1
        from . import Estimates
        d["estimate"] = Estimates.for_scan(scan)
    return d


def own_scan(scan_id, me, allow_admin=True):
    s = C.row_by_id(app_tables.scans, scan_id)
    if s is None:
        return None
    if s["owner"] == me or (allow_admin and C.is_admin(me)):
        return s
    return None


def touch(scan):
    scan["updated"] = C.now()


# ----------------------------------------------------------------------------------------------- the library
@anvil.server.callable(require_user=True)
def get_library():
    me = C.require_user()
    DemoData.ensure_loaded()
    added = False
    if not me["samples_given"] and not me["is_demo"]:
        DemoData.give_sample(me)
        added = True
    rows = app_tables.scans.search(tables.order_by("updated", ascending=False), owner=me)
    scans = [card(s, me) for s in rows]
    totals = {"scans": len(scans), "ready": len([s for s in scans if s["status"] == "ready"]),
              "points": sum(s["points"] for s in scans), "shared": len([s for s in scans if s["visibility"] != "private"])}
    return {"scans": scans, "totals": totals, "station": station_state(), "sample_added": added, "rooms": C.ROOMS}


@anvil.server.callable(require_user=True)
def poll_scans(ids):
    """Status of scans that are still on their way (the library and scan page poll this quietly)."""
    me = C.require_user()
    out = {}
    for sid in (ids or [])[:40]:
        s = own_scan(sid, me)
        if s is not None:
            out[sid] = {"status": s["status"], "stage": s["stage"] or "", "progress": s["progress"] or 0, "error": s["error"] or ""}
    return {"scans": out, "station": station_state()}


# ----------------------------------------------------------------------------------------------- capture
@anvil.server.callable(require_user=True)
def create_scan(title, room, source="capture", settings=None):
    me = C.require_user()
    title = C.text(title, 80) or "Untitled room"
    room = room if room in C.ROOMS else "other"
    source = source if source in ("capture", "video") else "capture"
    settings = settings or {}
    quality = settings.get("quality") if settings.get("quality") in QUALITY else "balanced"
    if C.rate_limited("create_scan", 30, 3600):
        return C.fail("That's a lot of scans in one hour. Take a break and try again a bit later.")
    stale = [s for s in app_tables.scans.search(owner=me, status="capturing")
             if s["created"] and (C.now() - s["created"]).total_seconds() > 86400]
    for s in stale:  # captures that never finished uploading, a day later
        _delete(s)
    s = app_tables.scans.add_row(owner=me, title=title, room=room, notes="", status="capturing", stage="Uploading", progress=0,
                                 visibility="private", token=C.new_token(), source=source,
                                 settings={"quality": quality, "mesh": settings.get("mesh", True) is not False},
                                 created=C.now(), updated=C.now(), frame_count=0, views=0, hearts=0, annotations=[], is_demo=False)
    return C.ok(scan=card(s, me))


@anvil.server.callable(require_user=True)
def add_frames(scan_id, start, frames):
    """frames: base64 JPEGs, in order, starting at frame number `start`."""
    me = C.require_user()
    s = own_scan(scan_id, me, allow_admin=False)
    if s is None:
        return C.fail("That scan doesn't exist any more.")
    if s["status"] != "capturing":
        return C.fail("This scan has already been sent for processing.")
    if not isinstance(frames, list) or not frames or len(frames) > 12:
        return C.fail("Send between 1 and 12 frames at a time.")
    try:
        start = int(start)
    except (TypeError, ValueError):
        return C.fail("Bad frame number.")
    if start < 0 or start + len(frames) > MAX_FRAMES:
        return C.fail("A scan can have up to %d frames." % MAX_FRAMES)
    for i, f in enumerate(frames):
        data = C.b64bytes(f, MAX_FRAME_BYTES)
        if data is None or not data.startswith(b"\xff\xd8"):
            return C.fail("Frame %d isn't a JPEG picture (or it is too big)." % (start + i + 1))
        idx = start + i
        old = app_tables.scan_frames.get(scan=s, idx=idx)
        if old is not None:  # a retried batch
            old.delete()
        app_tables.scan_frames.add_row(scan=s, idx=idx, image=C.blob("image/jpeg", data, "frame-%04d.jpg" % idx), is_demo=False)
    s["frame_count"] = len(app_tables.scan_frames.search(scan=s))
    s["progress"] = 0
    touch(s)
    return C.ok(count=s["frame_count"])


@anvil.server.callable(require_user=True)
def finish_capture(scan_id, info=None):
    me = C.require_user()
    s = own_scan(scan_id, me, allow_admin=False)
    if s is None:
        return C.fail("That scan doesn't exist any more.")
    if s["status"] != "capturing":
        return C.ok(scan=card(s, me))
    n = len(app_tables.scan_frames.search(scan=s))
    if n < 12:
        return C.fail("A room needs at least 12 sharp frames. Walk a little longer, slowly.")
    info = info if isinstance(info, dict) else {}
    s["capture"] = {"seconds": min(int(info.get("seconds") or 0), 3600), "skipped": min(int(info.get("skipped") or 0), 100000),
                    "portrait": bool(info.get("portrait")), "width": int(info.get("width") or 0), "height": int(info.get("height") or 0),
                    "motion": bool(info.get("motion"))}
    coach = info.get("coach")  # what the coach noticed on the walk (counts only), to explain a scan that didn't work out
    if isinstance(coach, dict):
        s["capture"] = dict(s["capture"], coach={k: max(0, min(100, int(_num(coach.get(k)) or 0))) for k in COACH})
    held = _num(info.get("held"))  # how high the phone was held (from the member's height; the height itself stays in the browser)
    if held and 0.8 <= held <= 2.0:
        s["capture"] = dict(s["capture"], held=round(held, 3))
    middle = app_tables.scan_frames.get(scan=s, idx=n // 3) or app_tables.scan_frames.search(scan=s)[0]
    s.update(frame_count=n, cover=middle["image"], status="queued", stage="Waiting for the scan computer", progress=0, error="")
    touch(s)
    return C.ok(scan=card(s, me))


# ----------------------------------------------------------------------------------------------- the scan page
@anvil.server.callable(require_user=True)
def get_scan(scan_id):
    me = C.require_user()
    s = C.row_by_id(app_tables.scans, scan_id)
    if s is None:
        return C.fail("This scan doesn't exist any more.")
    if s["owner"] != me and not C.is_admin(me):
        if s["visibility"] in ("link", "public") and Privacy.visible(s):
            return C.ok(scan=detail(s, me, shared=True), redirect="#s/" + s["token"])
        return C.fail("This scan is private.")
    return C.ok(scan=detail(s, me))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def update_scan(scan_id, changes):
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    changes = changes if isinstance(changes, dict) else {}
    if "title" in changes:
        t = C.text(changes["title"], 80)
        if len(t) < 2:
            return C.fail("Give the room a name (at least 2 characters).")
        s["title"] = t
    if "room" in changes:
        s["room"] = changes["room"] if changes["room"] in C.ROOMS else "other"
    if "notes" in changes:
        s["notes"] = C.text(changes["notes"], 2000, multiline=True)
    if "visibility" in changes:
        if changes["visibility"] not in C.VISIBILITY:
            return C.fail("Choose private, link or public.")
        if changes["visibility"] != "private" and s["status"] != "ready":
            return C.fail("You can share a scan once its 3D model is ready.")
        s["visibility"] = changes["visibility"]
    if isinstance(changes.get("share"), dict):
        cur = extras_of(s).get("share")
        cur = dict(cur) if isinstance(cur, dict) else {}
        want = changes["share"]
        if want.get("footage") and not Privacy.frames_done(s):
            return dict(C.fail("Look through the camera pictures first. Then you can share them."), check=True)
        if want.get("agent") and not cur.get("agent"):
            from . import Homes
            err = Homes.may_show_card(s, me)
            if err:
                return err
        if "listing" in want:
            link = C.web_link(want["listing"]) if want["listing"] else ""
            if link is None:
                return C.fail("That link doesn't look right. It has to start with https:// and lead to a normal web page.")
            cur["listing"] = link
        cur.update({k: bool(v) for k, v in want.items() if k in ("footage", "preview", "search", "agent")})
        if not set_extras(s, share=cur):
            return C.fail(NEEDS_SCHEMA)
    if s["visibility"] != "public" and (extras_of(s).get("share") or {}).get("search"):
        set_extras(s, share=dict(extras_of(s)["share"], search=False))  # going public again asks again
    touch(s)
    return C.ok(scan=detail(s, me))


@anvil.server.callable(require_user=True)
def reset_link(scan_id):
    """A new share link; the old one stops working."""
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    s["token"] = C.new_token()
    touch(s)
    return C.ok(scan=detail(s, me))


def _delete(s):
    from . import Homes  # leaves its homes and before-and-afters (Homes imports this module)
    Homes.forget(s)
    for t in (app_tables.hearts, app_tables.scan_frames):
        for r in t.search(scan=s):
            r.delete()
    s["current"] = None
    for v in app_tables.scan_versions.search(scan=s):
        v.delete()
    s.delete()


@anvil.server.callable(require_user=True)
def delete_scan(scan_id):
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.ok()
    _delete(s)
    return C.ok()


@anvil.server.callable(require_user=True)
def delete_footage(scan_id):
    """Remove the captured frames (the 3D model stays). Frees space; replay then has no picture-in-picture."""
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    if s["status"] in ("queued", "processing", "capturing"):
        return C.fail("Wait until the scan is processed.")
    for r in app_tables.scan_frames.search(scan=s):
        r.delete()
    s.update(frame_count=0)
    touch(s)
    return C.ok(scan=detail(s, me))


@anvil.server.callable(require_user=True)
def reprocess(scan_id, settings=None):
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    if s["status"] in ("queued", "processing", "capturing"):
        return C.fail("This scan is already on its way.")
    if not len(app_tables.scan_frames.search(scan=s)):
        return C.fail("The original footage was deleted, so this scan can't be processed again.")
    settings = settings if isinstance(settings, dict) else {}
    cur = dict(s["settings"] or {})
    if settings.get("quality") in QUALITY:
        cur["quality"] = settings["quality"]
    if "mesh" in settings:
        cur["mesh"] = bool(settings["mesh"])
    s.update(status="queued", stage="Waiting for the scan computer", progress=0, error="", settings=cur)
    touch(s)
    return C.ok(scan=detail(s, me))


@anvil.server.callable(require_user=True)
def set_thumb(scan_id, image, key=""):
    """The 3D preview picture for cards (the browser renders it the first time the owner opens a ready scan), drawn with the
    marks of Privacy.py: key says which ones, and a picture drawn without today's marks is refused."""
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    data = C.b64bytes(image, 400 * 1024)
    if data is None or not (data.startswith(b"\xff\xd8") or data.startswith(b"\x89PNG")):
        return C.fail("That picture isn't a JPEG or PNG (or it is too big).")
    return _keep_thumb(s, data, key)


@tables.in_transaction
def _keep_thumb(s, data, key):
    s = app_tables.scans.get_by_id(s.get_id())   # as it is now, not as it was before the transaction
    if s is None:
        return C.fail("This room was deleted.")
    if (key or "") != Privacy.state(s)[2]:
        return C.fail("The blurred spots changed. The picture is made again next time you open the room.")
    kind = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
    s["thumb"] = C.blob(kind, data, "thumb." + ("png" if kind == "image/png" else "jpg"))
    touch(s)
    return C.ok(thumb=thumb_url(s, "o"))


def clean_annotations(items):
    out = []
    for i, a in enumerate((items if isinstance(items, list) else [])[:MAX_PINS]):
        if not isinstance(a, dict):
            continue
        try:
            p = [round(float(x), 4) for x in (a.get("p") or [])[:3]]
        except (TypeError, ValueError):
            continue
        if len(p) != 3 or any(abs(x) > 10000 for x in p):
            continue
        label = C.text(a.get("label"), 60)
        if not label:
            continue
        color = a.get("color") if a.get("color") in ("brand", "accent", "ink", "gold") else "brand"
        out.append({"id": C.item_id(a.get("id"), i), "p": p, "label": label, "note": C.text(a.get("note"), 300, multiline=True), "color": color})
    return out


def clean_path(path):
    out = []
    for e in (path if isinstance(path, list) else [])[:2000]:
        try:
            vals = [round(float(x), 4) for x in e[:6]] + [int(e[6]) if len(e) > 6 else len(out)]
        except (TypeError, ValueError, IndexError):
            continue
        if len(vals) == 7 and all(abs(x) < 100000 for x in vals[:6]):
            out.append(vals)
    return out


def _point(p):
    try:
        out = [round(float(x), 4) for x in (p or [])[:3]]
    except (TypeError, ValueError):
        return None
    return out if len(out) == 3 and all(abs(x) < 10000 for x in out) else None


def clean_measures(items):
    """Saved measurements: [{a: [x,y,z], b: [x,y,z], label}] in the file's coordinates (lengths x k on screen)."""
    out = []
    for i, m in enumerate((items if isinstance(items, list) else [])[:MAX_MEASURES]):
        if not isinstance(m, dict):
            continue
        a, b = _point(m.get("a")), _point(m.get("b"))
        if a is None or b is None or sum((a[j] - b[j]) ** 2 for j in range(3)) < 1e-6:
            continue
        out.append({"id": C.item_id(m.get("id"), i), "a": a, "b": b, "label": C.text(m.get("label"), 60)})
    return out


def clean_fits(items):
    """Furniture boxes: [{label, w, d, h (real metres, 0.1-6), x, z (file coordinates, on the floor), a (degrees)}]."""
    out = []
    for i, f in enumerate((items if isinstance(items, list) else [])[:MAX_FITS]):
        if not isinstance(f, dict):
            continue
        w, d, h, x, z, a = (_num(f.get(key)) for key in ("w", "d", "h", "x", "z", "a"))
        if w is None or d is None or h is None or x is None or z is None:
            continue
        if not all(0.1 <= v <= 6 for v in (w, d, h)) or abs(x) > 10000 or abs(z) > 10000:
            continue
        out.append({"id": C.item_id(f.get("id"), i), "label": C.text(f.get("label"), 40) or "Box", "w": round(w, 3), "d": round(d, 3), "h": round(h, 3),
                    "x": round(x, 4), "z": round(z, 4), "a": round((a or 0) % 360, 1)})
    return out


DOOR_KINDS = ("door", "hall", "turn")


def clean_doors(items):
    """The way in: [{id, kind (door | hall | turn), label, w, h, w2 (real metres, as typed, or None), a, b (the two sides of a
    doorway marked in the room, file coordinates, or None)}]. turn = a hallway corner: w before it, w2 after it.
    A width that was typed comes from a tape measure; without one the width is the marked distance x k, an estimate."""
    out = []
    for i, d in enumerate((items if isinstance(items, list) else [])[:MAX_DOORS]):
        if not isinstance(d, dict):
            continue
        kind = d.get("kind") if d.get("kind") in DOOR_KINDS else "door"
        a, b = _point(d.get("a")), _point(d.get("b"))
        if a is None or b is None or (a[0] - b[0]) ** 2 + (a[2] - b[2]) ** 2 < 0.01:
            a = b = None
        w, h, w2 = (v if v is not None and 0.3 <= v <= 10 else None for v in (_num(d.get(x)) for x in ("w", "h", "w2")))
        if (w is None and a is None) or (kind == "turn" and w2 is None):
            continue
        out.append({"id": C.item_id(d.get("id"), i), "kind": kind, "label": C.text(d.get("label"), 40), "w": w and round(w, 3),
                    "h": h and round(h, 3), "w2": w2 and round(w2, 3) if kind == "turn" else None, "a": a, "b": b})
    return out


LISTS = {"measures": (clean_measures, MAX_MEASURES, "measurements"), "fits": (clean_fits, MAX_FITS, "furniture boxes"),
         "doors": (clean_doors, MAX_DOORS, "doorways"), "pins": (clean_annotations, MAX_PINS, "pins")}


@anvil.server.callable(require_user=True)
@tables.in_transaction
def change_list(scan_id, name, op, item):
    """One entry of a room's measures, fits, doors or pins: op "put" (new, or changed by its id) or "del". The rest of the list
    is what is stored now, so two open tabs or people don't undo each other."""
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    if name not in LISTS or op not in ("put", "del") or not isinstance(item, dict):
        return C.fail("That can't be saved.")
    clean, most, words = LISTS[name]
    rows = clean(s["annotations"] if name == "pins" else extras_of(s).get(name))
    if op == "del":
        rows = [r for r in rows if r["id"] != item.get("id")]
    else:
        new = clean([dict(item, id=C.item_id(item.get("id"), 0) if item.get("id") else C.new_token(6))])
        if not new:
            return C.fail("Something is missing there. Please check it and try again.")
        if any(r["id"] == new[0]["id"] for r in rows):
            rows = [new[0] if r["id"] == new[0]["id"] else r for r in rows]
        elif len(rows) >= most:
            return C.fail("A room can keep up to %d %s. Delete one first." % (most, words))
        else:
            rows = rows + new
    if name == "pins":
        s["annotations"] = rows
    elif not set_extras(s, **{name: rows}):
        return C.fail(NEEDS_SCHEMA)
    touch(s)
    return C.ok(items=rows)


NEEDS_SCHEMA = C.NEEDS_EXTRAS


@anvil.server.callable(require_user=True)
@tables.in_transaction
def save_measures(scan_id, items):
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    if isinstance(items, list) and len(items) > MAX_MEASURES:
        return C.fail("A room can keep up to %d measurements. Delete one first." % MAX_MEASURES)
    measures = clean_measures(items)
    if not set_extras(s, measures=measures):
        return C.fail(NEEDS_SCHEMA)
    touch(s)
    return C.ok(measures=measures)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def save_fits(scan_id, items):
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    if isinstance(items, list) and len(items) > MAX_FITS:
        return C.fail("A room can keep up to %d furniture boxes. Remove one first." % MAX_FITS)
    fits = clean_fits(items)
    if not set_extras(s, fits=fits):
        return C.fail(NEEDS_SCHEMA)
    touch(s)
    return C.ok(fits=fits)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def set_scale(scan_id, k, ref=None):
    """It's really...: every size of the current version x k (k = real / raw of the reference). The file stays as it is."""
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    v = s["current"]
    if v is None or s["status"] != "ready":
        return C.fail("This room has no 3D model yet.")
    ref = clean_ref(ref)
    k = (ref["real"] / ref["raw"]) if ref else _num(k)
    if not k or k <= 0:
        return C.fail("Type the real length.")
    if not K_MIN <= k <= K_MAX:
        return C.fail("That would make the room more than twice as big or small. Check the length, or set the real size in "
                      "Studio on a computer.")
    stats = dict(v["stats"] or {})
    stats["k"] = round(k, 5)
    stats["ref"] = ref or {"label": "a length you measured", "real": None, "raw": None}
    v["stats"] = stats
    touch(s)
    return C.ok(scan=detail(s, me))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def clear_scale(scan_id):
    """Undo the fix: back to the estimate (or to the phone height given at capture)."""
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    v = s["current"]
    if v is not None:
        stats = dict(v["stats"] or {})
        stats.pop("k", None)
        stats.pop("ref", None)
        v["stats"] = stats
        touch(s)
    return C.ok(scan=detail(s, me))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def save_annotations(scan_id, items):
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    s["annotations"] = clean_annotations(items)
    touch(s)
    return C.ok(annotations=s["annotations"])


# ----------------------------------------------------------------------------------------------- versions
@anvil.server.callable(require_user=True)
@tables.in_transaction
def set_current_version(scan_id, n):
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    v = app_tables.scan_versions.get(scan=s, n=n) if isinstance(n, (int, float)) else None
    if v is None:
        return C.fail("That version doesn't exist.")
    s["current"] = v
    s["thumb"] = None  # redrawn from this version next time the owner opens it
    touch(s)
    return C.ok(scan=detail(s, me))


@anvil.server.callable(require_user=True)
@tables.in_transaction
def delete_version(scan_id, n):
    me = C.require_user()
    s = own_scan(scan_id, me)
    if s is None:
        return C.fail("You can only change your own scans.")
    v = app_tables.scan_versions.get(scan=s, n=n) if isinstance(n, (int, float)) else None
    if v is None:
        return C.ok(scan=detail(s, me))
    if s["current"] == v:
        return C.fail("That's the version in use. Switch to another one first.")
    Privacy.forget_version(s, v["n"])
    v.delete()
    touch(s)
    return C.ok(scan=detail(s, me))


def add_version(scan, author, source, note, cloud=None, mesh=None, asset=None, mesh_asset=None, stats=None):
    last = app_tables.scan_versions.search(tables.order_by("n", ascending=False), scan=scan)
    n = (last[0]["n"] + 1) if len(last) else 1
    v = app_tables.scan_versions.add_row(scan=scan, n=n, source=source, note=note or "", cloud=cloud, mesh=mesh, asset=asset,
                                         mesh_asset=mesh_asset, stats=stats or {}, author=author, created=C.now(),
                                         is_demo=bool(scan["is_demo"]))
    scan["current"] = v
    return v


def clean_stats(st):
    st = st if isinstance(st, dict) else {}
    out = {}
    for k in ("points", "faces"):
        try:
            out[k] = max(0, int(st.get(k) or 0))
        except (TypeError, ValueError):
            out[k] = 0
    try:
        size = [round(float(x), 3) for x in (st.get("size") or [])[:3]]
        if len(size) == 3:
            out["size"] = size
    except (TypeError, ValueError):
        pass
    try:
        if st.get("area") is not None:
            out["area"] = round(float(st["area"]), 2)
    except (TypeError, ValueError):
        pass
    return out


# ----------------------------------------------------------------------------------------------- uploads (Studio saves, imports)
@anvil.server.callable(require_user=True)
def upload_begin(kind):
    me = C.require_user()
    if kind not in ("cloud", "mesh"):
        return C.fail("Unknown file kind.")
    if C.rate_limited("upload_begin", 40, 3600):
        return C.fail("That's a lot of uploads in one hour. Try again later.")
    old = [r for r in app_tables.uploads.search(owner=me) if r["created"] and (C.now() - r["created"]).total_seconds() > 6 * 3600]
    for r in old:
        r.delete()
    return C.ok(key="u:%s:%s:%s" % (me.get_id(), kind, C.new_token(9)))


def _key_owner_ok(key, me):
    return isinstance(key, str) and key.startswith("u:%s:" % me.get_id())


@anvil.server.callable(require_user=True)
def upload_part(key, idx, data):
    me = C.require_user()
    if not _key_owner_ok(key, me):
        return C.fail("That upload isn't yours.")
    try:
        idx = int(idx)
    except (TypeError, ValueError):
        return C.fail("Bad part number.")
    if idx < 0 or idx > MAX_MODEL_BYTES // MAX_PART_BYTES + 1:
        return C.fail("That file is too big (the limit is %d MB)." % (MAX_MODEL_BYTES // (1024 * 1024)))
    raw = C.b64bytes(data, MAX_PART_BYTES)
    if raw is None:
        return C.fail("That part didn't arrive whole. Try again.")
    old = app_tables.uploads.get(key=key, idx=idx)
    if old is not None:
        old.delete()
    app_tables.uploads.add_row(owner=me, key=key, idx=idx, data=C.blob("application/octet-stream", raw, "part"), created=C.now())
    return C.ok(idx=idx)


def assemble(key, parts, name):
    """Join an upload's parts into one PLY file; None if parts are missing or it isn't a PLY."""
    rows = sorted(app_tables.uploads.search(key=key), key=lambda r: r["idx"])
    if not rows or len(rows) != parts or [r["idx"] for r in rows] != list(range(parts)):
        return None
    data = b"".join(r["data"].get_bytes() for r in rows)
    for r in rows:
        r.delete()
    if not data.startswith(b"ply") or len(data) > MAX_MODEL_BYTES:
        return None
    return C.blob("application/octet-stream", data, name)


@tables.in_transaction
def _carry(s, ex):
    """What Studio moved along with the points. Without marks (an old open tab) a room that had some stays closed to visitors
    until its owner looks again (Privacy.state = "redo")."""
    s = app_tables.scans.get_by_id(s.get_id())   # as it is now, not as it was before the transaction
    if s is None or s["current"] is None:
        return
    parts = {"measures": clean_measures(ex.get("measures")), "fits": clean_fits(ex.get("fits"))}
    if "doors" in ex:
        parts["doors"] = clean_doors(ex["doors"])
    if isinstance(ex.get("marks"), list):
        b = Privacy.book(s)
        b["v"][str(int(s["current"]["n"]))] = Privacy.clean_marks(ex["marks"])
        parts["blur"] = b
    set_extras(s, **parts)


@anvil.server.callable(require_user=True)
def upload_finish(target):
    """target: {scan_id (or none for an import), title, room, note, cloud: [key, parts], mesh: [key, parts] or None,
    stats, annotations, path, scale_source}. Makes a new version (and a new scan for an import)."""
    me = C.require_user()
    target = target if isinstance(target, dict) else {}
    files = {}
    for kind in ("cloud", "mesh"):
        spec = target.get(kind)
        if not spec:
            continue
        try:
            key, parts = spec[0], int(spec[1])
        except (TypeError, ValueError, IndexError):
            return C.fail("Bad upload.")
        if not _key_owner_ok(key, me) or (":%s:" % kind) not in key:
            return C.fail("That upload isn't yours.")
        m = assemble(key, parts, "%s.ply" % kind)
        if m is None:
            return C.fail("The %s file didn't arrive whole, or it isn't a PLY file. Please try again." % ("point" if kind == "cloud" else "mesh"))
        files[kind] = m
    if "cloud" not in files and "mesh" not in files:
        return C.fail("Nothing to save.")
    stats = clean_stats(target.get("stats"))
    if target.get("scan_id"):
        s = own_scan(target.get("scan_id"), me)
        if s is None:
            return C.fail("You can only save your own scans.")
        source, note = "studio", C.text(target.get("note"), 120) or "Edited in Studio"
    else:
        if C.rate_limited("import", 20, 3600):
            return C.fail("That's a lot of imports in one hour. Try again later.")
        room = target.get("room") if target.get("room") in C.ROOMS else "other"
        s = app_tables.scans.add_row(owner=me, title=C.text(target.get("title"), 80) or "Imported room", room=room, notes="",
                                     status="ready", stage="", progress=1, visibility="private", token=C.new_token(), source="import",
                                     settings={}, created=C.now(), updated=C.now(), frame_count=0, views=0, hearts=0,
                                     annotations=[], scale_source="import", is_demo=False)
        source, note = "import", C.text(target.get("note"), 120) or "Imported file"
    add_version(s, me, source, note, cloud=files.get("cloud"), mesh=files.get("mesh"), stats=stats)
    if "annotations" in target:
        s["annotations"] = clean_annotations(target.get("annotations"))
    if "path" in target and target.get("path") is not None:
        s["path"] = clean_path(target.get("path"))
    if target.get("scale_source") in ("estimated", "calibrated", "import", "demo"):
        s["scale_source"] = target["scale_source"]
    ex = target.get("extras")
    if isinstance(ex, dict):  # Studio carries saved measurements and furniture boxes through its edits
        _carry(s, ex)
    s.update(status="ready", stage="", progress=1, thumb=None)
    touch(s)
    return C.ok(scan=detail(s, me))
