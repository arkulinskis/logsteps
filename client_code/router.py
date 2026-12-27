"""Page addresses: #name/arg1/arg2 -> a page Form (open_form), with sign-in rules.

Links in templates are plain <a href="#home">; code calls router.go("item", id).

    PAGES[name] = (who may open it, browser-tab title)   who: None = anyone, "guest" = signed out only, "user", "admin"
    NAV = the main menu (header + phone tab bar, signed-in people): (page, label, icon). At most 4.
New page: add it to PAGES, to _form() and (if it belongs in the menu) to NAV.
"""
import json

import anvil
import anvil.js
from anvil.js import window

from . import state

PAGES = {
    "landing": (None, "Walk a room with your phone, get a 3D model"),
    "auth": ("guest", "Sign in"),
    "home": ("user", "Your rooms"),
    "capture": ("user", "New scan"),
    "explore": (None, "Explore"),
    "scan": ("user", "Room"),
    "s": (None, "Shared room"),
    "plan": (None, "Floor plan"),
    "place": ("user", "Home"),
    "h": (None, "Shared home"),
    "compare": ("user", "Before and after"),
    "c": (None, "Before and after"),
    "studio": ("user", "Studio"),
    "privacy": ("user", "Before you share"),
    "package": ("user", "Listing package"),
    "pack": (None, "Listing package"),
    "list": (None, "Sizes to hand over"),
    "things": ("user", "Home inventory"),
    "profile": ("user", "Your profile"),
    "admin": ("admin", "Admin"),
}
NAV = [("home", "Rooms", "cube"), ("capture", "Scan", "camera"), ("explore", "Explore", "globe")]
APP_NAME = "Logsteps"
_r: dict = {"after": "", "listening": False, "page": None}


def _form(name):
    """The page's Form class (imported when first needed, so start-up stays quick)."""
    if name == "landing":
        from .Pages.Landing import Landing
        return Landing
    if name == "auth":
        from .Pages.Auth import Auth
        return Auth
    if name == "home":
        from .Pages.Home import Home
        return Home
    if name == "capture":
        from .Pages.Capture import Capture
        return Capture
    if name == "explore":
        from .Pages.Explore import Explore
        return Explore
    if name == "scan":
        from .Pages.Scan import Scan
        return Scan
    if name == "s":
        from .Pages.Share import Share
        return Share
    if name == "studio":
        from .Pages.Studio import Studio
        return Studio
    if name == "plan":
        from .Pages.Plan import Plan
        return Plan
    if name in ("place", "h"):
        from .Pages.Place import Place
        return (lambda args: Place(args=args, visitor=True)) if name == "h" else Place
    if name in ("compare", "c"):
        from .Pages.Compare import Compare
        return (lambda args: Compare(args=args, visitor=True)) if name == "c" else Compare
    if name == "privacy":
        from .Pages.Privacy import Privacy
        return Privacy
    if name in ("package", "pack"):
        from .Pages.Pack import Pack
        return (lambda args: Pack(args=args, visitor=True)) if name == "pack" else Pack
    if name == "list":
        from .Pages.SizeList import SizeList
        return SizeList
    if name == "things":
        from .Pages.Things import Things
        return Things
    if name == "profile":
        from .Pages.Profile import Profile
        return Profile
    from .Pages.Admin import Admin
    return Admin


def parse(hash_text):
    h = (hash_text or "").lstrip("#").lstrip("!").lstrip("/").split("?")[0]
    parts = [window.decodeURIComponent(p) for p in h.split("/") if p]
    return (parts[0] if parts else ""), parts[1:]


def href(name, *args):
    """'#name/arg1/arg2' with every part URL-encoded (row ids contain brackets and commas)."""
    return "#" + "/".join([name] + [window.encodeURIComponent(str(a)) for a in args if a not in (None, "")])


def home_page():
    return "home" if state.me() else "landing"


def show():
    """Open the page for the current address."""
    name, args = parse(window.location.hash)
    if name not in PAGES:
        name, args = home_page(), []
    who = PAGES[name][0]
    if who == "guest" and state.me():
        name, args = "home", []
    elif who in ("user", "admin") and not state.me():
        _r["after"] = window.location.hash
        name, args = "auth", []
    elif who == "admin" and not state.is_admin():
        state.toast("That page is for admins only.", "error")
        name, args = "home", []
    window.document.title = PAGES[name][1] + " · " + APP_NAME
    window.UI_READY = False
    window.UI.me = window.JSON.parse(json.dumps(state.me())) if state.me() else None  # the engines read UI.me
    old = _r.get("page")
    if old is not None and hasattr(old, "leave"):
        old.leave()  # stop the old page's timers and 3D views
    page = _form(name)(args=args)
    _r["page"] = page
    anvil.open_form(page)
    shell = getattr(page, "layout", None)
    if shell is not None and hasattr(shell, "refresh"):
        shell.refresh(name)  # Anvil reuses the layout between pages: tell it who is signed in and which page is open
    window.scrollTo(0, 0)
    if not getattr(page, "waits", False):
        window.UI_READY = True  # tests and screenshots wait for this (engine pages set it when their own load is done)


def go(name, *args):
    """Go to a page. Same address again = reload the page."""
    target = href(name, *args)
    if window.location.hash == target:
        show()
    else:
        window.location.hash = target


def replace(name, *args):
    """Change the address without opening anything (a page that switches its own view)."""
    window.history.replaceState(None, "", href(name, *args))


def after_sign_in():
    """Where to go once someone signs in: the page they were heading for, or home."""
    target = _r["after"]
    _r["after"] = ""
    if target and target != window.location.hash:
        window.location.hash = target
    else:
        go("home")


def remember_after(target):
    _r["after"] = target


def _on_hash(event):
    show()


def start():
    if not _r["listening"]:
        window.addEventListener("hashchange", anvil.js.report_exceptions(_on_hash))
        _r["listening"] = True
    show()
