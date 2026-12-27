from anvil import *

from ._anvil_designer import ProfileTemplate
from ... import auth, lifetime, ls, router, state


class Profile(ProfileTemplate):
    """#profile: your name, light/dark, a password reset link, Privacy & Terms, feedback, sign out."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self._show_me()
        self._show_theme()
        self.lifetime_link.visible = lifetime.gate_on()
        self.brand_locked.visible = not lifetime.unlocked()
        self.brand_locked.text = "Free: your card on one shared room at a time. With lifetime access it can be on all of them, and your heading prints on floor plans and home sheets."
        self.pics = {"logo": "", "photo": ""}
        self.dom_nodes["logo_file"].addEventListener("change", self._logo_chosen)
        self.dom_nodes["photo_file"].addEventListener("change", self._photo_chosen)
        self._show_brand((state.call_quiet("get_brand") or {}).get("brand"))

    # ---- your card (shared rooms) and your heading (printed sheets)
    def _show_brand(self, brand):
        b = brand or {}
        self.brand_name.text, self.brand_line.text, self.brand_phone.text = b.get("name") or "", b.get("line") or "", b.get("phone") or ""
        self.pics = {"logo": b.get("logo") or "", "photo": b.get("photo") or ""}
        self.brand_remove.visible = bool(b)
        self._show_pics()

    def _show_pics(self):
        for pic, data in ((self.dom_nodes["logo_pic"], self.pics["logo"]), (self.dom_nodes["photo_pic"], self.pics["photo"])):
            pic.style.display = "" if data else "none"
            if data:
                pic.src = data

    def _chosen(self, what, data):
        self.pics[what] = data
        if not data:
            state.toast("That picture can't be read. Use a PNG or JPEG.", "error")
        self._show_pics()

    def _logo_chosen(self, event):
        self._chosen("logo", str(ls.LS.readLogo(event.target) or ""))

    def _photo_chosen(self, event):
        self._chosen("photo", str(ls.LS.shrink(event.target, 320, 60 * 1024) or ""))

    @handle("brand_save", "click")
    def brand_save_click(self, **event_args):
        name = (self.brand_name.text or "").strip()
        if len(name) < 2:
            state.toast("Type your name first.", "error")
            return
        r = state.call("save_brand", {"name": name, "line": self.brand_line.text or "", "phone": self.brand_phone.text or "",
                                      "logo": self.pics["logo"], "photo": self.pics["photo"]})
        if r:
            self._show_brand(r["brand"])
            state.toast("Saved. Tick “Show my card” when you share a room", "ok")

    @handle("brand_remove", "click")
    def brand_remove_click(self, **event_args):
        if state.call("save_brand", None):
            self._show_brand(None)
            state.toast("Removed", "ok")

    def lifetime_click(self, event):
        lifetime.offer()

    def _show_me(self):
        me = state.me()
        self.initials.text = state.initials(me.get("name"))
        self.name_title.text = me.get("name") or ""
        joined = state.month_year(me.get("joined"))
        self.email_line.text = (me.get("email") or "") + (" · member since " + joined if joined else "")
        self.name_box.text = me.get("name") or ""
        self.admin_link.visible = bool(me.get("is_admin"))

    def _show_theme(self):
        t = state.theme()
        for name, el in (("auto", self.theme_auto), ("light", self.theme_light), ("dark", self.theme_dark)):
            el.classes["on"] = name == t

    def theme_click(self, event):
        state.set_theme(event.currentTarget.getAttribute("data-theme-pick"))
        self._show_theme()

    @handle("name_box", "pressed_enter")
    def name_box_pressed_enter(self, **event_args):
        self.save_button_click()

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        name = (self.name_box.text or "").strip()
        if len(name) < 2:
            state.toast("Please tell us your name.", "error")
            return
        r = state.call("update_profile", name)
        if r:
            state.set_me(r["me"])
            self._show_me()
            state.toast("Saved", "ok")

    @handle("reset_button", "click")
    def reset_button_click(self, **event_args):
        r = auth.reset(state.me()["email"])
        state.toast(r["message"], "ok")

    def feedback_click(self, event):
        state.feedback()

    def sign_out_click(self, event):
        auth.sign_out()
        state.toast("Signed out. See you soon!")
        router.go("landing")
