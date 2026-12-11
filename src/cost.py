"""What the AI's work would cost.

The AI company charges for every token: one price for reading, a higher price for writing.
We are on the free plan, so our real bill is 0. This is about what the same work costs on the paid plan.

Run it:  python -m src.cost 4260 843      (4260 tokens read, 843 tokens written)
"""

import sys

from src.llm import PROVIDER, PROVIDERS

PRICES = {  # US dollars for 1 million tokens, from console.groq.com/docs/models on 10 December 2026
    "openai/gpt-oss-120b": {"in": 0.33, "out": 0.71},
}
RUPEES_PER_DOLLAR = 93  # rounded, December 2026


def cost_in_paise(tokens_in, tokens_out):
    """What these tokens cost, in paise (100 paise = 1 rupee)."""
    price = PRICES[PROVIDERS[PROVIDER]["model"]]
    dollars = (tokens_in * price["in"] + tokens_out * price["out"]) / 1_000_000
    return dollars * RUPEES_PER_DOLLAR * 100


if __name__ == "__main__":
    print(f"{cost_in_paise(int(sys.argv[1]), int(sys.argv[2])):.1f} paise")