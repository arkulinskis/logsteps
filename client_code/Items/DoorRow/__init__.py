from anvil import *

from ._anvil_designer import DoorRowTemplate


class DoorRow(DoorRowTemplate):
    """One doorway or hallway in Dialogs/WayIn. item = {door, name, size, verdict (ok | tight | no | ""), text};
    raises x-edit / x-del (door) on the panel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        i = self.item
        self.name_text.text, self.size.text, self.answer.text = i["name"], i["size"], i["text"]
        self.answer.visible = bool(i["text"])
        v = i["verdict"]
        self.answer.role = ["wi-answer", "wi-" + (v or "none")]
        self.icon.classes["ic-check" if v == "ok" else "ic-ruler" if v == "tight" else "ic-x" if v == "no" else "ic-door"] = True
        self.icon.classes["wi-" + (v or "none")] = True
        self.edit_button.tooltip, self.del_button.tooltip = "Change " + i["name"], "Delete " + i["name"]

    @handle("edit_button", "click")
    def edit_button_click(self, **event_args):
        self.parent.raise_event("x-edit", door=self.item["door"])

    @handle("del_button", "click")
    def del_button_click(self, **event_args):
        self.parent.raise_event("x-del", door=self.item["door"])
