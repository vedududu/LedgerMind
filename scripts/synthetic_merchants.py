"""MADE-UP (synthetic) data layer for LedgerMind Demo Bank.

The real PKDD'99 data has card payments but no merchant names. For the card-dispute
demo we add two tables:
- merchants:     20 fictional shops (invented names, not real brands)
- card_payments: one row per real card payment, linking it to
    * the card that paid  -> REAL: worked out from the data (each account has at most one card)
    * a merchant          -> MADE UP: picked at random, with a fixed seed so every build is identical
The real tables are never changed.
"""

import random

import pandas as pd

RANDOM_SEED = 42  # fixed seed: the "random" picks come out the same on every build

MERCHANTS = [
    # (merchant_name, merchant_category)
    ("Bluemango Grocers", "groceries"),
    ("Kesar Fresh Mart", "groceries"),
    ("Roadstar Fuel Point", "fuel"),
    ("Milestone Fuels", "fuel"),
    ("Masala Lantern", "restaurants"),
    ("Chai Ghar Cafe", "restaurants"),
    ("Voltwave Electronics", "electronics"),
    ("Gadgetry Hub", "electronics"),
    ("Thread Theory Apparel", "clothing"),
    ("Loom & Lace", "clothing"),
    ("Arogya Plus Pharmacy", "pharmacy"),
    ("Neem Leaf Chemists", "pharmacy"),
    ("Wanderkite Travels", "travel"),
    ("Railnest Bookings", "travel"),
    ("Pixel Bazaar Online", "online_shopping"),
    ("Parcelpeak Store", "online_shopping"),
    ("Reelwala Cinemas", "entertainment"),
    ("Jolly Joystick Arcade", "entertainment"),
    ("Hearth & Home Furnishings", "home"),
    ("Brickfield Hardware", "home"),
]


def make_merchants():
    """The made-up merchants table, numbered 1, 2, 3, ..."""
    return pd.DataFrame({
        "merchant_id": range(1, len(MERCHANTS) + 1),
        "merchant_name": [name for name, category in MERCHANTS],
        "merchant_category": [category for name, category in MERCHANTS],
    })


def make_card_payments(transactions, account_users, cards, merchants):
    """One row per real card payment: the card that paid (real) and a merchant (made up)."""
    payments = transactions[transactions["operation"] == "card_payment"]
    owners = account_users[account_users["role"] == "owner"]

    # Walk the links: payment -> account -> owner -> card  (the same idea as a SQL JOIN)
    linked = (
        payments[["transaction_id", "account_id"]]
        .merge(owners[["account_id", "account_user_id"]], on="account_id")
        .merge(cards[["account_user_id", "card_id"]], on="account_user_id")
    )
    if len(linked) != len(payments):
        raise ValueError("Some card payments did not match exactly one card")

    # Pick a merchant for each payment, in a fixed order so the result never changes.
    linked = linked.sort_values("transaction_id")
    rng = random.Random(RANDOM_SEED)
    merchant_ids = list(merchants["merchant_id"])
    linked["merchant_id"] = [rng.choice(merchant_ids) for _ in range(len(linked))]
    return linked[["transaction_id", "card_id", "merchant_id"]]