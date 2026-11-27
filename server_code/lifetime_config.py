"""What lifetime access means in THIS app (Lifetime.py is the same in every app; this file is the app's own).

    APP_NAME   shown on the offer and on the Stripe receipt
    FREE       what everyone gets (shown on the offer, so people see what they keep)
    PAID       what $34 unlocks (shown on the offer); keep each line short
    CAPS       fair-use limits for lifetime buyers per month, e.g. {"scans": 20} (check with Lifetime.within_cap)
    FREE_CAPS  the same limits for free users, e.g. {"scans": 3}
Written by tools/lifetime_rollout.py from APP_MAKER/money/lifetime/plan.json; edit freely afterwards.
"""
APP_NAME = "Logsteps"
FREE = [
    "Viewing, sharing and remixing 3D rooms",
    "Importing your own PLY or GLB files",
    "3 scans on the scan station to try",
]
PAID = [
    "Scans on the GPU scan station (fair use: 20 a month)",
    "Downloads: points, surface and GLB files",
]
# station_scans = new camera or video scans (scans rows with source capture/video) and "Process again", checked in
# Scans.scan_allowed: lifetime buyers count this calendar month, free users count all their scans ever.
CAPS = {"station_scans": 20}
FREE_CAPS = {"station_scans": 3}
