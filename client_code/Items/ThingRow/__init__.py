from anvil import *

from ._anvil_designer import ThingRowTemplate


class ThingRow(ThingRowTemplate):
    """One belonging in the home inventory (Pages/Things). item = the thing + {words, money, spot (can be shown in the 3D room)};
    raises x-act (what = edit | show, id) on the panel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        t = self.item
        pic = self.dom_nodes["pic"]
        pic.style.display = "" if t.get("photo") else "none"
        self.dom_nodes["nopic"].style.display = "none" if t.get("photo") else ""
        if t.get("photo"):
            pic.src = t["photo"]
        self.dom_nodes["name"].textContent = t["name"]
        self.dom_nodes["words"].textContent = t["words"]
        self.dom_nodes["note"].textContent = t.get("note") or ""
        self.dom_nodes["money"].textContent = t["money"]
        self.receipt_link.visible = bool(t.get("receipt"))
        if t.get("receipt"):
            self.dom_nodes["receipt"].href = t["receipt"]
        self.show_button.visible = bool(t.get("spot"))
        self.show_button.tooltip, self.edit_button.tooltip = "Show %s in the room" % t["name"], "Change " + t["name"]

    @handle("show_button", "click")
    def show_button_click(self, **event_args):
        self.parent.raise_event("x-act", what="show", id=self.item["id"])

    @handle("edit_button", "click")
    def edit_button_click(self, **event_args):
        self.parent.raise_event("x-act", what="edit", id=self.item["id"])
