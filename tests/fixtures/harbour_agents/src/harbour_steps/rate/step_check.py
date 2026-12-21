def run(state):
    looked_up = state["step_results"].get("RATE_LOOKUP", {})
    return {"step_results": {"RATE_CHECK": {"ok": looked_up.get("rate", 0.0) > 0}}}
