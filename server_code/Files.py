"""Files: the 3D models, pictures and frames, over signed links (pages get them from Scans.detail / C.ticket).

    GET _/api/file/<token>/<what>?t=<ticket>[&v=<version n>][&i=<frame number>]
    what: cloud | mesh (PLY, the current version or version v) | mini (Minis.py) | thumb | cover (JPEG/PNG) | frame (frame i, JPEG)

The ticket is signed with the app's secret and expires after a few hours, so a file link only works for people
the server just showed the scan to. Its scope (C.ticket) says why they may see it: visitors only get the current version,
and the camera pictures only when the owner shares them. Changing the share link (Scans.reset_link) changes the token, so old links die.
"""
import anvil.server
from anvil.tables import app_tables

from . import common as C
from . import Minis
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
    if scope == "s":
        return s["visibility"] in ("link", "public")
    from . import Homes
    return Homes.shows(scope, s)


@anvil.server.http_endpoint("/file/:token/:what")
def get_file(token, what, t=None, v=None, i=None, **ignored):
    if not isinstance(token, str) or len(token) > 40:
        return _not_found()
    s = app_tables.scans.get(token=token)
    scope = C.ticket_scope(token, t) if s is not None else None
    if scope is None:
        return anvil.server.HttpResponse(403, "This link has expired. Reload the page.")
    if not _allowed(s, scope):
        return anvil.server.HttpResponse(403, "This room isn't shared any more.")
    owner = scope == "o"
    footage = owner or Scans.share_of(s)["footage"]
    if what in ("cloud", "mesh", "mini"):
        ver = s["current"]
        if v not in (None, ""):
            try:
                ver = app_tables.scan_versions.get(scan=s, n=int(v))
            except (TypeError, ValueError):
                ver = None
        if ver is not None and not owner and ver != s["current"]:
            return _not_found()  # older versions can hold things the owner cut out since
        m = None if ver is None else Minis.of_version(ver) if what == "mini" else ver[what]
        return _send(m, "private, max-age=86400") if m is not None else _not_found()
    if what == "thumb" or (what == "cover" and footage):
        m = s[what]
        return _send(m, "private, max-age=86400") if m is not None else _not_found()
    if what == "frame" and footage:
        try:
            f = app_tables.scan_frames.get(scan=s, idx=int(str(i)))
        except (TypeError, ValueError):
            f = None
        return _send(f["image"], "private, max-age=86400") if f is not None else _not_found()
    return _not_found()
