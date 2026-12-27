from anvil import *

from ._anvil_designer import PackPicTemplate
from ... import state


class PackPic(PackPicTemplate):
    """One picture of a listing package (Pages/Pack). item = {i, n, url, caption, looked, fresh, owner};
    owners: raises x-act (what = ok | blur | again | drop | caption, i, text)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        p = self.item
        name = p.get("caption") or "Picture %d" % p["n"]
        self.dom_nodes["pic"].src = p["url"]
        self.dom_nodes["pic"].alt = name
        own = bool(p.get("owner"))
        self.tools.visible = own
        self.dom_nodes["words"].textContent = "" if own else p.get("caption") or ""
        if not own:
            return
        self.caption_box.text = p.get("caption") or ""
        state.set_control_attr(self.caption_box, "aria-label", "Caption of picture %d" % p["n"])
        state.set_control_attr(self.caption_box, "maxlength", 80)
        self.ok_button.text = "Looked at" if p.get("looked") else "Looks fine"
        self.ok_button.role = ["btn", "btn-sm", "ic-check"] if p.get("looked") else ["btn", "btn-sm", "btn-primary", "ic-check"]
        state.set_control_attr(self.ok_button, "aria-pressed", "true" if p.get("looked") else "false")
        self.stale.visible = not p.get("fresh")
        for b, what in ((self.ok_button, "Looks fine"), (self.blur_button, "Blur something in"), (self.again_button, "Take again"),
                        (self.drop_button, "Remove")):
            state.set_control_attr(b, "aria-label", "%s: picture %d" % (what, p["n"]))

    def _act(self, what, text=""):
        self.parent.raise_event("x-act", what=what, i=self.item["i"], text=text)

    @handle("ok_button", "click")
    def ok_button_click(self, **event_args):
        self._act("ok")

    @handle("blur_button", "click")
    def blur_button_click(self, **event_args):
        self._act("blur")

    @handle("again_button", "click")
    def again_button_click(self, **event_args):
        self._act("again")

    @handle("drop_button", "click")
    def drop_button_click(self, **event_args):
        self._act("drop")

    @handle("caption_box", "lost_focus")
    def caption_box_lost_focus(self, **event_args):
        if (self.caption_box.text or "").strip() != (self.item.get("caption") or ""):
            self._act("caption", (self.caption_box.text or "").strip())
