from anvil import *

from ._anvil_designer import LandingTemplate
from ... import ls, router, state

# The app's video on the Addanapp YouTube channel (APP_MAKER/youtube/manifest.json), shown in the Watch section.
YT_VIDEO = "tLUZzG1_Jz0"
# The step-by-step how-to video (APP_MAKER/youtube/watch_both.py), the second frame in the Watch section.
YT_HOWTO = "H7kTRZzNzVc"


class Landing(LandingTemplate):
    """#landing (Persuade; "About" for members): the promise, an example room to walk into at once (Components/Viewer behind
    a "gate", so the page still scrolls until someone presses Walk in), how it works, before and after, the example home
    on its table (Components/RoomTable), public rooms, questions, the Watch section. The examples are computer-made and
    say so. Server: get_example, list_explore."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        me = state.me()
        self.guest_cta.visible = self.band_guest.visible = not me
        self.member_cta.visible = self.band_member.visible = bool(me)
        self.dom_nodes["yt_cover"].addEventListener("click", self._play)
        self.dom_nodes["yt_cover_howto"].addEventListener("click", self._play_howto)
        self.no_rooms.visible = self.leave_button.visible = False
        self.example: dict = {}
        try:
            self.example = state.call_quiet("get_example") or {}
        except Exception as e:  # the page still reads well without the 3D examples
            print("landing example: %r" % e)
        self.gate.visible = bool(self.example)
        self.table.set_rooms(self.example.get("home") or [])
        price = self.example.get("price")
        self.dom_nodes["free_text"].textContent = (
            "Yes. Scanning, viewing, measuring, Studio, sharing, floor plans and every download are free, and so are one home with three rooms "
            "and one before and after. " + ("Extras for people with many rooms cost $%d once: more homes, more before-and-afters, and your own "
                                            "name and logo on printed sheets. There is no subscription." % price if price else
                                            "Everything else is free as well right now."))
        try:
            d = state.call_quiet("list_explore", {"sort": "loved"})
        except Exception as e:
            print("landing rooms: %r" % e)
            d = None
        scans = (d or {}).get("scans") or []
        self.rooms.items = [dict(s, _explore=True, _href=router.href("s", s["token"])) for s in scans[:3]]
        self.no_rooms.visible = d is not None and not scans

    @handle("", "show")
    def form_show(self, **event_args):
        if self.example and not self.viewer.is_ready():
            self.viewer.show_scan(self.example["scan"], edit=False, keep_hint="Boxes are not kept in the example")

    def leave(self):
        self.viewer.dispose()
        self.table.dispose()

    # ---- the example room
    def _enter(self, mode):
        if not self.viewer.mode(mode):
            state.toast("The room is still loading. Try again in a moment.")
            return
        self.gate.visible, self.leave_button.visible = False, True
        self.room_box.classes["inside"] = True
        if mode == "walk":
            self.viewer.stand(1.7, 0.6, -2.6, -1.2)  # by the armchair corner, with the rug, the window and the brick wall in view
        self.viewer.scroll_into_view(smooth=True)

    @handle("walk_button", "click")
    def walk_button_click(self, **event_args):
        self._enter("walk")

    @handle("turn_button", "click")
    def turn_button_click(self, **event_args):
        self._enter("orbit")

    @handle("leave_button", "click")
    def leave_button_click(self, **event_args):
        self.viewer.mode("orbit")
        self.gate.visible, self.leave_button.visible = True, False
        self.room_box.classes["inside"] = False

    @handle("viewer", "fit_requested")
    def viewer_fit_requested(self, **event_args):
        from ...Dialogs.FitBox import FitBox
        spec = alert(FitBox(), buttons=[], role="app-dialog", dismissible=True)
        if spec:
            self.viewer.add_fit(spec)

    def _play(self, event):
        """Swap the video's cover for YouTube's player (privacy-enhanced); nothing loads from YouTube before this click."""
        self.dom_nodes["yt_frame"].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + YT_VIDEO + '?autoplay=1&rel=0&playsinline=1" '
            'title="Logsteps video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
            'referrerpolicy="strict-origin-when-cross-origin"></iframe>')


    def _play_howto(self, event):
        """Swap the how-to video's cover for YouTube's player (privacy-enhanced); nothing loads from YouTube before this click."""
        self.dom_nodes["yt_frame_howto"].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + YT_HOWTO + '?autoplay=1&rel=0&playsinline=1" '
            'title="Logsteps how-to video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
            'referrerpolicy="strict-origin-when-cross-origin"></iframe>')
