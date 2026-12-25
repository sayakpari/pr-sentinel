"""Paid prices in US dollars per million tokens, used only to estimate cost.

The estimate is always at paid prices, also when a free tier means that nobody is charged. Output
includes thinking tokens. Discounts for cached input are ignored, so the estimate can be too high.

Sources, read on 2026-12-25:
https://platform.claude.com/docs/en/about-claude/pricing
https://ai.google.dev/gemini-api/docs/pricing
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime


@dataclass(frozen=True, slots=True)
class Price:
    input: float
    output: float
    # Some models cost more when the prompt is very long.
    long_prompt_tokens: int | None = None
    long_input: float = 0.0
    long_output: float = 0.0


# Each model has one or more prices, oldest first, with the first day on which it is valid.
_ALWAYS = date.min
PRICES: dict[str, list[tuple[date, Price]]] = {
    "claude-haiku-5-5": [(_ALWAYS, Price(0.10, 0.50, 100_000, 0.50, 2.50))],
    "claude-sonnet-5-6": [(_ALWAYS, Price(2.00, 10.00))],
    "claude-opus-5-6": [(_ALWAYS, Price(4.00, 20.00))],
    "gemini-3.8-flash": [(_ALWAYS, Price(0.75, 3.75)), (date(2027, 1, 1), Price(1.50, 7.50))],
    "fake": [(_ALWAYS, Price(0.0, 0.0))],
}


def today() -> date:
    return datetime.now(UTC).date()


def price_on(model: str, day: date) -> Price | None:
    """Return the paid price on that day, or None for a model whose price we have not checked."""
    valid = [price for first_day, price in PRICES.get(model, []) if first_day <= day]
    return valid[-1] if valid else None


def estimate_cost_usd(
    model: str, input_tokens: int, output_tokens: int, day: date | None = None
) -> float | None:
    """Return the estimated cost, or None if the price is unknown. `day` is today by default."""
    price = price_on(model, day or today())
    if price is None:
        return None
    is_long = price.long_prompt_tokens is not None and input_tokens > price.long_prompt_tokens
    input_price = price.long_input if is_long else price.input
    output_price = price.long_output if is_long else price.output
    return (input_tokens * input_price + output_tokens * output_price) / 1_000_000
