"""Listepriser per million tokens (USD) for kostnadsanslag i logger og modelltester.

Prisene endres. Sjekk leverandørens prisside før du tar beslutninger. Kilder (desember 2026):
- Anthropic: https://www.anthropic.com/pricing
- OpenAI: https://developers.openai.com/api/docs/models/gpt-6-luna
- Google: https://ai.google.dev/gemini-api/docs/pricing
"""

from __future__ import annotations

# (modellprefiks, input-pris, output-pris). Lengste treff vinner.
PRICES: list[tuple[str, float, float]] = [
    ("claude-haiku-5-5", 0.10, 0.50),
    ("claude-sonnet-5-5", 2.00, 10.00),
    ("claude-opus-5-5", 4.00, 20.00),
    ("gpt-6-luna", 0.10, 0.50),
    ("gemini-3.5-flash-lite", 0.30, 2.50),
]


def price_for(model: str) -> tuple[float, float] | None:
    best: tuple[str, float, float] | None = None
    for prefix, inp, out in PRICES:
        if model.startswith(prefix) and (best is None or len(prefix) > len(best[0])):
            best = (prefix, inp, out)
    return (best[1], best[2]) if best else None


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Anslått kostnad i USD, eller None hvis modellen ikke har kjent pris."""
    price = price_for(model)
    if price is None:
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000
