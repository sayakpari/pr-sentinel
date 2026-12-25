"""Prices in US dollars per million tokens, used only to estimate cost.

Source: https://platform.claude.com/docs/en/about-claude/pricing, read on 2026-12-25.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Price:
    input: float
    output: float
    # Some models cost more when the prompt is very long.
    long_prompt_tokens: int | None = None
    long_input: float = 0.0
    long_output: float = 0.0


PRICES = {
    "claude-haiku-5-5": Price(0.10, 0.50, 100_000, 0.50, 2.50),
    "claude-sonnet-5-6": Price(2.00, 10.00),
    "claude-opus-5-6": Price(4.00, 20.00),
    "fake": Price(0.0, 0.0),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Return the estimated cost, or None for a model whose price we have not checked."""
    price = PRICES.get(model)
    if price is None:
        return None
    is_long = price.long_prompt_tokens is not None and input_tokens > price.long_prompt_tokens
    input_price = price.long_input if is_long else price.input
    output_price = price.long_output if is_long else price.output
    return (input_tokens * input_price + output_tokens * output_price) / 1_000_000
