from anvil import *

from ._anvil_designer import AgentCardTemplate
from ... import state


class AgentCard(AgentCardTemplate):
    """The owner's card on a shared room or listing package: photo, name, line, number, link to the advert. Hidden until
    show_card(agent) gets one ({name, line, logo, photo, phone, listing, host} from Homes.agent_of, or None).
    The server checked the link (https only) and the number; here they are only set as text and href."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.card.visible = False

    def show_card(self, agent):
        a = agent or {}
        self.card.visible = bool(a.get("name"))
        if not a.get("name"):
            return
        for node, pic in (("photo", a.get("photo")), ("logo", a.get("logo"))):
            self.dom_nodes[node].style.display = "" if pic else "none"
            if pic:
                self.dom_nodes[node].src = pic
        self.dom_nodes["name"].textContent = a["name"]
        self.dom_nodes["line"].textContent = a.get("line") or ""
        phone = a.get("phone") or ""
        self.call_link.visible = bool(phone)
        self.dom_nodes["phone"].textContent = phone
        state.set_attr(self.call_link, "href", "tel:" + "".join(c for c in phone if c.isdigit() or c == "+"))
        self.listing_link.visible = bool(a.get("listing"))
        self.dom_nodes["host"].textContent = a.get("host") or ""
        if a.get("listing"):
            state.set_attr(self.listing_link, "href", a["listing"])
