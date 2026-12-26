from anvil import *

from ._anvil_designer import PickRowTemplate


class PickRow(PickRowTemplate):
    """A room to tick (Dialogs/NewHome). item = {id, title, meta, on}; the tick is written back to item["on"]."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.dom_nodes["title"].textContent = self.item["title"]
        self.dom_nodes["meta"].textContent = self.item.get("meta") or ""
        tick = self.dom_nodes["tick"]
        tick.checked = bool(self.item.get("on"))
        tick.addEventListener("change", self._change)

    def _change(self, event):
        self.item["on"] = bool(event.target.checked)
        self.parent.raise_event("x-ticked")
