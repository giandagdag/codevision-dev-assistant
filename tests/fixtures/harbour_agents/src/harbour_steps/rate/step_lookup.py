RATES = {"HOME": 4.5, "CAR": 6.0}


def run(state):
    rate = RATES.get(state.get("question", ""), 0.0)
    return {"step_results": {"RATE_LOOKUP": {"rate": rate}}}
