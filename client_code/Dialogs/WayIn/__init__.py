from anvil import *

from ._anvil_designer import WayInTemplate
from ... import ls, state

HEAD = {"ok": "It gets in", "tight": "Tight: measure by hand before you buy", "no": "It doesn't get in this way"}


class WayIn(WayInTemplate):
    """The way in (client_code/way.py): every doorway, hallway and hallway corner between the street and the room, and
    whether the chosen piece of furniture gets through each. A width typed from a tape measure counts as it is; one marked in
    the scan carries the scan's error. Closes with a draft {kind, label, w, h, w2} when the person wants to mark it in the
    room, else None."""

    def __init__(self, way, draft=None, **properties):
        super().__init__(**properties)
        self.way, self.kind, self.item_id, self.marks = way, "door", "", {}
        self.ft = ls.units() == "ft"
        unit = "in" if self.ft else "cm"
        self.h_lbl.text = "Height (%s), if you know it" % unit
        self.w2_lbl.text = "Width after the corner (%s)" % unit
        self.unit = unit
        state.heading(self.heading, 2)
        state.live(self.verdict)
        self.rows.add_event_handler("x-edit", self._edit)
        self.rows.add_event_handler("x-del", self._delete)
        self._draw()
        self._form(draft)
        if draft or not way.doors():
            self._show_form(True)
        else:
            self._show_form(False)

    def _draw(self):
        way = self.way
        got = way.answers()
        b = way.box
        self.heading.text = "Does it get in?" if b else "The way in"
        self.what.text = "%s, %s high" % (b.get("label") or "Box", ls.fmt_box(b["w"], b["d"], b["h"])) if b else (
            "The doors and hallways your furniture has to pass. Place a piece with “Will it fit?” to check it against them.")
        k, src = float(way.scan.get("scale_k") or 1), way.scan.get("scale_source") or "estimated"
        by = {d["id"]: d for d in got["doors"]} if got else {}
        rows = []
        for d in way.doors():
            a = by.get(d["id"]) or {}
            rows.append({"door": d, "name": a.get("name") or d.get("label") or ls.DOOR_NAMES.get(d.get("kind") or "", "Doorway"),
                         "size": ls.door_size(d, k, src), "verdict": a.get("verdict") or "", "text": a.get("text") or ""})
        self.rows.items = rows
        self.rows.visible = bool(rows)
        v = got["verdict"] if got else ""
        self.verdict.visible = bool(v)
        self.verdict.text = HEAD.get(v, "")
        self.verdict.role = ["wi-verdict", "wi-" + (v or "none")]

    # ---- one doorway: new or changed
    def _shown(self, m):
        return "" if not m else round(m / 0.0254, 1) if self.ft else round(m * 100, 1)

    def _form(self, d=None):
        d = d or {}
        self.item_id = d.get("id") or ""
        self.marks = {"a": d["a"], "b": d["b"]} if d.get("a") and d.get("b") else {}
        self.label_box.text = d.get("label") or ""
        self.w_box.text, self.h_box.text, self.w2_box.text = self._shown(d.get("w")), self._shown(d.get("h")), self._shown(d.get("w2"))
        self._kind(d.get("kind") or "door")
        self.message.visible = False

    def _show_form(self, on):
        self.form_part.visible, self.add_button.visible = on, not on

    def _kind(self, kind):
        self.kind = kind
        for key, b in (("door", self.k_door), ("hall", self.k_hall), ("turn", self.k_turn)):
            b.role = ["seg", "on"] if key == kind else ["seg"]
            state.set_control_attr(b, "aria-pressed", "true" if key == kind else "false")
        self.w2_part.visible = kind == "turn"
        self.mark_button.visible = kind == "door"
        way = self.way
        marked = ""
        if self.marks and kind == "door":
            marked = ls.door_size(dict(self.marks, kind="door"), float(way.scan.get("scale_k") or 1), way.scan.get("scale_source") or "estimated")
        self.marked_text.visible = bool(marked)
        self.marked_text.text = "Marked in the room: %s. Type a width from a tape measure to replace it." % marked if marked else ""
        self.w_lbl.text = ("Width before the corner (%s)" if kind == "turn" else "Width (%s)") % self.unit
        self.mark_button.text = "Mark it again" if marked else "Mark it in the room instead"

    @handle("k_door", "click")
    def k_door_click(self, **event_args):
        self._kind("door")

    @handle("k_hall", "click")
    def k_hall_click(self, **event_args):
        self._kind("hall")

    @handle("k_turn", "click")
    def k_turn_click(self, **event_args):
        self._kind("turn")

    def _metres(self, box):
        text = str(box.text if box.text is not None else "").strip().replace(",", ".")
        if not text:
            return None
        try:
            v = float(text)
        except ValueError:
            return -1.0
        return round(v * 0.0254 if self.ft else v / 100, 3)

    def _draft(self):
        return {"id": self.item_id, "kind": self.kind, "label": (self.label_box.text or "").strip()[:40], "w": self._metres(self.w_box),
                "h": self._metres(self.h_box), "w2": self._metres(self.w2_box) if self.kind == "turn" else None}

    @handle("mark_button", "click")
    def mark_button_click(self, **event_args):
        d = self._draft()
        self.raise_event("x-close-alert", value=dict(d, w=None, h=d["h"] if d["h"] and d["h"] > 0 else None))

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        d = self._draft()
        if self.kind == "door":
            d.update(self.marks)
        need = [d["w"]] if d["w"] is not None or not d.get("a") else []
        need += [d["w2"]] if self.kind == "turn" else []
        need += [d["h"]] if d["h"] is not None else []
        if any(v is None or not 0.3 <= v <= 10 for v in need):
            self.message.text = "Each size must be between 12 and 390 inches." if self.ft else "Each size must be between 30 and 1000 cm."
            self.message.visible = True
            return
        if self.way.change("put", d):
            self._form()
            self._show_form(False)
            self._draw()

    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        self._form()
        self._show_form(True)
        self.label_box.focus()

    def _edit(self, door=None, **event_args):
        self._form(door)
        self._show_form(True)
        self.label_box.focus()

    def _delete(self, door=None, **event_args):
        if self.way.change("del", door or {}):
            self._draw()

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
