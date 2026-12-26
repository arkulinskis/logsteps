"""Starting a home or a before and after (Home and the room page): the dialog, the server call, then the new page."""
import anvil

from . import ls, router, state


def _ready(scans, n, what):
    ready = [s for s in scans if s["status"] == "ready"]
    if len(ready) < n:
        state.toast("%s needs %s that %s ready in 3D." % (what, "a room" if n == 1 else "two scans", "is" if n == 1 else "are"), "error")
        return None
    return ready


def new_home(scans, limits):
    ready = _ready(scans, 1, "A home")
    if ready is None:
        return
    from .Dialogs.NewHome import NewHome
    out = anvil.alert(NewHome(ready, limits["rooms"]), buttons=[], role="app-dialog", dismissible=True)
    r = ls.call_or_offer("create_home", out["title"], out["ids"]) if out else None
    if r:
        router.go("place", r["home"]["id"])


def new_compare(scans, first=None):
    ready = _ready(scans, 2, "A before and after")
    if ready is None:
        return
    from .Dialogs.NewCompare import NewCompare
    out = anvil.alert(NewCompare(ready, first), buttons=[], role="app-dialog", dismissible=True)
    r = ls.call_or_offer("create_compare", out["before"], out["after"], out["title"]) if out else None
    if r:
        router.go("compare", r["id"])
