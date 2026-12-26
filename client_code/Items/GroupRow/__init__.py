from anvil import *

from ._anvil_designer import GroupRowTemplate
from ... import state


class GroupRow(GroupRowTemplate):
    """A home or a before and after in the list on Home. item = {href, icon, title, meta}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.set_attr(self.link, "href", self.item["href"])
        self.icon.classes["ic-" + self.item["icon"]] = True
        self.dom_nodes["title"].textContent = self.item["title"]
        self.dom_nodes["meta"].textContent = self.item["meta"]
