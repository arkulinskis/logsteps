import json

import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import PackTemplate
from ... import ls, router, state, way

PICTURES, MOST = 5, 10
SMALL = ("Sizes are estimates from an ordinary phone video. They are not an official floor area and not meant for a contract. "
         "Have them measured on site when they matter.")


class Pack(PackTemplate):
    """A listing package: pictures, floor plan and the 3D room of one scan behind one link and in one download.
    #package/<scan id>   the owner: takes five pictures from good viewpoints at once, looks at every one, shares
    #pack/<token>        anyone with the link; #pack/example = the computer-made loft, its pictures taken in this browser
    Server: Packs.py (a package only opens while every picture was looked at and still shows the room as it is now)."""

    def __init__(self, args=(), visitor=False, **properties):
        super().__init__(**properties)
        state.heading(self.title, 1)
        state.live(self.busy)
        self.visitor = visitor
        self.key = args[0] if args else ""
        self.pack: dict = {}
        self.scan: dict = {}
        self.plan = ls.NULL
        self.shots: list = []
        self.way = None
        self.pictures.add_event_handler("x-act", self._pic_act)
        state.set_control_attr(self.title_box, "aria-label", "Name of this package")
        r: dict = anvil.server.call("get_shared_pack" if visitor else "get_pack", self.key)
        good = bool(r.get("ok"))
        self.missing.visible, self.page_part.visible = not good, good
        if not good:
            self.missing_text.text = str(r.get("error") or "The link is missing its code.")
            return
        self.pack = r.get("pack") or {}
        self.scan = self.pack.get("scan") or r["scan"]
        self.free, self.count = bool(r.get("free")), int(r.get("count") or 0)
        self.way = way.Way(self.viewer, self.scan)
        self.draw()

    # ---------------------------------------------------------------- drawing
    def _pictures(self):
        return self.shots if self.pack.get("example") else self.pack.get("pictures") or []

    def draw(self):
        p, s, own = self.pack, self.scan, not self.visitor
        title = p.get("title") or s["title"]
        window.document.title = title + " · Logsteps"
        self.title.text = self.title_box.text = title
        self.title.visible, self.title_box.visible = not (own and p), bool(own and p)
        self.back_link.visible = own
        state.set_attr(self.back_link, "href", router.href("scan", self.key))
        by = "An example, made on a computer. Yours comes from a walk with your phone." if p.get("example") else (
            "Shared by " + p["author"] if self.visitor and p.get("author") else "")
        self.sub.text, self.sub.visible = by, bool(by)
        self.agent.show_card(p.get("agent"))
        self.start_part.visible = own and not p
        self.start_note.text = ("Your first package is free. More are part of lifetime access." if self.free and not self.count else
                                "You have used your free package. More are part of lifetime access." if self.free else "")
        self.start_note.visible = bool(self.start_note.text)
        pics = self._pictures()
        self.pics_part.visible = bool(p)
        self.pictures.items = [dict(x, n=n + 1, owner=own) for n, x in enumerate(pics)]
        self.pics_note.visible = self.add_row.visible = own
        self.add_button.visible = len(pics) < MOST
        self.redo_button.visible = any(not x.get("fresh") for x in pics) or not pics
        size, about = s.get("size"), []
        if size:
            about.append("%s × %s, ceiling %s" % (ls.fmt_len(size[0]), ls.fmt_len(size[1]), ls.fmt_len(size[2])))
        if s.get("area"):
            about.append("%s of floor" % ls.fmt_area(s["area"]))
        self.sizes.text = "About " + ", ".join(about) if about else ""
        self.sizes.visible = bool(about)
        self.small.text = "An example room, made on a computer. " + SMALL if p.get("example") else SMALL
        self.notes_text.text, self.notes_text.visible = p.get("notes") or "", self.visitor and bool(p.get("notes"))
        self.plan_part.visible = bool(p)
        self.owner_part.visible = own and bool(p)
        self.visitor_part.visible = self.visitor
        self.signup_link.visible = not state.me()
        if own and p:
            self.notes_box.text = p.get("notes") or ""
            self._draw_share()

    def _draw_share(self):
        p = self.pack
        on, why = bool(p.get("shared")), p.get("problem") or ""
        self.share_text.text = (
            ("The link is closed for now. " + why) if on and why else
            "Anyone with the link sees the pictures, the floor plan and the 3D room, even if the room's own link is off. Your notes, pins and measurements on the room stay out." if on else
            why or "Ready. Only you can see it until you share it.")
        self.share_button.text = "Stop sharing" if on else "Share with a link"
        self.share_button.role = ["btn", "ic-lock"] if on else ["btn", "btn-primary", "ic-link"]
        self.copy_button.visible = self.see_link.visible = self.newlink_button.visible = on
        state.set_attr(self.see_link, "href", router.href("pack", p["token"]))
        self.card_note.visible = not p.get("agent")
        state.set_attr(self.card_link, "href", router.href("scan", self.key))

    def _take(self, r, redraw=True):
        """A reply with the package in it."""
        if not r:
            return False
        self.pack = r["pack"]
        if redraw:
            self.draw()
        return True

    # ---------------------------------------------------------------- the 3D room and the floor plan
    @handle("", "show")
    def form_show(self, **event_args):
        if self.scan and not self.viewer.is_ready():
            self.viewer.show_scan(self.scan, edit=False, keep_hint="Boxes are not kept in a package", way=self.visitor)
        self._draw_plan()

    def _draw_plan(self):
        if not self.pack or self.plan is not None:
            return
        link = self._link() if self.visitor or self.pack.get("shared") else ""
        scan = dict(self.scan, brand=self.pack.get("brand"), title=self.pack.get("title") or self.scan["title"])
        self.plan = ls.LS.planSheet(self.dom_nodes["plan"], json.dumps(scan), ls.js_value({"link": link, "listing": True}))

    def leave(self):
        self.viewer.dispose()
        if self.plan is not None:
            self.plan.dispose()
            self.plan = ls.NULL

    @handle("viewer", "ready")
    def viewer_ready(self, **event_args):
        if self.pack.get("example") and not self.shots:
            self._shoot_example()

    def _shoot_example(self):
        h = self.viewer.engine()
        for n, view in enumerate(json.loads(str(ls.LS.packViews(h, PICTURES)))):
            self.shots.append({"i": n, "url": str(ls.LS.packShot(h, json.dumps(view))), "caption": "The whole room" if n == 0 else "", "looked": True, "fresh": True})
        self.draw()

    @handle("viewer", "way_asked")
    def viewer_way_asked(self, box=None, **event_args):
        if self.way is not None:
            self.way.open(box)

    @handle("viewer", "picked")
    def viewer_picked(self, point=None, **event_args):
        if self.way is not None:
            self.way.picked(point)

    @handle("viewer", "fit_requested")
    def viewer_fit_requested(self, **event_args):
        from ...Dialogs.FitBox import FitBox
        spec = alert(FitBox(), buttons=[], role="app-dialog", dismissible=True)
        if spec and not self.viewer.add_fit(spec):
            state.toast("The room is still loading.", "error")

    # ---------------------------------------------------------------- the owner: making it
    @handle("make_button", "click")
    def make_button_click(self, **event_args):
        if not self._engine() or not ls.may_share(self.scan_state()):
            return
        r = ls.call_or_offer("make_pack", self.key)
        if self._take(r):
            self._draw_plan()
            if not self.pack["pictures"]:
                self._take_all()

    def scan_state(self):
        b = self.scan.get("blur") or {}
        return {"id": self.key, "checked": b.get("looked") or b.get("state") == "ok"}

    def _engine(self):
        h = self.viewer.engine()
        if h is None:
            state.toast("The room is still loading. Try again in a moment.", "error")
        return h

    def _save_shot(self, idx, image, caption=""):
        b = self.scan.get("blur") or {}
        r = state.call_quiet("save_pack_picture", self.pack["id"], idx, image, caption, b.get("n"), b.get("key") or "")
        if not r or not r.get("ok"):
            state.toast((r or {}).get("error") or "The picture wasn't saved. Check your connection.", "error")
            return False
        self.pack = r["pack"]
        return True

    def _take_all(self):
        h = self._engine()
        if h is None:
            return
        old = {p["i"]: p.get("caption") or "" for p in self.pack["pictures"]}
        self.busy.visible = True
        self.busy.text = "Looking for good places to stand"
        self.redo_button.enabled = False
        try:
            ls.busy_frame()
            views = json.loads(str(ls.LS.packViews(h, PICTURES)))
            for n, view in enumerate(views):
                self.busy.text = "Taking picture %d of %d" % (n + 1, len(views))
                ls.busy_frame()
                if not self._save_shot(n, str(ls.LS.packShot(h, json.dumps(view))), old.get(n) or ("The whole room" if n == 0 else "")):
                    break
        finally:
            self.busy.visible = False
            self.redo_button.enabled = True
        self.draw()

    @handle("redo_button", "click")
    def redo_button_click(self, **event_args):
        self._take_all()

    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        used = [p["i"] for p in self.pack["pictures"]]
        free = [i for i in range(MOST) if i not in used]
        h = self._engine()
        if h is not None and free and self._save_shot(free[0], str(ls.LS.packShot(h, "now"))):
            self.draw()
            state.toast("Picture added. Look at it before you share", "ok")

    def _pic_act(self, what="", i=0, text="", **event_args):
        p = next((x for x in self.pack["pictures"] if x["i"] == i), None)
        if p is None:
            return
        if what == "ok":
            stamp = p["url"].split("&h=")[-1]
            self._take(state.call("update_pack", self.pack["id"], {"looked": {"i": i, "h": stamp, "on": not p["looked"]}}))
        elif what == "caption":
            self._take(state.call("update_pack", self.pack["id"], {"caption": {"i": i, "text": text}}), redraw=False)
        elif what == "drop":
            self._take(state.call("update_pack", self.pack["id"], {"drop": i}))
        elif what == "blur":
            image = str(ls.LS.blurPicture(p["url"]) or "")
            if image and self._save_shot(i, image, p.get("caption") or ""):
                self.draw()
        elif what == "again":
            h = self._engine()
            if h is not None and self._save_shot(i, str(ls.LS.packShot(h, "now")), p.get("caption") or ""):
                self.draw()

    # ---------------------------------------------------------------- the owner: name, words, link
    @handle("title_box", "lost_focus")
    def title_box_lost_focus(self, **event_args):
        name = (self.title_box.text or "").strip()
        if self.pack and name != self.pack["title"] and not self._take(state.call("update_pack", self.pack["id"], {"title": name}), redraw=False):
            self.title_box.text = self.pack["title"]

    @handle("title_box", "pressed_enter")
    def title_box_pressed_enter(self, **event_args):
        self.title_box_lost_focus()

    @handle("notes_box", "lost_focus")
    def notes_box_lost_focus(self, **event_args):
        if (self.notes_box.text or "") != (self.pack.get("notes") or ""):
            self._take(state.call("update_pack", self.pack["id"], {"notes": self.notes_box.text or ""}), redraw=False)

    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        if self._take(state.call("update_pack", self.pack["id"], {"shared": not self.pack["shared"]})):
            state.toast("Anyone with the link can see it" if self.pack["shared"] else "The link is off", "ok")

    def _link(self):
        return ls.page_url("#pack/" + self.pack["token"])

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        ls.copy_link(self._link())

    @handle("newlink_button", "click")
    def newlink_button_click(self, **event_args):
        if ls.ask("The current link stops working. People who had it can't open the package any more.", "Make a new link?", "New link"):
            if self._take(state.call("update_pack", self.pack["id"], {"renew": True})):
                state.toast("New link made", "ok")

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        if ls.ask("The pictures and the link go. The room itself stays.", "Delete this package?", "Delete"):
            if state.call("delete_pack", self.pack["id"]):
                router.go("scan", self.key)

    # ---------------------------------------------------------------- one download
    @handle("zip_button", "click")
    def zip_button_click(self, **event_args):
        p = self.pack
        if not self.visitor and p.get("problem"):
            state.toast(p["problem"], "error")
            return
        pics = self._pictures()
        if self.plan is None or not self.plan.canvas.parentNode or not pics:
            state.toast("The floor plan or the pictures are still being made. Try again in a moment.", "error")
            return
        files = [{"name": "picture %d.jpg" % (n + 1), "url": x["url"]} for n, x in enumerate(pics)]
        words = [p["title"], ""]
        if p.get("notes"):
            words += [p["notes"], ""]
        if self.sizes.text:
            words.append(self.sizes.text)
        words += [self.small.text, ""]
        words += ["%s: %s" % ("picture %d.jpg" % (n + 1), x["caption"]) for n, x in enumerate(pics) if x.get("caption")]
        if self.visitor or p.get("shared"):
            words += ["", "Walk through it in 3D: " + self._link()]
        a = p.get("agent") or {}
        if a.get("name"):
            words += ["", " · ".join(x for x in (a["name"], a.get("line"), a.get("phone"), a.get("listing")) if x)]
        files.append({"name": "read me.txt", "text": "\r\n".join(words)})
        ls.LS.packZip(json.dumps(files), self.plan, str(ls.LS.fileName(p["title"])) + ".zip")
        state.toast("Saved: %s, the floor plan and a text file" % state.plural(len(pics), "picture"), "ok")
