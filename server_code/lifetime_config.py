"""What lifetime access means in THIS app (Lifetime.py is the same in every app; this file is the app's own).

    APP_NAME   shown on the offer and on the Stripe receipt
    FREE       what everyone gets (shown on the offer, so people see what they keep)
    PAID       what the one-time price unlocks (shown on the offer); keep each line short
    PRICE      the one-time price in US dollars
    CAPS       fair-use limits for lifetime buyers per month, e.g. {"scans": 20} (check with Lifetime.within_cap)
    FREE_CAPS  the same limits for free users, e.g. {"scans": 3}
Limits are in Homes.py (FREE_HOMES ...), checked on the server.
Written by tools/lifetime_rollout.py from APP_MAKER/money/lifetime/plan.json; edit freely afterwards.
"""
APP_NAME = "Logsteps"
FREE = [
    "Scanning with the coach, measuring, blurring, Studio and sharing",
    "Every download, the floor plan sheet and your home inventory",
    "One home with 3 rooms, one before and after",
    "One listing package, your card on one shared room",
]
PAID = [
    "Up to 20 homes with 30 rooms each",
    "Up to 50 before-and-afters",
    "Up to 100 listing packages, your card on every room",
    "Your own name and logo on printed sheets",
]
PRICE = 29
CAPS = {}
FREE_CAPS = {}
