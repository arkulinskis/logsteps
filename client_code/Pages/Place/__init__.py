import json

import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import PlaceTemplate
from ... import ls, router, state, way


class Place(PlaceTemplate):
    """A home: several rooms put together on one table.
    #place/<id>    the owner: drag rooms into place, turn them, choose which ones visitors see, share, print
    #h/<token>     anyone with the link (only the rooms ticked "Shown"); #h/example = the computer-made example
    #h/<token>/<room token>   one room of it in the full viewer
    Server: Homes.py (get_home, get_shared_home, get_home_room, update_home)."""

    def __init__(self, args=(), visitor=False, **properties):
        super().__init__(**properties)
        state.heading(self.title, 1)
        state.heading(self.room_title, 1)
        self.visitor = visitor
        self.key = args[0] if args else ""
        self.home: dict = {}
        self.others: list = []
        self.room: dict = {}
        self.sel = ""
        self.png = ls.NULL
        self.missing.visible = self.home_part.visible = self.room_part.visible = self.sheet_part.visible = False
        self.table.edit = not visitor
        self.rooms.add_event_handler("x-act", self._act)
        state.set_control_attr(self.title_box, "aria-label", "Name of this home")
        state.set_control_attr(self.add_box, "aria-label", "Room to add")
        if visitor and len(args) > 1:
            self._load_room(args[1])
            return
        r: dict = anvil.server.call("get_shared_home" if visitor else "get_home", self.key)
        if not r.get("ok"):
            self._missing(r)
            return
        self.home, self.others = r["home"], r.get("others") or []
        window.document.title = "%s · Logsteps" % self.home["title"]
        self.home_part.visible = True
        if self.home["rooms"]:
            self.sel = self.home["rooms"][0]["id"]  # as on the table: the first room starts chosen
        self.draw()
        self.table.set_rooms(self.home["rooms"])

    def _missing(self, r):
        self.missing.visible = True
        self.missing_text.text = str(r.get("error") or "The link is missing its code.")

    # ---------------------------------------------------------------- one room in full (visitors)
    def _load_room(self, room_token):
        r: dict = anvil.server.call("get_home_room", self.key, room_token)
        if not r.get("ok"):
            self._missing(r)
            return
        self.room = r["scan"]
        self.room_part.visible = True
        self.way = way.Way(self.viewer, self.room)
        self.agent.show_card(self.room.get("agent"))
        self.room_title.text = self.room["title"]
        self.back_button.text = "Back to " + (r.get("home") or "the home")
        rooms = r.get("rooms") or []
        self.room_links.visible = len(rooms) > 1
        self.room_links.items = [dict(x, home=self.key, on=x["id"] == room_token) for x in rooms]
        window.document.title = "%s · Logsteps" % self.room["title"]

    @handle("", "show")
    def form_show(self, **event_args):
        if self.room and not self.viewer.is_ready():
            self.viewer.show_scan(self.room, edit=False, keep_hint="Boxes are not kept on a shared home", way=True)

    @handle("viewer", "fit_requested")
    def viewer_fit_requested(self, **event_args):
        from ...Dialogs.FitBox import FitBox
        spec = alert(FitBox(), buttons=[], role="app-dialog", dismissible=True)
        if spec and not self.viewer.add_fit(spec):
            state.toast("The room is still loading.", "error")

    @handle("viewer", "way_asked")
    def viewer_way_asked(self, box=None, **event_args):
        self.way.open(box)

    @handle("viewer", "picked")
    def viewer_picked(self, point=None, **event_args):
        self.way.picked(point)

    @handle("back_button", "click")
    def back_button_click(self, **event_args):
        router.go("h", self.key)

    def leave(self):
        self.viewer.dispose()
        self.table.dispose()

    # ---------------------------------------------------------------- drawing
    def draw(self):
        h, edit = self.home, not self.visitor
        rooms = h["rooms"]
        self.title.visible, self.title_box.visible = not edit, edit
        self.title.text = self.title_box.text = h["title"]
        self.back_link.visible = edit
        total = sum(float(r.get("area") or 0) for r in rooms)
        bits = [state.plural(len(rooms), "room"), "%s of floor" % ls.fmt_area(total)] if rooms else ["No rooms yet"]
        if h.get("example"):
            bits.append("an example, made on a computer")
        elif self.visitor and h.get("author"):
            bits.append("shared by " + h["author"])
        self.sub.text = " · ".join(bits)
        self.table.visible = bool(rooms)
        self.sheet_button.visible = bool(rooms)
        self.move_part.visible = edit and bool(self.sel)
        self.move_name.text = next((r["title"] for r in rooms if r["id"] == self.sel), "")
        self.hint.text = ("Drag a room to move it: walls snap together. Drag the table to look around." if edit else
                          "Drag to look around. Open a room to walk through it.") if rooms else "Add a room to start."
        self.rooms.items = [dict(r, can_edit=edit, on=r["id"] == self.sel) for r in rooms]
        self._draw_doors()
        self.add_part.visible = edit and bool(self.others)
        self.add_box.items = [(o["title"], o["id"]) for o in self.others]
        self.share_part.visible, self.visitor_part.visible = edit, self.visitor
        self.notes_box.text = h.get("notes") or ""
        self.notes_text.text = h.get("notes") or "No notes."
        self.signup_link.visible = not state.me()
        if edit:
            self._draw_share()

    # ---------------------------------------------------------------- rooms joined at their doors
    def _marked(self):
        """[(room, door)] for every doorway that was marked in a scan with two taps."""
        return [(r, d) for r in self.home["rooms"] for d in r.get("doors") or [] if d.get("a") and d.get("b") and d.get("kind") == "door"]

    def _draw_doors(self):
        edit, doors = not self.visitor, self._marked()
        self.door_part.visible = edit and len(self.home["rooms"]) > 1
        rooms = {r["id"] for r, d in doors}
        self.join_row.visible = len(rooms) > 1
        items = [("%s: %s" % (r["title"], d.get("label") or "Doorway"), "%s|%s" % (r["id"], d["id"])) for r, d in doors]
        for box in (self.door_a, self.door_b):
            was = box.selected_value
            box.items = items
            if was in [v for t, v in items]:
                box.selected_value = was
        if len(rooms) > 1 and str(self.door_a.selected_value or "").split("|")[0] == str(self.door_b.selected_value or "").split("|")[0]:
            first = str(self.door_a.selected_value or items[0][1]).split("|")[0]
            self.door_b.selected_value = next(v for t, v in items if v.split("|")[0] != first)
        joined = self.table.joined()
        self.door_text.text = (
            "Mark the same doorway in two rooms (open a room, The way in, Doorway, Mark it in the room), and they can be put together there." if len(rooms) < 2
            else "Choose the same doorway as it is in both rooms. The second room is turned and moved to it; correct it by hand afterwards.") + (
            " Joined now: %s." % ", ".join("%s and %s" % (a, b) for a, b in joined) if joined else "")

    @handle("join_button", "click")
    def join_button_click(self, **event_args):
        a, b = [str(x.selected_value or "").split("|") for x in (self.door_a, self.door_b)]
        if len(a) < 2 or len(b) < 2 or a[0] == b[0]:
            state.toast("Choose a doorway in two different rooms.", "error")
            return
        if self.table.join(a[0], a[1], b[0], b[1]):
            self.sel = b[0]
            self.draw()
            state.toast("Joined at the door. Drag or turn the room if it isn't right", "ok")
        else:
            state.toast("The rooms are still loading. Try again in a moment.", "error")

    def _draw_share(self):
        on, hidden = bool(self.home["shared"]), len([r for r in self.home["rooms"] if not r["show"]])
        self.share_button.text = "Stop sharing" if on else "Share with a link"
        self.share_button.role = ["btn", "ic-lock"] if on else ["btn", "btn-primary", "ic-link"]
        self.copy_button.visible = self.see_link.visible = self.newlink_button.visible = on
        state.set_attr(self.see_link, "href", router.href("h", self.home["token"]))
        extra = (" %s hidden from them." % ("1 room is" if hidden == 1 else "%d rooms are" % hidden)) if hidden else ""
        self.share_text.text = ("Anyone with the link sees the rooms marked Shown, even if a room's own link is off." + extra if on else
                                "Only you can see this home. Sharing makes one link for all the rooms marked Shown." + extra)

    def _save(self, changes, redraw=True):
        r = ls.call_or_offer("update_home", self.home["id"], changes)
        if not r:
            return False
        self.home = r["home"]
        if redraw:
            self.draw()
        return True

    # ---------------------------------------------------------------- the table and the list
    @handle("table", "selected")
    def table_selected(self, id=None, **event_args):
        self.sel = id or ""
        self.draw()

    @handle("table", "loaded")
    def table_loaded(self, **event_args):
        if not self.visitor:
            self._draw_doors()   # a room's small copy arrived: now its doorways are known

    @handle("table", "moved")
    def table_moved(self, place=None, **event_args):
        for r in self.home["rooms"]:
            r.update((place or {}).get(r["id"]) or {})
        r = state.call_quiet("update_home", self.home["id"], {"place": place or {}})
        if not r or not r.get("ok"):
            state.toast((r or {}).get("error") or "That move wasn't saved. Check your connection.", "error")
        self._draw_doors()

    def _act(self, what="", id="", **event_args):
        room = next((r for r in self.home["rooms"] if r["id"] == id), None)
        if room is None:
            return
        if what == "pick":
            self.sel = id
            self.table.select(id)
            self.draw()
        elif what == "open":
            if self.visitor:
                router.go("h", self.key, id)
            else:
                router.go("scan", id)
        elif what == "show":
            self._save({"show": {id: not room["show"]}})
        elif what == "remove" and self._save({"remove": id}, redraw=False):
            self.others = [{"id": id, "title": room["title"]}] + self.others
            self.sel = "" if self.sel == id else self.sel
            self.draw()
            self.table.set_rooms(self.home["rooms"])
            state.toast("Taken out of this home. The scan is still in your rooms.")

    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        sid = self.add_box.selected_value
        if sid and self._save({"add": sid}, redraw=False):
            self.others = [o for o in self.others if o["id"] != sid]
            self.sel = sid
            self.draw()
            self.table.set_rooms(self.home["rooms"])
            self.table.select(sid)

    def _view(self, name):
        self.table.view(name)
        self.corner_button.role = ["seg", "ic-cube"] + (["on"] if name == "corner" else [])
        self.top_button.role = ["seg", "ic-plan"] + (["on"] if name == "top" else [])

    @handle("corner_button", "click")
    def corner_button_click(self, **event_args):
        self._view("corner")

    @handle("top_button", "click")
    def top_button_click(self, **event_args):
        self._view("top")

    @handle("spin_button", "click")
    def spin_button_click(self, **event_args):
        self._view("corner")
        self.table.spin(45)

    @handle("turn_button", "click")
    def turn_button_click(self, **event_args):
        self.table.turn(90)

    @handle("fine_button", "click")
    def fine_button_click(self, **event_args):
        self.table.turn(5)

    @handle("left_button", "click")
    def left_button_click(self, **event_args):
        self.table.nudge(-0.1, 0)

    @handle("right_button", "click")
    def right_button_click(self, **event_args):
        self.table.nudge(0.1, 0)

    @handle("back_room", "click")
    def back_room_click(self, **event_args):
        self.table.nudge(0, -0.1)

    @handle("front_room", "click")
    def front_room_click(self, **event_args):
        self.table.nudge(0, 0.1)

    # ---------------------------------------------------------------- name, notes, sharing
    @handle("title_box", "lost_focus")
    def title_box_lost_focus(self, **event_args):
        name = (self.title_box.text or "").strip()
        if name != self.home["title"]:
            if self._save({"title": name}, redraw=False):
                state.toast("Saved", "ok")
            else:
                self.title_box.text = self.home["title"]

    @handle("title_box", "pressed_enter")
    def title_box_pressed_enter(self, **event_args):
        self.title_box_lost_focus()

    @handle("notes_box", "lost_focus")
    def notes_box_lost_focus(self, **event_args):
        if (self.notes_box.text or "") != (self.home.get("notes") or "") and self._save({"notes": self.notes_box.text or ""}, redraw=False):
            state.toast("Notes saved", "ok")

    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        shown = [r for r in self.home["rooms"] if r["show"]]
        if not self.home["shared"]:
            new = next((r for r in shown if not r.get("checked") and r.get("source") != "sample"), None)
            if new is not None and not ls.may_share(new):
                return
        if self._save({"shared": not self.home["shared"]}):
            state.toast("Anyone with the link can see it" if self.home["shared"] else "The link is off. Only you can see it now", "ok")

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        ls.copy_link(ls.page_url("#h/" + self.home["token"]))

    @handle("newlink_button", "click")
    def newlink_button_click(self, **event_args):
        if ls.ask("The current link stops working. People who had it can't open the home any more.", "Make a new link?", "New link"):
            r = state.call("renew_link", "home", self.home["id"])
            if r:
                self.home["token"] = r["token"]
                self._draw_share()
                state.toast("New link made", "ok")

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        if ls.ask("The rooms stay in your list. Only this home and its link go.", 'Delete "%s"?' % self.home["title"], "Delete"):
            if state.call("delete_group", "home", self.home["id"]):
                router.go("home")

    # ---------------------------------------------------------------- the printed sheet
    @handle("sheet_button", "click")
    def sheet_button_click(self, **event_args):
        self.sheet_part.visible = True
        link = ls.page_url("#h/" + self.home["token"]) if self.home["shared"] and not self.home.get("example") else ""
        self.png = ls.LS.homeSheet(self.dom_nodes["sheet"], json.dumps(self.home), self.table.picture(1716, 1617), link)
        self.sheet_part.scroll_into_view(smooth=True)

    @handle("print_button", "click")
    def print_button_click(self, **event_args):
        window.print()

    @handle("png_button", "click")
    def png_button_click(self, **event_args):
        if self.png is not None:
            name = "".join(c for c in self.home["title"] if c.isalnum() or c in " -_").strip() or "home"
            ls.LS.savePicture(self.png.png(), name + " sheet.png")
            state.toast("Sheet saved", "ok")

    @handle("close_sheet", "click")
    def close_sheet_click(self, **event_args):
        self.sheet_part.visible = False
