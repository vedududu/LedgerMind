"""Tests for the cost of the AI's work."""

import pytest

from src import cost
from src.cost import cost_in_paise
from src.llm import PROVIDER, PROVIDERS

MODEL = PROVIDERS[PROVIDER]["model"]


@pytest.fixture
def easy_prices(monkeypatch):
    """Reading 1 million tokens costs 1 dollar, writing them costs 3, and a dollar is 100 rupees."""
    monkeypatch.setattr(cost, "PRICES", {MODEL: {"in": 1.0, "out": 3.0}})
    monkeypatch.setattr(cost, "RUPEES_PER_DOLLAR", 100)


@pytest.mark.parametrize("tokens_in, tokens_out, paise", [
    (1_000_000, 0, 10_000),  # 1 dollar = 100 rupees = 10,000 paise
    (0, 1_000_000, 30_000),  # writing costs more
    (2_000, 1_000, 50),      # both together
    (0, 0, 0),               # a desk without AI is free
])
def test_the_cost_follows_the_price_list(easy_prices, tokens_in, tokens_out, paise):
    assert cost_in_paise(tokens_in, tokens_out) == pytest.approx(paise)


def test_the_ai_we_use_is_on_the_price_list():
    assert cost_in_paise(1, 0) > 0 and cost_in_paise(0, 1) > 0