from anvil import *

from ._anvil_designer import MarkRowTemplate

NAMES = {"face": "A face", "paper": "A paper", "screen": "A screen", "other": "A spot"}


class MarkRow(MarkRowTemplate):
    """One blurred spot (Pages/Privacy). item = {id, p, r, kind, n, across}; raises x-act (what = show | bigger | smaller | del, id)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        i = self.item
        name = "%s, %d" % (NAMES.get(i.get("kind") or "", "A spot"), i["n"])
        self.name_text.text, self.size.text = name, i["across"] + " across"
        for b, what in ((self.show_button, "Look at"), (self.smaller_button, "Smaller:"), (self.bigger_button, "Bigger:"), (self.del_button, "Stop blurring")):
            b.tooltip = "%s %s" % (what, name.lower())

    def _act(self, what):
        self.parent.raise_event("x-act", what=what, id=self.item["id"])

    @handle("show_button", "click")
    def show_button_click(self, **event_args):
        self._act("show")

    @handle("smaller_button", "click")
    def smaller_button_click(self, **event_args):
        self._act("smaller")

    @handle("bigger_button", "click")
    def bigger_button_click(self, **event_args):
        self._act("bigger")

    @handle("del_button", "click")
    def del_button_click(self, **event_args):
        self._act("del")
