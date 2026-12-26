"""Made-up sample for the AI scorecard: finds the best matches for a question vector.

It looks in all applications together (scorecard request 11 asks for one). Not real UOB code."""


def closeness(first, second):
    """How much two vectors point the same way: higher is closer."""
    return sum(a * b for a, b in zip(first, second, strict=True))


def search(question_vector, pieces, count=5):
    """The best pieces for the question, the closest one first. A piece is a dictionary with
    vector, text, source and application."""
    ranked = sorted(
        pieces, key=lambda piece: closeness(question_vector, piece["vector"]), reverse=True
    )
    return ranked[:count]
