import json

from anvil import *
from anvil.js import window

from ._anvil_designer import RoomTableTemplate
from ... import ls


class RoomTable(RoomTableTemplate):
    """Small 3D rooms on a table (LS.roomTable). Starts when it is on the page AND has rooms, whichever comes last."""

    def __init__(self, **properties):
        self.mode, self.edit = "shelf", False
        self.h = ls.NULL
        self._rooms: list = []
        self._shown = False
        super().__init__(**properties)

    def set_rooms(self, rooms):
        self._rooms = list(rooms or [])
        if self.h is not None:
            self.h.setRooms(json.dumps(self._rooms))
        else:
            self._start()

    def _start(self):
        if not self._shown or not self._rooms or self.h is not None or window.get("ND") is None:
            return
        hooks = ls.js_value({})
        hooks["select"], hooks["moved"], hooks["loaded"] = self._select, self._moved, self._loaded
        self.h = ls.LS.roomTable(self.dom_nodes["stage"], json.dumps(self._rooms),
                                 json.dumps({"mode": self.mode, "edit": bool(self.edit)}), hooks)

    def _select(self, room_id):
        self.raise_event("selected", id=str(room_id))

    def _loaded(self):
        self.raise_event("loaded")

    def _moved(self, place_json):
        self.raise_event("moved", place=json.loads(place_json or "{}"))

    # what the page's buttons call (nothing happens without WebGL: the list on the page still works)
    def select(self, room_id):
        if self.h is not None:
            self.h.select(room_id)

    def step(self, n):
        if self.h is not None:
            self.h.step(n)

    def turn(self, deg):
        if self.h is not None:
            self.h.turn(deg)

    def nudge(self, dx, dz):
        if self.h is not None:
            self.h.nudge(dx, dz)

    def view(self, name):
        if self.h is not None:
            self.h.view(name)

    def spin(self, deg):
        if self.h is not None:
            self.h.spin(deg)

    def zoom(self, factor):
        if self.h is not None:
            self.h.zoom(factor)

    def join(self, room_a, door_a, room_b, door_b):
        """Put room b against room a so that these two doorways face each other. False if the small copies aren't loaded yet."""
        return bool(self.h is not None and self.h.join(room_a, door_a, room_b, door_b))

    def joined(self):
        """[(title, title)] of the rooms whose doorways now meet."""
        return json.loads(str(self.h.joined())) if self.h is not None else []

    def picture(self, w, h):
        return str(self.h.picture(w, h) or "") if self.h is not None else ""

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
