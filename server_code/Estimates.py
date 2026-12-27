"""How long a scan will take, from what this station's own finished scans really took.

app_settings "station_times" = [{f: pictures, q: quality, m: with a surface, ms}], newest last, written each time the station
finishes one (Station.done). The first time it is filled from the finished scans that are still there. Example rooms, copies
and test stations never count.

An estimate is a range: the slowest and fastest time per picture of the last jobs of the same kind, times the pictures of this
one. With fewer than MIN_JOBS such jobs there is no estimate, and the page says so instead of guessing.
"""
import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C

KEY = "station_times"
MIN_JOBS, KEEP = 3, 80
QUALITY = ("fast", "balanced", "detailed")


def _job(scan, ms):
    st = scan["settings"] or {}
    return {"f": int(scan["frame_count"] or 0), "q": st.get("quality") or "balanced", "m": st.get("mesh", True) is not False, "ms": int(ms)}


def _counts(scan, ms, model):
    return (not scan["is_demo"] and scan["source"] in ("capture", "video") and (scan["frame_count"] or 0) >= 12
            and ms and ms > 1000 and "fake" not in str(model or "").lower())


def jobs():
    kept = C.get_setting(KEY)
    if isinstance(kept, list):
        return kept
    out = []   # nothing written down yet: what the finished scans say
    for s in app_tables.scans.search(tables.order_by("updated", ascending=True), status="ready", is_demo=False):
        if s["process_ms"] and _counts(s, s["process_ms"], None):
            made = [v["note"] or "" for v in app_tables.scan_versions.search(scan=s, source="station")]
            if made and not any("fake" in n.lower() for n in made):
                out.append(_job(s, s["process_ms"]))
    return out[-KEEP:]


def remember(scan, ms, model):
    """The station just finished this scan."""
    if _counts(scan, ms, model):
        C.set_setting(KEY, (jobs() + [_job(scan, ms)])[-KEEP:])


def span(frames, quality, mesh, log=None):
    """(shortest, longest) in ms for a job like this, or None when too few like it have been done."""
    like = [j for j in (jobs() if log is None else log) if j.get("q") == quality and bool(j.get("m")) == bool(mesh) and j.get("f")][-12:]
    if len(like) < MIN_JOBS or not frames:
        return None
    rates = [float(j["ms"]) / j["f"] for j in like]
    return min(rates) * frames * 0.9, max(rates) * frames * 1.15


def _left(scan, log):
    j = _job(scan, 0)
    s = span(j["f"], j["q"], j["m"], log)
    done = min(0.95, scan["progress"] or 0) if scan["status"] == "processing" else 0
    return (s[0] * (1 - done), s[1] * (1 - done)) if s else None


def _answer(own, ahead, log, kind):
    """own = the span of this scan (or None); ahead = the scans that go first."""
    from . import Scans
    st = Scans.station_state()
    waits = [_left(s, log) for s in ahead]
    known = own is not None and all(w is not None for w in waits)
    like = len([j for j in log if j.get("q") == kind[0] and bool(j.get("m")) == bool(kind[1])])
    return {"online": st["online"], "seen": st["seen"], "ahead": len(ahead), "jobs": min(like, 12), "need": MIN_JOBS,
            "own": [round(x) for x in own] if own else None,
            "wait": [round(sum(w[i] for w in waits)) for i in (0, 1)] if known else None, "cost": 0}


def for_scan(scan):
    """The estimate for a scan that waits or is being made."""
    log = jobs()
    if scan["status"] == "processing":
        ahead = []
    else:
        ahead = list(app_tables.scans.search(status="processing")) + [
            s for s in app_tables.scans.search(status="queued") if s["created"] and scan["created"] and s["created"] < scan["created"]]
    j = _job(scan, 0)
    return _answer(_left(scan, log), ahead, log, (j["q"], j["m"]))


@anvil.server.callable(require_user=True)
def scan_estimate(frames, quality="balanced", mesh=True):
    """Before sending: how long would a scan with this many pictures take, and who is in front?"""
    C.require_user()
    try:
        frames = max(12, min(1200, int(frames)))
    except (TypeError, ValueError):
        frames = 200
    quality = quality if quality in QUALITY else "balanced"
    log = jobs()
    ahead = list(app_tables.scans.search(status="processing")) + list(app_tables.scans.search(status="queued"))
    return C.ok(estimate=_answer(span(frames, quality, mesh, log), ahead, log, (quality, mesh)), frames=frames)
