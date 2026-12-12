"""numbers_in(text): the numbers a text mentions, as values.

"19,500", "19500" and "19.5k" are the same value (k = x1,000); "7.5%" is 7.5.
A model's output may only mention numbers that its request already contains,
so it can't invent an offer.
"""

import re

# A number: thousands groups with commas, or plain digits, with an optional
# decimal part and an optional "k" that is not the start of a word ("18k" yes,
# "18 kids" no).
_NUMBER = re.compile(
    r"(?P<digits>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<k>\s?[kK](?![A-Za-z]))?"
)


def numbers_in(text: str) -> set[float]:
    """Every number in the text, as a value rounded to 6 decimals."""
    values = set()
    for match in _NUMBER.finditer(text):
        value = float(match["digits"].replace(",", ""))
        if match["k"]:
            value *= 1000
        values.add(round(value, 6))
    return values


def invented_numbers(output: str, allowed_text: str, extra=()) -> list[float]:
    """Numbers in `output` that are neither in `allowed_text` nor in `extra`."""
    allowed = numbers_in(allowed_text) | {round(float(x), 6) for x in extra}
    return sorted(numbers_in(output) - allowed)
