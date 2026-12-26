"""Finds customer data in typed text: an NRIC, FIN, card or account number (Fix G40 Part C).

Plain code, no AI. The answer is only what KIND was found, never the number itself, so no caller can
write the number to a log. Typed text only: code and test files often hold sample numbers (C9).

AS400 picture: a validity check on a 5250 input field, with a check digit like the modulus check of
a DDS keyword. A number whose check digit is wrong cannot be a real one, so it passes.
"""

import re
from collections.abc import Iterator

NRIC_KIND, CARD_KIND, ACCOUNT_KIND = "an NRIC or FIN", "a card number", "an account number"
# What to type instead. Each one passes the check itself (a test proves it).
EXAMPLES = {
    NRIC_KIND: "S1234567A",
    CARD_KIND: "1234 5678 9012 3456",
    ACCOUNT_KIND: "1234567890",
}

_NRIC = re.compile(r"(?<![A-Za-z0-9])([STFGM])(\d{7})([A-Z])(?![A-Za-z0-9])", re.I)
_NRIC_WEIGHTS = (2, 7, 6, 5, 4, 3, 2)
_NRIC_LETTERS = {"S": "JZIHGFEDCBA", "T": "JZIHGFEDCBA", "F": "XWUTRQPNMLK", "G": "XWUTRQPNMLK"}

# One space or dash between two digits, also the no-break space and the long dashes a paste brings.
_GAP = "[  ‐-—-]?"
_DIGIT = re.compile(r"\d")
# Not followed by another digit, or by a decimal part (then it is an amount).
_NUMBER_END = r"(?!\d|\.\d)"
_CARD_START = re.compile(r"(?<!\d)(?<!\d\.)(?=[3-6])")
_CARDS = tuple(re.compile(rf"\d(?:{_GAP}\d){{{size - 1}}}{_NUMBER_END}") for size in range(13, 20))
_ACCOUNT = re.compile(
    r"(?<![A-Za-z0-9])(?:account|acct|a/c|acc)(?![A-Za-z0-9])"
    r"(?:[\W_]+(?:number|no|num|nos|is|of|for|with|the|customer|id)(?![A-Za-z0-9]))*"
    rf"[\W_]{{0,4}}(\d(?:{_GAP}\d){{8,13}}){_NUMBER_END}",
    re.I,
)
# "account 2026-12-25 10:30" is a date, not a number.
_DATE = re.compile(
    r"(?:(?:19|20)\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"
    r"|(?:0[1-9]|[12]\d|3[01])-(?:0[1-9]|1[0-2])-(?:19|20)\d\d)(?!\d)"
)
_COUNTING = "1234567890" * 2


def customer_data_problem(text: str) -> str | None:
    """The sentence that refuses the text, or None when it holds no customer data."""
    kind = find_customer_data(text)
    if kind is None:
        return None
    return (
        f"This message looks like it contains {kind}, so it was not saved or sent. "
        f"Use a made-up one instead, such as {EXAMPLES[kind]}."
    )


def find_customer_data(text: str) -> str | None:
    """What kind of customer data the text seems to hold, or None. Never the value."""
    if any(_is_real_nric(*match.groups()) for match in _NRIC.finditer(text)):
        return NRIC_KIND
    if any(_is_real_card(digits) for digits in _card_candidates(text)):
        return CARD_KIND
    for match in _ACCOUNT.finditer(text):
        if not _DATE.match(match[1]) and not _is_made_up(_digits(match[1])):
            return ACCOUNT_KIND
    return None


def _is_real_nric(first: str, digits: str, last: str) -> bool:
    first, last = first.upper(), last.upper()
    if len(set(digits)) == 1:
        return False
    if first == "M":  # the check letter of the M series is not confirmed, so any letter counts
        return True
    total = sum(int(digit) * weight for digit, weight in zip(digits, _NRIC_WEIGHTS, strict=True))
    total += 4 if first in "TG" else 0
    return _NRIC_LETTERS[first][total % 11] == last


def _card_candidates(text: str) -> Iterator[str]:
    """Every run of 13 to 19 digits, from each place a number can start. A card with other numbers
    around it ("2 4111 1111 1111 1111 12/26") is found too, because each length is tried."""
    for start in _CARD_START.finditer(text):
        if _DATE.match(text, start.start()):  # "31-05-2025 31-12-2026" is no card
            continue
        for pattern in _CARDS:
            if match := pattern.match(text, start.start()):
                yield _digits(match[0])


def _is_real_card(digits: str) -> bool:
    """The standard card check (Luhn): from the right, every second digit counts double."""
    if _is_made_up(digits):
        return False
    doubled = (sum(divmod(int(digit) * 2, 10)) for digit in digits[-2::-2])
    return (sum(int(digit) for digit in digits[::-2]) + sum(doubled)) % 10 == 0


def _is_made_up(digits: str) -> bool:
    """One digit repeated, or counting up from 1: nobody's real number."""
    return len(set(digits)) == 1 or _COUNTING.startswith(digits)


def _digits(text: str) -> str:
    return "".join(_DIGIT.findall(text))
