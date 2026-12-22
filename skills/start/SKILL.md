---
name: start
model: balanced
effort: low
description: "Gate every new task: triage it, and if it is pipelined, kick off the run with fp-start. Use for \"/start <task>\" and at the start of any new task."
metadata:
  calls: ["triage", "fp-start"]
---

# start

The entry point. Two steps, each its own skill:

1. Run `triage` on the task. It routes the task and prints the gate.
2. If the route is `pipelined`, run `fp-start` with the triage score. Otherwise stop: `triage` already did the rest.

Pass `--stop-after` hints in the request ("just scope it") through to `fp-start`, which infers them.
