from anvil import *

from ._anvil_designer import NewCompareTemplate
from ... import ls, state


class NewCompare(NewCompareTemplate):
    """Start a before and after from two ready rooms (newest first in scans). Closes with {before, after, title} or None."""

    def __init__(self, scans, first=None, **properties):
        super().__init__(**properties)
        state.heading(self.heading, 2)
        items = [("%s, %s" % (s["title"], ls.fmt_date(s.get("created"))), s["id"]) for s in scans]
        self.before_box.items = self.after_box.items = items
        ids = [s["id"] for s in scans]
        start = first if first in ids else ids[0]
        rest = [i for i in ids if i != start]
        self.after_box.selected_value = start
        self.before_box.selected_value = rest[0] if rest else start

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)

    @handle("make_button", "click")
    def make_button_click(self, **event_args):
        a, b = self.before_box.selected_value, self.after_box.selected_value
        if a == b:
            self.message.text, self.message.visible = "Choose two different scans.", True
            return
        self.raise_event("x-close-alert", value={"before": a, "after": b, "title": (self.name_box.text or "").strip()})
