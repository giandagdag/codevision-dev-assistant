def run(state):
    parts = state.get("step_results", {})
    return {"answer": "Checked: " + ", ".join(sorted(parts))}
