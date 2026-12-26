import json

import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import CompareTemplate
from ... import ls, router, state


class Compare(CompareTemplate):
    """Before and after: two scans of one room under the same camera (Components/CompareView, ls-compare.js).
    #compare/<id> for the owner, #c/<token> for anyone with the link, #c/example = the computer-made example.
    Server: Homes.py (get_compare, get_shared_compare, update_compare). The words stay careful on purpose: a help in a
    conversation, never proof."""

    def __init__(self, args=(), visitor=False, **properties):
        super().__init__(**properties)
        state.heading(self.title, 1)
        state.live(self.match_text)
        self.visitor = visitor
        self.key = args[0] if args else ""
        self.pair: dict = {}
        self.png = ls.NULL
        self.missing.visible = self.pair_part.visible = self.sheet_part.visible = self.none_text.visible = False
        state.set_control_attr(self.title_box, "aria-label", "Name of this before and after")
        self.changes.add_event_handler("x-look", self._look)
        self.changes.add_event_handler("x-name", self._name)
        r: dict = anvil.server.call("get_shared_compare" if visitor else "get_compare", self.key)
        if not r.get("ok"):
            self.missing.visible = True
            self.missing_text.text = str(r.get("error") or "")
            return
        self.pair = r["pair"]
        window.document.title = "%s · Logsteps" % self.pair["title"]
        self.pair_part.visible = True
        self.draw()
        self.view.show_pair(self.pair)

    def draw(self):
        p, edit = self.pair, not self.visitor
        self.title.visible, self.title_box.visible = not edit, edit
        self.title.text = self.title_box.text = p["title"]
        self.back_link.visible = self.swap_button.visible = self.share_part.visible = edit
        self.visitor_part.visible = self.visitor
        if p.get("example"):
            self.sub.text = "An example, made on a computer: one loft, scanned before and after a change of furniture."
        else:
            a, b = p["before"], p["after"]
            self.sub.text = "Before: %s, %s · After: %s, %s" % (a["title"], ls.fmt_date(a.get("created")), b["title"], ls.fmt_date(b.get("created")))
        self.notes_box.text, self.notes_text.text = p.get("notes") or "", p.get("notes") or "No notes."
        self.signup_link.visible = not state.me()
        self.match_text.text = "Loading both rooms"
        if edit:
            self._draw_share()

    def _draw_share(self):
        on = bool(self.pair["shared"])
        self.share_button.text = "Stop sharing" if on else "Share with a link"
        self.share_button.role = ["btn", "ic-lock"] if on else ["btn", "btn-primary", "ic-link"]
        self.copy_button.visible = self.see_link.visible = self.newlink_button.visible = on
        state.set_attr(self.see_link, "href", router.href("c", self.pair["token"]))
        self.share_text.text = ("Anyone with the link sees both rooms and your notes, not the footage." if on else
                                "Only you can see it. The link shows both rooms, even if their own links are off.")

    # ---------------------------------------------------------------- the 3D view
    @handle("view", "ready")
    def view_ready(self, info=None, **event_args):
        score = round(100 * float((info or {}).get("score") or 0))
        how = "Lined up automatically" if (info or {}).get("auto") else "Lined up by hand"
        tail = "" if score >= 70 else ". Are these two scans of the same room? If they are, use Line up to move the second one yourself" if score < 45 else ". That's low: check the walls meet, or use Line up to move the second scan yourself"
        k = float((info or {}).get("k") or 1)
        size = "" if abs(k - 1) < 0.004 else (" The after scan came out about %d%% %s than the before scan, so it is shown resized to match. "
                                              "Fix the size on both rooms with a door to see which one was right." % (
                                                  max(1, round(abs(1 / k - 1) * 100)), "smaller" if k > 1 else "bigger"))
        self.match_text.text = "%s: %d%% of the second scan lies on the first%s.%s" % (how, score, tail, size)

    @handle("view", "changes")
    def view_changes(self, rows=None, **event_args):
        rows = [dict(c, i=i, edit=not self.visitor) for i, c in enumerate(rows or []) if not (self.visitor and c.get("out"))]
        self.find_button.visible = False
        self.changes.items = rows
        self.none_text.visible = not rows
        self.none_text.text = "Nothing bigger than the limit under the view. Lower it to look for smaller differences."

    @handle("find_button", "click")
    def find_button_click(self, **event_args):
        self.view.look("change")

    def _look(self, i=0, **event_args):
        self.view.go_to(i)
        self.view.scroll_into_view(smooth=True)

    def _name(self, i=0, name="", out=False, **event_args):
        names = self.view.name_change(i, name, out)
        if names is not None and self._save({"names": names}):
            state.toast("Left out of the pictures, the list and the link" if out else "Saved", "ok")

    @handle("view", "aligned")
    def view_aligned(self, align=None, **event_args):
        if self._save({"align": align}):
            state.toast("Line-up saved", "ok")

    def leave(self):
        self.view.dispose()

    # ---------------------------------------------------------------- the printed sheet
    @handle("sheet_button", "click")
    def sheet_button_click(self, **event_args):
        pictures = self.view.pictures()
        if not pictures:
            state.toast("The rooms are still loading.", "error")
            return
        self.sheet_part.visible = True
        link = ls.page_url("#c/" + self.pair["token"]) if self.pair["shared"] and not self.pair.get("example") else ""
        self.png = ls.LS.compareSheet(self.dom_nodes["sheet"], json.dumps(self.pair), pictures, link)
        self.sheet_part.scroll_into_view(smooth=True)

    @handle("print_button", "click")
    def print_button_click(self, **event_args):
        window.print()

    @handle("png_button", "click")
    def png_button_click(self, **event_args):
        if self.png is not None:
            name = "".join(c for c in self.pair["title"] if c.isalnum() or c in " -_").strip() or "before and after"
            ls.LS.savePicture(self.png.png(), name + " sheet.png")
            state.toast("Sheet saved", "ok")

    @handle("close_sheet", "click")
    def close_sheet_click(self, **event_args):
        self.sheet_part.visible = False

    # ---------------------------------------------------------------- name, notes, sharing
    def _save(self, changes):
        r = state.call("update_compare", self.pair["id"], changes)
        if r:
            self.pair.update({k: r[k] for k in ("shared", "title", "notes", "token", "names")})
        return bool(r)

    @handle("swap_button", "click")
    def swap_button_click(self, **event_args):
        if self.pair.get("names") and not ls.ask("The names you gave to changes are cleared, because new and gone trade places.", "Swap before and after?", "Swap"):
            return
        if self._save({"swap": True}):
            router.show()

    @handle("title_box", "lost_focus")
    def title_box_lost_focus(self, **event_args):
        name = (self.title_box.text or "").strip()
        if name != self.pair["title"]:
            if self._save({"title": name}):
                state.toast("Saved", "ok")
            else:
                self.title_box.text = self.pair["title"]

    @handle("title_box", "pressed_enter")
    def title_box_pressed_enter(self, **event_args):
        self.title_box_lost_focus()

    @handle("notes_box", "lost_focus")
    def notes_box_lost_focus(self, **event_args):
        if (self.notes_box.text or "") != (self.pair.get("notes") or "") and self._save({"notes": self.notes_box.text or ""}):
            state.toast("Notes saved", "ok")

    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        if self._save({"shared": not self.pair["shared"]}):
            self._draw_share()
            state.toast("Anyone with the link can see it" if self.pair["shared"] else "The link is off. Only you can see it now", "ok")

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        ls.copy_link(ls.page_url("#c/" + self.pair["token"]))

    @handle("newlink_button", "click")
    def newlink_button_click(self, **event_args):
        if ls.ask("The current link stops working. People who had it can't open this any more.", "Make a new link?", "New link"):
            r = state.call("renew_link", "compare", self.pair["id"])
            if r:
                self.pair["token"] = r["token"]
                self._draw_share()
                state.toast("New link made", "ok")

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        if ls.ask("Both scans stay in your rooms. Only this comparison and its link go.", 'Delete "%s"?' % self.pair["title"], "Delete"):
            if state.call("delete_group", "compare", self.pair["id"]):
                router.go("home")
