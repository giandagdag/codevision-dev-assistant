"""Fix G10 A3: one piece of design advice (kept apart: the record and the advisor import it)."""

from pydantic import BaseModel

ASKED_MAX, SUGGEST_MAX, WHY_MAX, TRADE_OFF_MAX = 40, 40, 200, 200
ADVICE_LIMIT = 2  # at most two items per call (A3)


class AdviceItem(BaseModel):
    about: str  # SUMMARY, AC-n or DD-n
    asked: str  # what the developer asked for, e.g. "markdown"
    suggest: str  # what the advisor suggests instead
    why: str = ""
    trade_off: str = ""
    rule: str = "none"  # ADV-n, or "none" for an AI suggestion with no rule
    consumer: str = ""  # output_consumer when the advice was given (Part 3 counts by it)

    def cut(self) -> AdviceItem:
        return self.model_copy(
            update={
                "asked": self.asked[:ASKED_MAX],
                "suggest": self.suggest[:SUGGEST_MAX],
                "why": self.why[:WHY_MAX],
                "trade_off": self.trade_off[:TRADE_OFF_MAX],
            }
        )
