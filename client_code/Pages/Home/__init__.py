from anvil import *

from ._anvil_designer import HomeTemplate
from ... import groups, ls, router, state

FILTERS = ["all", "ready", "pending", "shared"]


class Home(HomeTemplate):
    """#home (Operate): the member's library of rooms. Totals, filters (all / ready / on its way / shared, remembered
    in the browser), the scan station's status, the cards (Items/ScanCard) and tips. While a scan is on its way it
    polls poll_scans every 5 s quietly (Timer) and reloads when one becomes ready."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        state.heading(self.hello, 1)
        state.heading(self.empty_title, 2)
        self.filter = state.store_get("lib.filter", "all")
        if self.filter not in FILTERS:
            self.filter = "all"
        self.data: dict = {}
        self.groups: dict = {}
        self.models: list = []
        self.sel = ""
        self.together_part.visible = False
        self.load()
        self.load_groups()

    def load(self):
        d = state.call("get_library")
        if not d:
            return
        self.data = d
        self.draw()
        if d.get("sample_added"):
            state.toast("We added a sample room so you can try everything. Delete it whenever you like.")
        self.schedule()

    def _visible(self):
        f = self.filter
        out = []
        for s in self.data["scans"]:
            if f == "ready" and s["status"] != "ready":
                continue
            if f == "pending" and s["status"] == "ready":
                continue
            if f == "shared" and s["visibility"] == "private":
                continue
            out.append(s)
        return out

    def draw(self):
        d, me = self.data, state.me() or {}
        t = d["totals"]
        first = (me.get("name") or "there").split(" ")[0]
        self.hello.text = ("Hello, " if t["scans"] else "Welcome, ") + first
        self.lead.text = ("%s, %d ready in 3D, %d shared." % (state.plural(t["scans"], "room"), t["ready"], t["shared"])) if t["scans"] else \
            "Scan your first room: walk around it slowly with your phone."
        self.draw_shelf()
        for key, b in zip(FILTERS, [self.f_all, self.f_ready, self.f_pending, self.f_shared]):
            b.role = ["seg", "on"] if key == self.filter else ["seg"]
        self.draw_station(d["station"])
        items = self._visible()
        if items and self.filter == "all":
            items = items + [{"_new": True}]
        self.cards.items = items
        self.cards.visible = bool(items)
        self.empty.visible = not items
        f = self.filter
        self.empty_title.text = "No rooms yet" if f == "all" else "Nothing here"
        self.empty_text.text = ("Open a ready room and choose who can see it." if f == "shared" else
                                "Every scan is ready." if f == "pending" else "Scan a room with your phone, or import a model.")
        if t["scans"] <= 2:
            self.dom_nodes["tips"].setAttribute("open", "")
        else:
            self.dom_nodes["tips"].removeAttribute("open")

    # ---- the shelf of small 3D rooms (their mini files, never the full scans)
    def draw_shelf(self):
        models = [s for s in self.data["scans"] if s["status"] == "ready" and s.get("mini")][:12]
        self.shelf_part.visible = bool(models)
        if [m["id"] for m in models] != [m["id"] for m in self.models]:
            self.models = models
            if self.sel not in [m["id"] for m in models]:
                self.sel = models[0]["id"] if models else ""
            self.shelf.set_rooms([{k: m.get(k) for k in ("id", "title", "mini", "size", "scale_k", "area")} for m in models])
        self.s_prev.visible = self.s_next.visible = len(models) > 1
        self._shelf_text()

    def _shelf_text(self):
        s = next((m for m in self.models if m["id"] == self.sel), None)
        if s is None:
            return
        self.s_title.text, self.s_size.text = s["title"], ls.size_line(s)
        sample = s.get("source") == "sample"
        self.s_note.text = ("A sample room, made on a computer. Drag it to turn it." if sample else
                            "Sizes are estimates from your walk. Drag the room to turn it.")
        state.set_attr(self.s_open, "href", router.href("scan", s["id"]))

    @handle("shelf", "selected")
    def shelf_selected(self, id=None, **event_args):
        self.sel = id or self.sel
        self._shelf_text()

    def _step(self, n):
        ids = [m["id"] for m in self.models]
        if self.sel in ids:
            self.sel = ids[(ids.index(self.sel) + n) % len(ids)]
            self.shelf.select(self.sel)
            self._shelf_text()

    @handle("s_prev", "click")
    def s_prev_click(self, **event_args):
        self._step(-1)

    @handle("s_next", "click")
    def s_next_click(self, **event_args):
        self._step(1)

    @handle("s_turn", "click")
    def s_turn_click(self, **event_args):
        self.shelf.turn(90)

    # ---- homes and before-and-afters
    def load_groups(self):
        d = state.call_quiet("get_homes")
        if not d or not d.get("ready"):  # not signed in any more, or the new tables aren't accepted in Anvil yet
            return
        self.groups = d
        self.together_part.visible = True
        rows = [{"href": router.href("place", h["id"]), "icon": "home", "title": h["title"], "meta": "%s, about %s%s" % (
            state.plural(h["count"], "room"), ls.fmt_area(h["area"]), ", shared" if h["shared"] else "")} for h in d["homes"]]
        rows += [{"href": router.href("compare", c["id"]), "icon": "layers", "title": c["title"], "meta": "%s, then %s%s" % (
            c["before"], c["after"], ", shared" if c["shared"] else "")} for c in d["compares"]]
        self.groups_list.items = rows
        self.groups_list.visible, self.no_groups.visible = bool(rows), not rows

    @handle("new_home", "click")
    def new_home_click(self, **event_args):
        groups.new_home(self.data.get("scans") or [], self.groups["limits"])

    @handle("new_compare", "click")
    def new_compare_click(self, **event_args):
        groups.new_compare(self.data.get("scans") or [])

    def draw_station(self, st):
        self.station.classes["on"] = bool(st.get("online"))
        q = st.get("queue") or 0
        if st.get("online"):
            self.station_text.text = "Scan computer on" + (" · " + state.plural(q, "scan") + " waiting" if q else "")
        else:
            self.station_text.text = "Scan computer off" + (" · %d waiting" % q if q else "")
        self.station_note.visible = not st.get("online")
        self.station_note.text = ("You can still scan. New scans wait in line and are not lost, but we can't say how long: it can be hours or "
                                  "even days until the computer that builds the 3D rooms is on again. Importing a 3D file works right away.")

    def _set_filter(self, key):
        self.filter = key
        state.store_set("lib.filter", key)
        self.draw()

    @handle("f_all", "click")
    def f_all_click(self, **event_args):
        self._set_filter("all")

    @handle("f_ready", "click")
    def f_ready_click(self, **event_args):
        self._set_filter("ready")

    @handle("f_pending", "click")
    def f_pending_click(self, **event_args):
        self._set_filter("pending")

    @handle("f_shared", "click")
    def f_shared_click(self, **event_args):
        self._set_filter("shared")

    # ---- polling while scans are on their way
    def _pending_ids(self):
        return [s["id"] for s in (self.data or {}).get("scans", []) if s["status"] in ("queued", "processing")]

    def schedule(self):
        self.timer.interval = 5 if self._pending_ids() else 0

    @handle("timer", "tick")
    def timer_tick(self, **event_args):
        ids = self._pending_ids()
        if not ids:
            self.timer.interval = 0
            return
        r = state.call_quiet("poll_scans", ids)
        if not r:
            return
        changed, reload = False, False
        for s in self.data["scans"]:
            u = r["scans"].get(s["id"])
            if not u:
                continue
            if u["status"] == "ready" and s["status"] != "ready":
                state.toast('"%s" is ready in 3D!' % s["title"], "ok")
                reload = True
            elif u["status"] != s["status"] or u.get("stage") != s["stage"] or u.get("progress") != s["progress"]:
                s.update(u)
                changed = True
        self.data["station"] = r["station"]
        if reload:
            self.load()
        elif changed:
            self.draw()
        else:
            self.draw_station(r["station"])
        self.schedule()

    def leave(self):
        self.timer.interval = 0
        self.shelf.dispose()
