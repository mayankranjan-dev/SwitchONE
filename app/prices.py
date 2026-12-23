"""SwitchOne price table. EVERY NUMBER IN THIS FILE IS AN ESTIMATE.

Units: US dollars per 1,000,000 tokens, split into input and output.
Check your provider's pricing page before relying on any figure here.

- ollama runs on your own machine, so there is no per-token charge
  (electricity and hardware are not counted).
- gemini uses the paid-tier list price for gemini-3.8-flash published on
  ai.google.dev (Sept 2026: $0.75 input / $3.75 output, rising in 2027).
  The free tier costs $0 but is rate-limited; using the paid price keeps the
  savings figure conservative.
- premium and the savings baseline use a HYPOTHETICAL premium model price.
  The default is below and can be changed on the Settings page. The baseline
  answers the question "what would these same tokens have cost if every
  request had gone to a premium model?"
- simulated models are priced like the real tier they stand in for, so the
  demo numbers behave like a real deployment would.
"""

from __future__ import annotations

PRICES_AS_OF = "2026-09"

# Used when a provider does not report token counts: about 4 characters per token
# for English text. Such records are flagged tokens_estimated=true.
CHARS_PER_TOKEN_ESTIMATE = 4

MODEL_PRICES: dict[str, dict[str, float]] = {
    "ollama": {"input": 0.00, "output": 0.00},
    "gemini": {"input": 0.75, "output": 3.75},
}

# Hypothetical premium price (estimate). Settings can override both values.
DEFAULT_PREMIUM_PRICE = {"input": 3.00, "output": 15.00}

# Which real provider's price each simulated tier model borrows.
SIMULATED_PRICE_SOURCE = {"simple": "ollama", "medium": "gemini", "complex": "premium"}

PRICE_NOTES = {
    "ollama": "Local model. No per-token charge.",
    "gemini": "Paid-tier list price estimate. The free tier is $0 with rate limits.",
    "premium": "Hypothetical premium price, editable in Settings.",
    "simulated": "Priced like the real tier it stands in for.",
}
