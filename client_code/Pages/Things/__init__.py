import datetime
import json

import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import ThingsTemplate
from ... import ls, router, state


class Things(ThingsTemplate):
    """#things (everything) and #things/<scan id> (one room, with its 3D view to mark things in): the home inventory for the
    owner alone. Server: Things.py; nothing of it is part of a shared room, a home, a package or a copy."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        state.heading(self.title, 1)
        self.room_id = args[0] if args else None
        self.things: list = []
        self.rooms: list = []
        self.room: dict = {}
        self.marking = ""
        self.list.add_event_handler("x-act", self._act)
        r: dict = anvil.server.call("get_things", self.room_id)
        good = bool(r.get("ok"))
        self.missing.visible, self.page_part.visible = not good, good
        if not good:
            self.missing_text.text = str(r.get("error") or "")
            return
        self.things, self.rooms, self.room = r["things"], r["rooms"], r.get("room") or {}
        ready = bool(self.room) and self.room.get("status") == "ready"
        self.room_part.visible = ready
        self.title.text = "What stands in " + self.room["title"] if self.room else "Home inventory"
        state.set_attr(self.back_link, "href", router.href("scan", self.room_id) if self.room else "#home")
        self.dom_nodes["back_text"].textContent = "Back to the room" if self.room else "Your rooms"
        self.all_link.visible = bool(self.room)
        self.dom_nodes["printed"].textContent = "List of %s." % ls.fmt_date(datetime.date.today().isoformat())
        self.draw()

    @handle("", "show")
    def form_show(self, **event_args):
        if self.room_part.visible and not self.viewer.is_ready():
            self.viewer.show_scan(self.room)

    def leave(self):
        self.viewer.dispose()

    # ---- drawing
    def _money(self, value, cur):
        return "%s %s" % ("{:,.2f}".format(value) if value != int(value) else "{:,}".format(int(value)), cur) if value is not None else ""

    def draw(self):
        rows, totals = [], {}
        for t in self.things:
            words = [] if self.room else [t["place"] or "No room"]
            if t["serial"]:
                words.append("Serial number " + t["serial"])
            if t["bought"]:
                words.append("bought " + ls.fmt_date(t["bought"]))
            if t["value"] is not None:
                totals[t["currency"]] = totals.get(t["currency"], 0) + t["value"]
            rows.append(dict(t, words=" · ".join(words), money=self._money(t["value"], t["currency"]), spot=bool(t["p"]) and bool(self.room)))
        self.list.items = rows
        self.empty.visible = not rows
        self.out_part.visible = bool(rows)
        no_value = len([t for t in self.things if t["value"] is None])
        self.total.text = "%s · %s%s" % (state.plural(len(rows), "thing"), " + ".join(self._money(round(v, 2), c) for c, v in sorted(totals.items())) or "no values yet",
                                         ", %d without a value" % no_value if no_value and totals else "") if rows else ""
        if self.room:
            self.viewer.set_pins([{"p": t["p"], "label": t["name"], "note": "", "color": "gold"} for t in self.things if t["p"]])

    @handle("viewer", "ready")
    def viewer_ready(self, **event_args):
        self.draw()

    # ---- adding and changing
    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        self._edit(None)

    def _act(self, what="", id="", **event_args):
        t = next((x for x in self.things if x["id"] == id), None)
        if t is None:
            return
        if what == "edit":
            self._edit(t)
        elif t["p"]:
            ls.LS.lookAtSpot(self.viewer.engine(), json.dumps({"p": t["p"], "r": 0.2}))
            self.viewer.scroll_into_view(smooth=True)

    def _edit(self, t):
        from ...Dialogs.ThingEdit import ThingEdit
        out = alert(ThingEdit(t, self.rooms, self.room_id, bool(self.room) and self.viewer.is_ready()), buttons=[], role="app-dialog", dismissible=True)
        if not out:
            return
        if out == "delete":
            if ls.ask("Its photo and receipt go too.", 'Delete "%s"?' % t["name"], "Delete") and state.call("delete_thing", t["id"]):
                self.things = [x for x in self.things if x["id"] != t["id"]]
                self.draw()
            return
        new = self._save(t["id"] if t else None, out["values"])
        if new and out["spot"] and new["scan"] == self.room_id:
            self.marking = new["id"]
            self.viewer.pick("Tap %s in the room." % new["name"])
            self.viewer.scroll_into_view(smooth=True)
        elif new:
            state.toast("Saved. Only you can see it", "ok")

    def _save(self, thing_id, values):
        r = state.call("save_thing", thing_id, values)
        if not r:
            return None
        new = r["thing"]
        if any(x["id"] == new["id"] for x in self.things):
            self.things = [new if x["id"] == new["id"] else x for x in self.things]
        else:
            self.things = self.things + [new]
        if self.room:
            self.things = [x for x in self.things if x["scan"] == self.room_id]   # moved to another room
        self.draw()
        return new

    @handle("viewer", "picked")
    def viewer_picked(self, point=None, **event_args):
        if not self.marking:
            return
        if not point:
            self.viewer.pick("Tap right on the thing.")
            return
        thing_id, self.marking = self.marking, ""
        if self._save(thing_id, {"p": point}):
            state.toast("Marked. Only you can see it", "ok")

    # ---- for the insurer
    @handle("print_button", "click")
    def print_button_click(self, **event_args):
        window.print()

    @handle("csv_button", "click")
    def csv_button_click(self, **event_args):
        rows = [["Name", "Room", "Value", "Currency", "Bought", "Serial number", "Note", "Photo", "Receipt"]]
        rows += [[t["name"], t["place"], "" if t["value"] is None else t["value"], t["currency"] if t["value"] is not None else "", t["bought"], t["serial"], t["note"],
                  "yes" if t["photo"] else "no", "yes" if t["receipt"] else "no"] for t in self.things]
        ls.LS.saveText(ls.csv_text(rows), "home inventory.csv")
        state.toast("Spreadsheet saved", "ok")
