from anvil import *

from ._anvil_designer import RoomLinkTemplate
from ... import router, state


class RoomLink(RoomLinkTemplate):
    """The other rooms of a shared home, above the open one (Pages/Place). item = {home (its token), id, title, on}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.dom_nodes["name"].textContent = self.item["title"]
        state.set_attr(self, "href", router.href("h", self.item["home"], self.item["id"]))
        if self.item.get("on"):
            self.classes["on"] = True
            state.set_attr(self, "aria-current", "page")

    @handle("", "show")
    def form_show(self, **event_args):
        if self.item.get("on"):
            self.dom_nodes["name"].scrollIntoView({"inline": "center", "block": "nearest"})
