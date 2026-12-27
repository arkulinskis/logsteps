from anvil import *

from ._anvil_designer import LandingTemplate
from ... import ls, router, state, way

# The app's video on the Addanapp YouTube channel (APP_MAKER/youtube/manifest.json), shown in the Watch section.
YT_VIDEO = "tLUZzG1_Jz0"
# The step-by-step how-to video (APP_MAKER/youtube/watch_both.py), the second frame in the Watch section.
YT_HOWTO = "H7kTRZzNzVc"


class Landing(LandingTemplate):
    """#landing (Persuade; "About" for members): the promise, an example room to walk into at once (Components/Viewer behind
    a "gate", so the page still scrolls until someone presses Walk in), how it works, before and after, the example home
    on its table (Components/RoomTable), public rooms, questions, the Watch section. The examples are computer-made and
    say so. "Practise the walk" flies through the example at the pace and light you choose while the real scan coach
    (LS.coachDemo, ls-coach.js) says what it would say on your phone. Server: get_example, list_explore."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        me = state.me()
        self.guest_cta.visible = self.band_guest.visible = not me
        self.member_cta.visible = self.band_member.visible = bool(me)
        self.dom_nodes["yt_cover"].addEventListener("click", self._play)
        self.dom_nodes["yt_cover_howto"].addEventListener("click", self._play_howto)
        self.no_rooms.visible = self.leave_button.visible = self.coach_box.visible = False
        self.practice = ls.NULL
        self.way = None
        self.example: dict = {}
        try:
            self.example = state.call_quiet("get_example") or {}
        except Exception as e:  # the page still reads well without the 3D examples
            print("landing example: %r" % e)
        self.gate.visible = bool(self.example)
        self.table.set_rooms(self.example.get("home") or [])
        price = self.example.get("price")
        self.dom_nodes["free_text"].textContent = (
            "Yes. Scanning with the coach, measuring, blurring, Studio, sharing, floor plans, your home inventory and every download are free. So are "
            "one home with three rooms, one before and after and one listing package. " + (
                "Extras for people with many rooms cost $%d once: more homes, before-and-afters and listing packages, your card on every shared room, "
                "and your own name and logo on printed sheets. There is no subscription." % price if price else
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
            self.way = way.Way(self.viewer, self.example["scan"])
            self.viewer.show_scan(self.example["scan"], edit=False, keep_hint="Boxes are not kept in the example", way=True)

    def leave(self):
        self._stop_practice()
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

    @handle("coach_button", "click")
    def coach_button_click(self, **event_args):
        h = self.viewer.engine()
        if h is None:
            state.toast("The room is still loading. Try again in a moment.")
            return
        self.gate.visible, self.leave_button.visible, self.coach_box.visible = False, True, True
        self.room_box.classes["inside"] = self.room_box.classes["practice"] = True
        h.v.controls.autoRotate = False
        self.practice = ls.LS.coachDemo(h.v, self.dom_nodes["coach"])
        self.viewer.scroll_into_view(smooth=True)

    def _stop_practice(self):
        if self.practice is not None:
            self.practice.dispose()
            self.practice = ls.NULL
        self.coach_box.visible = False
        self.room_box.classes["practice"] = False

    @handle("leave_button", "click")
    def leave_button_click(self, **event_args):
        self._stop_practice()
        self.viewer.mode("orbit")
        self.gate.visible, self.leave_button.visible = True, False
        self.room_box.classes["inside"] = False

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
