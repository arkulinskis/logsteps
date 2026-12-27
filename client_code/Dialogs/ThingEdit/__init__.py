import json

from anvil import *

from ._anvil_designer import ThingEditTemplate
from ... import ls, state

CURRENCIES = ["CAD", "USD", "EUR", "GBP", "CHF", "AUD", "NZD", "SEK", "NOK", "DKK", "PLN", "JPY"]


class ThingEdit(ThingEditTemplate):
    """New thing / change a thing of the home inventory. Closes with {"values": ..., "spot": True when it should be marked in the
    room next}, "delete", or None. Pictures are made smaller on this device before they are sent."""

    def __init__(self, thing=None, rooms=None, room_id=None, can_mark=False, **properties):
        super().__init__(**properties)
        t = thing or {}
        self.thing, self.photo, self.receipt = t, None, None
        self.heading.text = "Change this" if t else "Add a thing"
        state.heading(self.heading, 2)
        self.name_box.text, self.serial_box.text, self.note_box.text = t.get("name") or "", t.get("serial") or "", t.get("note") or ""
        self.value_box.text = "" if t.get("value") is None else str(t["value"]).rstrip("0").rstrip(".") if "." in str(t["value"]) else str(t["value"])
        cur = t.get("currency") or state.store_get("ls.currency", "CAD")
        self.currency_box.items = CURRENCIES if cur in CURRENCIES or not cur else CURRENCIES + [cur]
        self.currency_box.selected_value = cur or "CAD"
        self.dom_nodes["bought"].value = t.get("bought") or ""
        self.room_box.items = [("No room", "")] + [(r["title"], r["id"]) for r in rooms or []]
        self.room_box.selected_value = (t.get("scan") if t else room_id) or ""
        self.mark_button.visible = can_mark
        self.mark_button.text = "Save and mark it again" if t.get("p") else "Save and mark it in the room"
        self.del_button.visible = bool(t)
        self.dom_nodes["photo_file"].addEventListener("change", self._photo_chosen)
        self.dom_nodes["receipt_file"].addEventListener("change", self._receipt_chosen)
        self._show_files()

    def _show_files(self):
        pic = self.thing.get("photo") if self.photo is None else self.photo
        self.dom_nodes["pic"].style.display = "" if pic else "none"
        if pic:
            self.dom_nodes["pic"].src = pic
        self.photo_off.visible = bool(pic)
        rec = self.thing.get("receipt_name") or ("a file" if self.thing.get("receipt") else "") if self.receipt is None else self.receipt.get("name") if self.receipt else ""
        self.receipt_text.text = "Kept: " + rec if rec else ""
        self.receipt_text.visible = self.receipt_off.visible = bool(rec)

    def _say(self, text):
        self.message.text, self.message.visible = text, bool(text)

    def _photo_chosen(self, event):
        got = str(ls.LS.shrink(event.target, 1200, 360 * 1024) or "")
        self._say("" if got else "That picture can't be read. Use a JPEG or PNG.")
        if got:
            self.photo = got
            self._show_files()

    def _receipt_chosen(self, event):
        got = json.loads(str(ls.LS.readFile(event.target, 900 * 1024)))
        self._say(got.get("error") or "")
        if got.get("data"):
            self.receipt = got
            self._show_files()

    @handle("photo_off", "click")
    def photo_off_click(self, **event_args):
        self.photo = ""
        self._show_files()

    @handle("receipt_off", "click")
    def receipt_off_click(self, **event_args):
        self.receipt = {}
        self._show_files()

    def _close(self, spot):
        name = (self.name_box.text or "").strip()
        if not name:
            self._say("What is it? Give it a name.")
            return
        value = str(self.value_box.text or "").strip().replace(" ", "")
        if "," in value and "." not in value and len(value) - value.rfind(",") <= 3:
            value = value.replace(",", ".")   # 449,95
        value = value.replace(",", "")
        try:
            number = float(value) if value else None
        except ValueError:
            self._say("Type the value as a number, like 450.")
            return
        v = {"name": name, "value": number, "currency": self.currency_box.selected_value or "", "serial": self.serial_box.text or "",
             "bought": str(self.dom_nodes["bought"].value or ""), "note": self.note_box.text or "", "scan": self.room_box.selected_value or None}
        if not v["scan"]:
            v["place"] = self.thing.get("place") or "" if not self.thing.get("scan") else ""
        if self.photo is not None:
            v["photo"] = self.photo
        if self.receipt is not None:
            v["receipt"] = self.receipt or ""
        state.store_set("ls.currency", v["currency"])
        self.raise_event("x-close-alert", value={"values": v, "spot": spot})

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        self._close(False)

    @handle("mark_button", "click")
    def mark_button_click(self, **event_args):
        self._close(True)

    @handle("del_button", "click")
    def del_button_click(self, **event_args):
        self.raise_event("x-close-alert", value="delete")

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
