from anvil import *

from ._anvil_designer import AskTextTemplate
from ... import state


class AskText(AskTextTemplate):
    """One line of text (rename a measurement). Closes with the text, or None when cancelled."""

    def __init__(self, title="", label="Name", value="", ok="Save", most=60, **properties):
        super().__init__(**properties)
        self.heading.text, self.label.text, self.box.text, self.ok_button.text = title, label, value, ok
        self.most = most
        state.heading(self.heading, 2)
        state.set_control_attr(self.box, "maxlength", most)

    @handle("", "show")
    def form_show(self, **event_args):
        self.box.focus()
        self.box.select()

    @handle("box", "pressed_enter")
    def box_pressed_enter(self, **event_args):
        self.ok_button_click()

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)

    @handle("ok_button", "click")
    def ok_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=(self.box.text or "").strip()[:self.most])
