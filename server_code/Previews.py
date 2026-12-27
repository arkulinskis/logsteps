"""Links that show the room when they are pasted into a message, and public rooms for search engines.

    /room/<token>            what "Copy link" gives: a page with a title and (if the owner chose it) a picture for the message
                             app, which sends people straight on to #s/<token>. Says nothing about a room whose preview is off,
                             a private room or a wrong token: those three look the same.
    /rooms/<token>           a plain page about a public room, only for rooms the owner lets search engines list
    _/api/preview/<token>    the picture itself (the card's 3D snapshot, never a camera picture)
    /sitemap.xml             the kit's sitemap (seo_routes.py) plus those /rooms/ pages

Old #s/<token> links keep working; they just have no picture in messages.
"""
import html

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import Privacy
from . import Scans
from . import seo_routes

GENERIC = "A room in 3D"
LINE = "Step inside in your browser: walk around, see it from above and measure it."


def _shared(token, what):
    """The scan row when it is shared and its owner chose `what` ("preview" or "search"), else None."""
    if not isinstance(token, str) or not 6 <= len(token) <= 40:
        return None
    s = app_tables.scans.get(token=token)
    if s is None or s["status"] != "ready" or s["visibility"] not in ("link", "public") or not Scans.share_of(s)[what] or not Privacy.visible(s):
        return None
    return s


def _picture(s, o):
    if s["thumb"] is not None:
        return "%s/_/api/preview/%s" % (o, s["token"])
    return "%s/_/theme/%s" % (o, s["thumb_asset"]) if s["thumb_asset"] else None


@anvil.server.http_endpoint("/preview/:token")
def preview(token, **ignored):
    s = _shared(token, "preview")
    if s is None or s["thumb"] is None:
        return anvil.server.HttpResponse(404, "Not found")
    r = anvil.server.HttpResponse(200, s["thumb"])
    r.headers["Cache-Control"] = "no-store"  # switching the preview off must work at once
    r.headers["Content-Type"] = s["thumb"].content_type or "image/jpeg"
    return r


def _facts(s):
    c = Scans.card(s, None, "s")
    bits = [c["room_label"]]
    if c["size"]:
        bits.append("about %.1f x %.1f m" % (c["size"][0], c["size"][1]))
    return c, ", ".join(bits)


def _page(title, text, path, picture, body, index=False, go=None):
    e = html.escape
    o = seo_routes.origin()
    head = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>%s · Logsteps</title>" % e(title), '<meta name="description" content="%s">' % e(text),
            '<meta property="og:site_name" content="Logsteps"><meta property="og:type" content="website">',
            '<meta property="og:title" content="%s"><meta property="og:description" content="%s"><meta property="og:url" content="%s">'
            % (e(title), e(text), e(o + path)),
            '<meta property="og:image" content="%s"><meta name="twitter:card" content="summary_large_image">'
            % e(picture or o + "/_/theme/og-image.png")]
    head.append('<link rel="canonical" href="%s">' % e(o + path) if index else '<meta name="robots" content="noindex">')
    if go:
        head.append('<script>location.replace(%s)</script>' % ('"%s"' % go.replace("<", "").replace('"', "")))
    head.append("<style>body{margin:0;background:#f5efe6;color:#2a231e;font:17px/1.55 system-ui,sans-serif}main{max-width:820px;margin:0 auto;"
                "padding:32px 20px}h1{font:600 2.2rem/1.1 Georgia,serif;margin:0 0 10px}img{width:100%;border-radius:18px;display:block;"
                "margin:20px 0}a.go{display:inline-block;background:#b94c27;color:#fff;padding:13px 20px;border-radius:12px;text-decoration:none;"
                "font-weight:600}a{color:#a3431f}</style></head>")
    return "".join(head) + "<body><main>%s</main></body></html>" % body


def _send(text, status=200, cache="no-store"):
    import anvil
    return anvil.server.HttpResponse(status, anvil.BlobMedia("text/html; charset=utf-8", text.encode("utf-8")),
                                     headers={"Cache-Control": cache})


def room_link(token):
    clean = "".join(ch for ch in str(token)[:40] if ch.isalnum())
    go = "/#s/" + clean
    s = _shared(clean, "preview")
    title, text, pic = GENERIC, LINE, None
    if s is not None:
        c, facts = _facts(s)
        title, text, pic = c["title"], facts + ". " + LINE, _picture(s, seo_routes.origin())
    body = '<h1>%s</h1><p><a class="go" href="%s">Open the room</a></p>' % (html.escape(title), go)
    return _send(_page(title, text, "/room/" + clean, pic, body, go=go))


def room_page(token):
    s = _shared(token, "search")
    if s is None:
        return _send(_page("Not here", "This room isn't listed.", "/rooms/", None,
                           '<h1>This room isn\'t listed</h1><p><a href="/#explore">See public rooms</a></p>'), 404)
    c, facts = _facts(s)
    e, o = html.escape, seo_routes.origin()
    pic = _picture(s, o)
    label = "<p>An example room, made on a computer.</p>" if c["demo"] else ""
    notes = "<p>%s</p>" % e(s["notes"]) if s["notes"] else ""
    body = ("<h1>%s</h1><p>%s</p>%s%s%s<p><a class=\"go\" href=\"/#s/%s\">Step inside in 3D</a></p><p>Sizes come from ordinary phone video, "
            "so treat them as estimates. Made with <a href=\"/\">Logsteps</a>.</p>"
            % (e(c["title"]), e(facts), label, notes, '<img src="%s" alt="The room in 3D, seen from above">' % e(pic) if pic else "", e(s["token"])))
    return _send(_page(c["title"], facts + ". " + LINE, "/rooms/" + s["token"], pic, body, index=True))


# The kit's sitemap function is looked up by name on every request, so the rooms are added here without editing the
# generated seo_routes.py (it would be overwritten by the next SEO build).
_kit_sitemap = seo_routes.sitemap_xml


def sitemap_xml(o):
    rows = []
    for s in app_tables.scans.search(tables.order_by("updated", ascending=False), visibility="public", status="ready"):
        if not s["is_demo"] and Privacy.visible(s) and Scans.share_of(s)["search"]:
            rows.append("<url><loc>%s/rooms/%s</loc><lastmod>%s</lastmod><priority>0.5</priority></url>"
                        % (html.escape(o), html.escape(s["token"]), s["updated"].date().isoformat()))
        if len(rows) >= 2000:
            break
    return _kit_sitemap(o).replace("</urlset>", "\n".join(rows + ["</urlset>"]))


setattr(seo_routes, "sitemap_xml", sitemap_xml)

if seo_routes.ROUTE:
    @seo_routes.ROUTE("/room/:token")
    def room_link_route(token, **params):
        return room_link(token)

    @seo_routes.ROUTE("/rooms/:token")
    def room_page_route(token, **params):
        return room_page(token)
