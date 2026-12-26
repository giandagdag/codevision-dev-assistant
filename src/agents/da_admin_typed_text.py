"""Customer data in what an Admin types into a form (Fix G40 C8). Plain code, no AI.

A form sends every cell again at each Save, also the ones nobody touched. A rulebook saved before
G40 may hold a number, and saved text is not searched (spec, "Saved data from older versions"). So
only the lines that are not in a saved rulebook yet are looked at.

AS400 picture: a 5250 screen that validates only the fields whose "changed" flag is on.
"""

from collections.abc import Iterator

from agents.da_customer_data import customer_data_problem
from pydantic_classes.da_rulebook_models import Rulebook


def new_text_problem(typed: object, *saved: Rulebook) -> str | None:
    """The refusal for the first typed text with new customer data in it, or None."""
    known = {
        line.strip()
        for rulebook in saved
        for text in _texts(rulebook.model_dump(mode="json"))
        for line in text.splitlines()
    }
    for text in _texts(typed):
        new_lines = [line for line in text.splitlines() if line.strip() not in known]
        if problem := customer_data_problem("\n".join(new_lines)):
            return problem
    return None


def _texts(value: object) -> Iterator[str]:
    """Every text inside a form or a rulebook, however deep."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for part in value.values():
            yield from _texts(part)
    elif isinstance(value, list | tuple):
        for part in value:
            yield from _texts(part)
