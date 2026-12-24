---
name: start
model: balanced
effort: low
description: "Gate every new task: check it fits this session, triage it, and if it is pipelined, kick off the run with fp-start. Use for \"/start <task>\" and at the start of any new task."
metadata:
  calls: ["triage", "fp-start", "done"]
---

# start

The entry point. Four steps; the first two run before anything is scored.

## 1. Check the skills

`triage` and `fp-start` must be installed. If either is not in the skill list, stop and say:
`start needs the <name> skill and it is not installed. Reinstall agent-kit, or rerun the installer that links its skills/ into your skills directory.`
Don't improvise the missing step.

## 2. Session fit

Skip when this session has no earlier work, as in a dispatched session whose first message is this task.
Otherwise apply "Same session or a new one" in the `orca-placement` rule to this request, with this
session's current work as the task. Without that rule, go on to step 3 and say
`Session fit: same (orca-placement rule not loaded)`.

Say one line, before anything else: `Session fit: same (<why>)` or `Session fit: separate (<why>)`.

- **Same**: go on to step 3.
- **Separate**: offer to dispatch it (AskUserQuestion: dispatch, or run it here). On dispatch, start a new
  session through the user's launcher and placement rules, stop, and say where it runs. Its brief is the
  request verbatim, any context it cannot see, and this last line:
  ``Start with /start, and when finished, run `done`.`` On "run it here", go on to step 3.

A dispatched session ends with its `done` verdict as the last line (see `done`, "Automatic run"), so the
user can read it and run `done` to close it.

## 3. Triage

Run `triage` on the task. It routes the task and prints the gate.

## 4. Pipeline

If the route is `pipelined`, run `fp-start` with the triage score. Otherwise stop: `triage` already did
the rest.

Pass `--stop-after` hints in the request ("just scope it") through to `fp-start`, which infers them.
