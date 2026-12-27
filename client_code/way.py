"""The way in on any page with a 3D view: does this piece of furniture get through the doors and hallways to this room?

    self.way = way.Way(self.viewer, scan, save)      save(op, item) keeps a change and returns the new list, or None
    viewer "way_asked"  -> self.way.open(box)        Dialogs/WayIn: every doorway with its answer, add, change, delete
    viewer "picked"     -> if self.way.picked(point): return      (a doorway is being marked with two taps)
Without `save` (visitors) the doors a person adds stay on their own screen. The sums are LS.wayIn (ls-tools.js)."""
import json

import anvil

from . import ls, state


class Way:
    def __init__(self, viewer, scan, save=None):
        self.viewer, self.scan, self.save = viewer, scan, save
        self.box, self.draft, self.points = None, None, []

    def open(self, box=None, draft=None):
        from .Dialogs.WayIn import WayIn
        self.box = box or self.box
        out = anvil.alert(WayIn(self, draft), buttons=[], role="app-dialog", dismissible=True)
        if out:  # "Mark it in the room": the dialog comes back after two taps
            self.draft, self.points = out, []
            if not self.viewer.pick("Tap one side of the opening."):
                self.draft = None
                state.toast("The room is still loading.", "error")
                return
            self.viewer.scroll_into_view(smooth=True)

    def picked(self, point):
        """True when the tap belonged to a doorway being marked."""
        if self.draft is None:
            return False
        if not point:
            self.viewer.pick("Tap right on the wall or the door frame.")
            return True
        self.points.append(point)
        if len(self.points) < 2:
            self.viewer.pick("Now the other side of the opening.")
            return True
        draft, self.draft = self.draft, None
        a, b = self.points
        k = float(self.scan.get("scale_k") or 1)
        wide = ((a[0] - b[0]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5 * k
        if not 0.3 <= wide <= 10:
            state.toast("Those two points are %s apart. Mark the left and the right side of the opening." % ls.fmt_len(wide), "error")
            self.open(draft=draft)
            return True
        self.open(draft=dict(draft, a=a, b=b, w=None))
        return True

    def doors(self):
        return self.scan.get("doors") or []

    def change(self, op, item):
        """Keep one doorway (put) or drop it (del). False when it wasn't saved."""
        if self.save is not None:
            items = self.save(op, item)
            if items is None:
                return False
        else:
            item = item if item.get("id") else dict(item, id=str(ls.LS.newId()))
            rest = self.doors()
            if op == "del":
                items = [d for d in rest if d["id"] != item["id"]]
            elif any(d["id"] == item["id"] for d in rest):
                items = [item if d["id"] == item["id"] else d for d in rest]
            else:
                items = rest + [item]
        self.scan["doors"] = items
        self.viewer.set_doors(items)
        return True

    def answers(self):
        """{verdict, doors: [{id, name, size, verdict, how, text}]} for the box, or None without one."""
        if not self.box:
            return None
        return json.loads(ls.LS.wayIn(json.dumps(self.box), json.dumps(self.doors()), self.scan.get("scale_k") or 1,
                                      self.scan.get("scale_source") or "estimated"))
