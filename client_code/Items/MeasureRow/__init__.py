from anvil import *

from ._anvil_designer import MeasureRowTemplate

ICONS = {"fit": "ic-box", "door": "ic-door"}


class MeasureRow(MeasureRowTemplate):
    """A saved measurement, a kept furniture box or a doorway (scan page, share page: the Measurements card).
    item = {kind: "measure" | "fit" | "door", id, i, label, text, can_edit}; raises x-del (kind, id) and x-edit (kind, id,
    label: rename a measurement, change a doorway) on the panel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        m = self.item
        kind = m.get("kind")
        self.label.text = m.get("label") or ("Box" if kind == "fit" else "Measurement %d" % (int(m.get("i") or 0) + 1))
        self.value.text = m.get("text") or ""
        self.icon.classes[ICONS.get(kind or "", "ic-ruler")] = True
        self.row.classes["fit"] = kind in ICONS
        self.del_button.visible = bool(m.get("can_edit"))
        self.edit_button.visible = bool(m.get("can_edit")) and kind != "fit"
        self.del_button.tooltip = "Delete " + (self.label.text or "")
        self.edit_button.tooltip = ("Change " if kind == "door" else "Rename ") + (self.label.text or "")

    @handle("edit_button", "click")
    def edit_button_click(self, **event_args):
        self.parent.raise_event("x-edit", kind=self.item.get("kind"), id=self.item.get("id"), label=self.item.get("label") or "")

    @handle("del_button", "click")
    def del_button_click(self, **event_args):
        self.parent.raise_event("x-del", kind=self.item.get("kind"), id=self.item.get("id"))
