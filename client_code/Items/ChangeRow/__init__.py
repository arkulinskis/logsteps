from anvil import *

from ._anvil_designer import ChangeRowTemplate
from ... import ls, state


class ChangeRow(ChangeRowTemplate):
    """One change between two scans (Pages/Compare). item = {i, kind: new | gone, w, d, h, up, name, out, edit}.
    A click raises x-look; the owner's name for it, or leaving it out, raises x-name."""

    def __init__(self, **properties):
        super().__init__(**properties)
        c = self.item
        new, out = c.get("kind") == "new", bool(c.get("out"))
        self.row.classes["new" if new else "gone"] = True
        self.classes["out"] = out
        self.edit_part.visible = bool(c.get("edit"))
        self.dom_nodes["n"].textContent = "" if out else str(int(c["i"]) + 1)
        where = "on the floor" if float(c.get("up") or 0) < 0.25 else "%s above the floor" % ls.fmt_len(c["up"])
        self.where = ("Only in the after scan, " if new else "Only in the before scan, ") + where
        self.name_box.text = c.get("name") or ""
        self.name_box.visible = not out
        state.set_control_attr(self.name_box, "aria-label", "Name of change %d" % (int(c["i"]) + 1))
        self.out_button.text = "Put back" if out else "Leave out"
        self.out_button.tooltip = "Count it as a change again" if out else "For a corner only one walk filmed, or something that doesn't matter"
        self.draw()

    def draw(self):
        name = self.item.get("name")
        size = "about " + ls.fmt_box(self.item.get("w"), self.item.get("d"), self.item.get("h"))
        self.dom_nodes["title"].textContent = name or self.where
        self.dom_nodes["size"].textContent = "Left out, " + size if self.item.get("out") else "%s, %s" % (self.where, size) if name else size

    def row_click(self, event):
        self.parent.raise_event("x-look", i=int(self.item["i"]))

    @handle("name_box", "lost_focus")
    def name_box_lost_focus(self, **event_args):
        name = (self.name_box.text or "").strip()[:40]
        if name != (self.item.get("name") or ""):
            self.item["name"] = name
            self.parent.raise_event("x-name", i=int(self.item["i"]), name=name, out=False)
            self.draw()

    @handle("name_box", "pressed_enter")
    def name_box_pressed_enter(self, **event_args):
        self.name_box_lost_focus()

    @handle("out_button", "click")
    def out_button_click(self, **event_args):
        self.parent.raise_event("x-name", i=int(self.item["i"]), name=self.item.get("name") or "", out=not self.item.get("out"))
