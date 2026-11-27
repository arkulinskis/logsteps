"""The app starts here (anvil.yaml: startup module). One server call to learn who is signed in (Anvil's loading
spinner shows meanwhile), the Privacy & Terms kit, the bridge to the 3D engines, then the page for the address."""
import anvil.server

from . import legal, ls, router, state
from . import session_guard

session_guard.start()  # an expired server session reloads quietly instead of "Session expired, refresh now"

LEGAL_THEME = {"accent": "#c2522b", "accentDark": "#e07a52"}  # matches --c-brand in app.css (light, dark)

legal.setup(LEGAL_THEME)
ls.setup()
state.set_me(anvil.server.call("get_me"))
if state.me():
    legal.refresh_soon()
from . import lifetime  # $34 lifetime gate: free until the App Secret stripe_secret_key is set
lifetime.handle_return()
router.start()
