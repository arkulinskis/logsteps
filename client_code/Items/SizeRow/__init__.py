from anvil import *

from ._anvil_designer import SizeRowTemplate


class SizeRow(SizeRowTemplate):
    """One line on the size list (Pages/SizeList). item = {label, text, off} (off = how far it may be off, or "")."""

    def __init__(self, **properties):
        super().__init__(**properties)
        for k in ("label", "text", "off"):
            self.dom_nodes[k].textContent = self.item.get(k) or ""
