from anvil import *

from ._anvil_designer import HomeRoomTemplate
from ... import ls, state


class HomeRoom(HomeRoomTemplate):
    """One room in a home's list (Pages/Place). item = the room + {can_edit, on}. The whole name is a button that chooses
    the room on the table; raises x-act (what = pick | open | show | remove, id) on the panel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        r = self.item
        self.dom_nodes["title"].textContent = r.get("title") or "Room"
        self.dom_nodes["size"].textContent = ls.size_line(r) + (" · " + ls.fmt_area(r["area"]) if r.get("area") else "")
        pic = self.dom_nodes["pic"]
        if r.get("thumb"):
            pic.src = r["thumb"]
        else:
            pic.style.display = "none"
        edit = bool(r.get("can_edit"))
        name = r.get("title") or "this room"
        shown = r.get("show", True)
        self.show_button.visible = self.remove_button.visible = edit
        self.show_button.text = "Shown" if shown else "Hidden"
        self.show_button.tooltip = ("People with the link see this room. Tap to hide it." if shown else
                                    "Only you see this room. Tap to show it to people with the link.")
        state.set_control_attr(self.show_button, "aria-pressed", "true" if shown else "false")
        state.set_control_attr(self.show_button, "aria-label", "Show %s to people with the link" % name)
        state.set_control_attr(self.open_button, "aria-label", "Open %s" % name)
        self.remove_button.tooltip = "Take %s out of this home (the scan stays)" % name
        self.row.classes["off"] = not shown
        self.row.classes["on"] = bool(r.get("on"))
        state.set_attr(self.pick, "aria-pressed", "true" if r.get("on") else "false")

    def _act(self, what):
        self.parent.raise_event("x-act", what=what, id=self.item["id"])

    def pick_click(self, event):
        self._act("pick")

    @handle("open_button", "click")
    def open_button_click(self, **event_args):
        self._act("open")

    @handle("show_button", "click")
    def show_button_click(self, **event_args):
        self._act("show")

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self._act("remove")
