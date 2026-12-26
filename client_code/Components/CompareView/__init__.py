import json

from anvil import *

from ._anvil_designer import CompareViewTemplate
from ... import ls


class CompareView(CompareViewTemplate):
    """Before and after in one 3D view (LS.compareRooms). Starts once it is on the page and has a pair."""

    def __init__(self, **properties):
        self.h = ls.NULL
        self._pair: dict = {}
        self._shown = False
        super().__init__(**properties)

    def show_pair(self, pair):
        self._pair = pair or {}
        self.dispose()
        self._start()

    def _start(self):
        if not self._shown or not self._pair or self.h is not None:
            return
        view = self.dom_nodes["view"]
        view.innerHTML = ""
        self.dom_nodes["bar"].innerHTML = ""
        hooks = ls.js_value({})
        hooks["ready"], hooks["changes"], hooks["align"] = self._ready, self._changes, self._align
        self.h = ls.LS.compareRooms(view, self.dom_nodes["bar"], json.dumps(self._pair), hooks)

    def _ready(self, info_json):
        self.raise_event("ready", info=json.loads(info_json))

    def _changes(self, rows_json):
        self.raise_event("changes", rows=json.loads(rows_json))

    def _align(self, align_json):
        self.raise_event("aligned", align=json.loads(align_json))

    def go_to(self, i):
        if self.h is not None and self.h.ready():
            self.h.show(i)

    def name_change(self, i, name, out):
        """The owner's words for change i, or leaving it out. Returns the whole list to save, or None."""
        got = self.h.name(i, name, out) if self.h is not None and self.h.ready() else ""
        return json.loads(str(got)) if got else None

    def look(self, name):
        if self.h is not None and self.h.ready():
            self.h.look_(name)

    def pictures(self):
        """JSON with the pictures and the list for the printed sheet, or "" while the rooms load."""
        return str(self.h.pictures() or "") if self.h is not None and self.h.ready() else ""

    def dispose(self):
        if self.h is not None:
            self.h.dispose()
            self.h = ls.NULL

    @handle("", "show")
    def form_show(self, **event_args):
        self._shown = True
        self._start()

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._shown = False
        self.dispose()
