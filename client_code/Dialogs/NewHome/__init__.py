from anvil import *

from ._anvil_designer import NewHomeTemplate
from ... import ls, state


class NewHome(NewHomeTemplate):
    """Start a home from rooms that are ready. Closes with {title, ids}, or None. limit = rooms a home may hold."""

    def __init__(self, scans, limit=3, **properties):
        super().__init__(**properties)
        state.heading(self.heading, 2)
        self.limit = limit
        self.intro.text = "Choose the rooms, then place them next to each other. It stays private until you share it."
        self.items = [{"id": s["id"], "title": s["title"], "meta": ls.size_line(s), "on": i < min(limit, 3)} for i, s in enumerate(scans)]
        self.rooms.items = self.items
        self.rooms.add_event_handler("x-ticked", self._ticked)

    def _ticked(self, **event_args):
        n = len([r for r in self.items if r["on"]])
        self.message.visible = n > self.limit
        self.message.text = "This home can hold %d rooms. Untick %d." % (self.limit, n - self.limit)

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)

    @handle("make_button", "click")
    def make_button_click(self, **event_args):
        ids = [r["id"] for r in self.items if r["on"]]
        if not ids or len(ids) > self.limit:
            self.message.text = "Tick at least one room." if not ids else self.message.text
            self.message.visible = True
            return
        self.raise_event("x-close-alert", value={"title": (self.name_box.text or "").strip(), "ids": ids})
