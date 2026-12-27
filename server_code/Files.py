"""Files: the 3D models, pictures and frames, over signed links (pages get them from Scans.detail / C.ticket).

    GET _/api/file/<token>/<what>?t=<ticket>[&v=<version n>][&i=<frame number>]
    what: cloud | mesh (PLY, the current version or version v) | mini (Minis.py) | thumb | cover (JPEG/PNG) | frame (frame i, JPEG)

The ticket is signed with the app's secret and expires after a few hours, so a file link only works for people
the server just showed the scan to. Its scope (C.ticket) says why they may see it: visitors only get the current version,
the camera pictures only when the owner looked at them and shares them, and never what was blurred (Privacy.py). Changing the share link (Scans.reset_link) changes the token, so old links die.
"""
import anvil.server
from anvil.tables import app_tables

from . import common as C
from . import Minis
from . import Privacy
from . import Scans


def _send(media, cache="private, max-age=3600"):
    r = anvil.server.HttpResponse(200, media)
    r.headers["Cache-Control"] = cache
    r.headers["Content-Type"] = media.content_type or "application/octet-stream"
    return r


def _not_found(msg="Not found"):
    return anvil.server.HttpResponse(404, msg)


def _allowed(s, scope):
    """May a ticket with this scope still open this room? (Checked live: sharing may have been turned off since.)"""
    if scope == "o":
        return True
    if not Privacy.visible(s):
        return False
    if scope == "s":
        return s["visibility"] in ("link", "public")
    if scope.startswith("p-"):
        from . import Packs
        return Packs.shows(scope, s)
    from . import Homes
    return Homes.shows(scope, s)


@anvil.server.http_endpoint("/file/:token/:what")
def get_file(token, what, t=None, v=None, i=None, s1=None, **ignored):
    if not isinstance(token, str) or len(token) > 40:
        return _not_found()
    s = app_tables.scans.get(token=token)
    scope = C.ticket_scope(token, t)
    if s is None or scope is None:
        return anvil.server.HttpResponse(403, "This link has expired. Reload the page.")
    if not _allowed(s, scope):
        return anvil.server.HttpResponse(403, "This room isn't shared any more.")
    owner = scope == "o"
    footage = owner or (not scope.startswith("p-") and Scans.share_of(s)["footage"])
    if what in ("cloud", "mesh", "mini"):
        ver = s["current"]
        if v not in (None, ""):
            try:
                ver = app_tables.scan_versions.get(scan=s, n=int(v))
            except (TypeError, ValueError):
                ver = None
        if ver is not None and not owner and ver != s["current"]:
            return _not_found()  # older versions can hold things the owner cut out since
        if owner and what == "mini" and ver is not None:   # it is drawn on sheets that are handed out, so it is blurred too
            m = (Privacy.safe_file(s, ver, what) if ver == s["current"] else None) or Minis.of_version(ver)
        elif owner:
            m = None if ver is None else ver[what]
        else:
            m = Privacy.safe_file(s, ver, what)   # blurred where the owner marked something, whatever address was used
        return _send(m, "private, max-age=86400") if m is not None else _not_found()
    if what == "thumb" or (what == "cover" and owner):
        m = s[what]
        return _send(m, "private, max-age=86400") if m is not None else _not_found()
    if what == "frame" and footage:
        try:
            f = app_tables.scan_frames.get(scan=s, idx=int(str(i)))
        except (TypeError, ValueError):
            f = None
        m = Privacy.frame_for(f, owner and not s1)   # s1: the owner looks at the blurred copy
        return _send(m, "private, max-age=86400" if owner else "no-store") if m is not None else _not_found()
    return _not_found()
