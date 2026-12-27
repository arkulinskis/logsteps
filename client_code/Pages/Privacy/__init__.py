import json

import anvil.server
from anvil import *

from ._anvil_designer import PrivacyTemplate
from ... import ls, router, state

ASK = {"face": "Is this somebody's face?", "paper": "Is there something to read on this?", "screen": "Is this a screen that shows something private?"}


class Privacy(PrivacyTemplate):
    """#privacy/<scan id>[/pictures] (owner): what nobody else should see. Spots marked in the 3D model are smeared into flat
    colours in everything others get (server_code/Privacy.py makes the copies). LS.findPrivate looks for faces, papers and
    screens on this device and only asks; the owner answers, marks more by hand and says "it can be shown". Below that the
    camera pictures, every one of them looked at before they can be shared (LS.frameCheck)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        state.heading(self.title, 1)
        state.live(self.find_text)
        self.scan_id = args[0] if args else ""
        self.jump = len(args) > 1 and args[1] == "pictures"
        self.scan: dict = {}
        self.blur: dict = {}
        self.maybe: list = []
        self.frames = ls.NULL
        self.sel = ""
        self.marks_list.add_event_handler("x-act", self._mark_act)
        self.question.visible = False
        r: dict = anvil.server.call("get_scan", self.scan_id) if self.scan_id else {}
        s = r.get("scan") or {}
        good = bool(r.get("ok") and s.get("status") == "ready" and s.get("mine"))
        self.missing.visible, self.page_part.visible = not good, good
        if not good:
            self.missing_text.text = r.get("error") or "Open one of your own rooms that is ready in 3D."
            return
        self.scan, self.blur = s, s["blur"]
        self.title.text = "Before you share " + s["title"]
        state.set_attr(self.back_link, "href", router.href("scan", self.scan_id))
        self.pics_part.visible = bool(s.get("frames"))
        self.pics_text.text = "%s from your walk. Nobody else sees them unless you share the footage, and you can only do that after looking at each one." % (
            state.plural(s.get("frames") or 0, "camera picture"))
        self._draw()

    @handle("", "show")
    def form_show(self, **event_args):
        if self.scan and not self.viewer.is_ready():
            self.viewer.show_scan(self.scan)
        if self.scan and self.jump and self.pics_part.visible:
            self.jump = False
            self.pics_button_click()

    def leave(self):
        self.viewer.dispose()
        if self.frames is not None:
            self.frames.dispose()
            self.frames = ls.NULL

    @handle("viewer", "ready")
    def viewer_ready(self, **event_args):
        self._show()

    def _show(self):
        """Blur what is marked, and draw a ball around every spot (yellow = only a question so far)."""
        marks = self.blur.get("marks") or []
        self.viewer.blur(marks)
        now = self.maybe[:1]
        self.viewer.show_marks(marks + now, self.sel)

    def _draw(self):
        marks = self.blur.get("marks") or []
        k = float(self.scan.get("scale_k") or 1)
        self.marks_list.items = [dict(m, n=i + 1, across=ls.fmt_len(m["r"] * 2 * k)) for i, m in enumerate(marks)]
        self.marks_list.visible, self.no_marks.visible = bool(marks), not marks
        looked = bool(self.blur.get("looked"))
        self.done_text.text = (
            "You said this room can be shown as it is now." if looked else
            "This version is new. Others can't see it until you have looked at it: the spots you blurred belong to the version before." if self.blur.get("state") == "redo"
            else "Walk through the room yourself once. When nothing is left that others shouldn't see, say so here.")
        self.done_button.text = "Go to sharing" if looked else "I've looked, it can be shown"
        self._show()

    def _keep(self, r):
        if r:
            self.blur = r["blur"]
            self._draw()
        return bool(r)

    # ---- searching, on this device
    @handle("find_button", "click")
    def find_button_click(self, **event_args):
        h = self.viewer.engine()
        if h is None:
            state.toast("The room is still loading.", "error")
            return
        self.find_button.enabled = False
        self.find_text.text = "Looking. This happens on your device, nothing is sent anywhere."
        try:
            self.maybe = json.loads(str(ls.LS.findPrivate(h, json.dumps(self.scan), self._progress)))
        finally:
            self.find_button.enabled = True
        have = self.blur.get("marks") or []
        self.maybe = [m for m in self.maybe if not any(sum((m["p"][i] - o["p"][i]) ** 2 for i in range(3)) < o["r"] ** 2 for o in have)]
        n = len(self.maybe)
        self.find_text.text = (("%s to look at. " % state.plural(n, "place")) if n else "We found nothing. That doesn't mean there is nothing. ") + (
            "We miss things and we ask about things that are harmless, so walk through the room yourself as well.")
        self.find_button.text = "Look again"
        self._next()

    def _progress(self, share):
        self.find_text.text = "Looking, %d%%. This happens on your device, nothing is sent anywhere." % round(float(share) * 100)

    def _next(self):
        self.question.visible = bool(self.maybe)
        if self.maybe:
            m = self.maybe[0]
            self.ask_text.text = ASK.get(m.get("kind") or "", "Should this be blurred?")
            ls.LS.lookAtSpot(self.viewer.engine(), json.dumps(m))
        self._show()

    @handle("yes_button", "click")
    def yes_button_click(self, **event_args):
        m = self.maybe[0]
        if self._keep(state.call("change_mark", self.scan_id, "put", {"id": m["id"], "p": m["p"], "r": m["r"], "kind": m["kind"]})):
            self.maybe = self.maybe[1:]
            self._next()

    @handle("no_button", "click")
    def no_button_click(self, **event_args):
        self.maybe = self.maybe[1:]
        self._next()

    # ---- by hand
    @handle("mark_button", "click")
    def mark_button_click(self, **event_args):
        if not self.viewer.pick("Tap what nobody else should see."):
            state.toast("The room is still loading.", "error")
            return
        self.viewer.scroll_into_view(smooth=True)

    @handle("viewer", "picked")
    def viewer_picked(self, point=None, **event_args):
        if not point:
            state.toast("Tap right on the thing you want to blur.", "error")
            return
        self.sel = str(ls.LS.newId())
        r = 0.18 / float(self.scan.get("scale_k") or 1)
        if self._keep(state.call("change_mark", self.scan_id, "put", {"id": self.sel, "p": point, "r": r, "kind": "other"})):
            state.toast("Blurred. Make it bigger or smaller in the list", "ok")

    def _mark_act(self, what="", id="", **event_args):
        m = next((x for x in self.blur.get("marks") or [] if x["id"] == id), None)
        if m is None:
            return
        self.sel = id
        if what == "show":
            ls.LS.lookAtSpot(self.viewer.engine(), json.dumps(m))
            self._show()
        elif what == "del":
            self._keep(state.call("change_mark", self.scan_id, "del", {"id": id}))
        else:
            self._keep(state.call("change_mark", self.scan_id, "put", dict(m, r=m["r"] * (1.3 if what == "bigger" else 0.77))))

    # ---- it can be shown
    @handle("done_button", "click")
    def done_button_click(self, **event_args):
        if self.blur.get("looked"):
            router.go("scan", self.scan_id)
            return
        if not self._keep(state.call("looked_at_room", self.scan_id, self.blur["n"])):
            return
        if self.blur.get("marks"):
            r = state.call("make_safe_copies", self.scan_id)
            if not r:
                return
        state.toast("Noted. Others get the room without what you blurred", "ok")

    # ---- the camera pictures
    @handle("pics_button", "click")
    def pics_button_click(self, **event_args):
        self.pics_button.visible = False
        node = self.dom_nodes["frames"]
        hooks = ls.js_value({})
        hooks["done"] = self._pictures_done
        self.frames = ls.LS.frameCheck(node, self.scan_id, hooks)
        self.pics_part.scroll_into_view(smooth=True)

    def _pictures_done(self):
        state.toast("All pictures looked at", "ok")
