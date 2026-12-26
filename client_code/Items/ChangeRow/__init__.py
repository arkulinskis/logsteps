from anvil import *

from ._anvil_designer import ChangeRowTemplate
from ... import ls


class ChangeRow(ChangeRowTemplate):
    """One change between two scans (Pages/Compare). item = {i, kind: new | gone, w, d, h, up}; a click raises x-look."""

    def __init__(self, **properties):
        super().__init__(**properties)
        c = self.item
        new = c.get("kind") == "new"
        self.row.classes["new" if new else "gone"] = True
        self.dom_nodes["n"].textContent = str(int(c["i"]) + 1)
        where = "on the floor" if float(c.get("up") or 0) < 0.25 else "%s above the floor" % ls.fmt_len(c["up"])
        self.dom_nodes["title"].textContent = ("Only in the after scan, " if new else "Only in the before scan, ") + where
        self.dom_nodes["size"].textContent = "about " + ls.fmt_box(c.get("w"), c.get("d"), c.get("h"))

    def row_click(self, event):
        self.parent.raise_event("x-look", i=int(self.item["i"]))
