## Agent tests

This request changes an agent (a workflow or step file). Write its tests like this:

- Build a fake state dict (a plain `dict`) that holds every per-agent result key (<<result_keys>>)
  and every reserved key (<<reserved_keys>>).
- Fake the model call with `unittest.mock.patch` on `<<llm_call>>`. A test never reaches the real
  model.
- Call the step function, or the workflow's `<<run_method>>` method. Never import the graph library
  to build a graph yourself.
- Check that the results sit only under the agent's own name, and that the reserved keys are not
  changed by an agent that is not the answer writer (<<synthesizer>>).
