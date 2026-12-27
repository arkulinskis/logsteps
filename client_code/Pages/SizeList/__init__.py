import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import SizeListTemplate
from ... import ls, router, state

WHERE = {"phone": "The room was sized with a length its owner measured by hand.", "calibrated": "The room was sized in Studio with a known length.",
         "import": "Sizes come from the imported file.", "height": "The room was sized from the height the phone was held at.",
         "demo": "An example room, made on a computer."}


class SizeList(SizeListTemplate):
    """#list/<token>: every size of a room on one plain page, to print, copy, send or open in a spreadsheet: the room, saved
    measurements, furniture boxes and doorways, each with how far it may be off. Opens for whoever may open the room
    (Share.get_plan, the same rule as the floor plan)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        state.heading(self.title, 1)
        self.token = args[0] if args else ""
        self.scan: dict = {}
        self.sections: list = []
        r: dict = anvil.server.call("get_plan", self.token) if self.token else {"error": "The link is missing its code."}
        good = bool(r.get("ok"))
        self.missing.visible, self.page_part.visible = not good, good
        if not good:
            self.missing_text.text = str(r.get("error") or "")
            return
        self.scan = s = r["scan"]
        window.document.title = "Sizes of %s · Logsteps" % s["title"]
        self.title.text = s["title"]
        self.sub.text = " · ".join(x for x in (s.get("room_label"), "scanned " + ls.fmt_date(s["created"]) if s.get("created") else "") if x)
        state.set_attr(self.back_link, "href", router.href("scan", s["id"]) if s.get("owner_view") else router.href("s", self.token))
        self.send_button.visible = bool(s.get("shared_link")) and bool(ls.LS.canShare())
        self.draw()

    def draw(self):
        s = self.scan
        k, src = float(s.get("scale_k") or 1), s.get("scale_source") or "estimated"

        def off(m):
            return str(ls.LS.fmtTol(ls.LS.tol(m, src)))

        room = []
        size = s.get("size")
        if size:
            room = [{"label": word, "m": size[i], "text": ls.fmt_len(size[i]), "off": off(size[i])} for i, word in enumerate(("Width", "Depth", "Ceiling height"))]
        if s.get("area"):
            room.append({"label": "Floor, about", "m": "", "text": ls.fmt_area(s["area"]), "off": ""})
        lines = []
        for i, m in enumerate(s.get("measures") or []):
            d = sum((m["a"][j] - m["b"][j]) ** 2 for j in range(3)) ** 0.5 * k
            lines.append({"label": m.get("label") or "Measurement %d" % (i + 1), "m": d, "text": ls.fmt_len(d), "off": off(d)})
        boxes = [{"label": f.get("label") or "Box", "m": "", "text": ls.fmt_box(f["w"], f["d"], f["h"]), "off": "as typed"} for f in s.get("fits") or []]
        doors = []
        for d in s.get("doors") or []:
            wide = ls.LS.doorWidth(ls.js_value(d), k, src)
            doors.append({"label": d.get("label") or ls.DOOR_NAMES.get(d.get("kind") or "", "Doorway"), "m": float(wide[0]), "text": ls.door_size(dict(d, w=wide[0]), k, src),
                          "off": "as typed" if d.get("w") else str(ls.LS.fmtTol(wide[1]))})
        self.sections = [("The room", room), ("Measurements", lines), ("Furniture boxes", boxes), ("The way in", doors)]
        for part, panel, rows in ((self.room_part, self.room_rows, room), (self.lines_part, self.line_rows, lines),
                                  (self.boxes_part, self.box_rows, boxes), (self.doors_part, self.door_rows, doors)):
            panel.items, part.visible = rows, bool(rows)
        self.none_yet.visible = not lines
        self.note.text = WHERE.get(src, "The room was sized from the height we think the phone was held at, so every size can be off by several percent.") + (
            " ± is our own estimate of how far a number may be off, not a promise. Use a tape measure for anything you'll buy or cut for.")
        ft = ls.units() == "ft"
        self.u_m.role, self.u_ft.role = ["seg"] if ft else ["seg", "on"], ["seg", "on"] if ft else ["seg"]

    @handle("u_m", "click")
    def u_m_click(self, **event_args):
        ls.set_units("m")
        self.draw()

    @handle("u_ft", "click")
    def u_ft_click(self, **event_args):
        ls.set_units("ft")
        self.draw()

    @handle("print_button", "click")
    def print_button_click(self, **event_args):
        window.print()

    def _words(self):
        out = [self.scan["title"]]
        for head, rows in self.sections:
            if rows:
                out += ["", head] + ["%s: %s%s" % (r["label"], r["text"], " " + r["off"] if r["off"] else "") for r in rows]
        return "\n".join(out + ["", self.note.text or ""])

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        state.toast("List copied" if ls.LS.copy(self._words()) else "Your browser didn't let us copy. Use Print or the spreadsheet.", "ok")

    @handle("send_button", "click")
    def send_button_click(self, **event_args):
        ls.LS.share("Sizes of " + self.scan["title"], self._words(), ls.page_url("#list/" + self.token))

    @handle("csv_button", "click")
    def csv_button_click(self, **event_args):
        rows = [["Room", "Part", "Name", "Size", "May be off by", "Metres"]]
        for head, items in self.sections:
            rows += [[self.scan["title"], head, r["label"], r["text"], r["off"], round(r["m"], 3) if r["m"] != "" else ""] for r in items]
        ls.LS.saveText(ls.csv_text(rows), str(ls.LS.fileName(self.scan["title"])) + " sizes.csv")
        state.toast("Spreadsheet saved", "ok")
