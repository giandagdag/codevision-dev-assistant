from typing import TypedDict


class HarbourState(TypedDict, total=False):
    question: str
    answer: str
    step_results: dict
    answer_parts: dict
