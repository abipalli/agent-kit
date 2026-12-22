---
name: stage-review
description: "Pipeline stage 4: parallel review lanes plus a validator, giving one verdict and severity counts. Loaded by a pipeline conductor such as feature-pipeline."
metadata:
  calls: ["run-ledger", "deep-code-review", "ponytail-review", "rust-review", "ui-review"]
---

# stage-review

Reviewers are read-only. When the runtime offers a choice, run the reviewers on a
different model family than the builders, because the same family tends to miss
its own mistakes. For example, if Claude built it, run the lanes through Codex or
Cursor on an OpenAI or Gemini model, and run the validator on the `reasoning` tier of
the family the lanes did not use. Record the result as the `review` stage record.

## 1. Snapshot

Write the lane's diff to a file:

```sh
git -C <worktree> diff <base>...HEAD > <lanes_dir>/<run_id>-review.diff
```

Then create a detached review worktree at the lane head:

```sh
git -C <checkout> worktree add --detach <lanes_dir>/<run_id>-review <head_sha>
```

Reviewers read only there, never in a builder's worktree.

## 2. Lanes

Run the lanes in parallel. Each `reviewer` gets:

- the diff path;
- the review worktree path;
- the base and head SHAs;
- the scope brief;
- the lane's instruction.

| Lane | Instruction |
| :--- | :--- |
| `deep` | Run the `deep-code-review` skill on this diff. Also judge whether it solves the brief. |
| `ponytail` | Run the `ponytail-review` skill: what in this diff need not exist? Skip this lane if the skill isn't installed, and say so. |
| `strict-ui` | Only when the diff changes something a person sees: views, screens, components, styles or tokens, user-facing copy, motion. Run the `ui-review` skill on this diff. Skip the lane for a diff with no visible change, and say so. |
| `architecture` | Judge drift in both directions. Prescriptive: read what the repo's docs and conventions say the system should be (CLAUDE.md, primitives, format and wire-contract docs, frozen names, crate boundaries) and flag where the diff departs from them. Descriptive: read what the code actually does around the change and flag where the docs now describe something the code no longer does, including new names or contracts the diff adds that no doc records. Say which side should change. |
| `conventions` | Check code quality and repo conventions. Commit subjects (`git log --format=%s <base>..HEAD`) and the PR title must be Conventional Commits; a subject that is not is `medium`. Read the repo's CLAUDE.md, AGENTS.md or CONTRIBUTING and the nearby code, and flag drift. Read every new comment and name next to its neighbours: a comment that repeats a variable's value, restates the code, argues for the change or breaks the file's comment style, or a name that differs from its siblings, is `medium`. For a Rust diff, also run `rust-review`. |

Each lane returns the files it read and its findings as JSON:

```json
{"examined": ["<file read>"],
 "findings": [{"id": "", "lane": "", "severity": "critical|high|medium|low", "file": "", "line": 0,
               "claim": "", "evidence": "", "fix": ""}]}
```

A clean lane still lists `examined`. The conductor compares **each lane's own** `examined` with
`git -C <worktree> diff --name-only <base>...HEAD`, or with the subset the lane was given (the `strict-ui`
lane gets only the files a person sees). A lane that did not read every file it was given is failed, even when
other lanes covered it.

The `strict-ui` lane maps its levels onto this scale: a **Critical** finding or a **Rethink** verdict is `high`, **Warning** is `medium`, **Suggestion** is `low`. A UI `medium` blocks `clean` like any other, so a cluttered or inconsistent screen goes back to the builder. Its findings must cite render evidence (a measured value or a screenshot path); the validator rejects a UI finding that has none.

A lane that errors, or returns nothing parseable, is recorded as
`{"lane": "...", "status": "failed"}`. It still counts in the verdict.

## 3. Validator

After all the lanes return, dispatch one more `reviewer` with every lane's
findings. It must:

- merge duplicates across lanes;
- check each finding against the code at `head_sha`, marking it `confirmed`,
  `plausible` or `rejected` (with a reason);
- for `strict-ui` findings, confirm the evidence exists and shows what the claim says;
- keep severity honest. `critical` means data loss, a security hole or a broken
  build; `high` means a real defect or a violation of the brief;
- check the build record's `coverage`: each acceptance criterion's test exists and
  tests that criterion. A missing or hollow one is a `high` finding. Do the same
  for each `review_focus` entry.

Evidence is the command a lane ran and its real output.

Record every surviving finding with `$FP note RUN_ID reviewer "<severity>
<file:line> <claim>"`.

## Verdict and counts

Count the confirmed and plausible findings **before anything is fixed**, and never
rewrite a round's counts afterwards:

```sh
$FP step RUN_ID review review.round '{"review": {"rounds": n, "critical": C, "high": H, "open_medium": M}}'
```

- **`clean`:** C = H = M = 0 and no lane failed. A medium that an earlier round
  answered with a deferral reason doesn't count again.
- **`changes_requested`:** anything else that ran. The conductor sends the
  findings to the builders. Each builder answers every finding with `$FP note
  RUN_ID builder "<fixed|deferred: reason> <finding>"`, then the next round
  reviews the new diff.
- **`failed`:** the validator failed, or two or more lanes failed.

Before `step.completed`, the conductor re-opens each confirmed finding (`file:line` exists at `head_sha` and the
quoted evidence matches) and runs the per-lane `examined` comparison. It records both in `verification` (`verifier: validator`).

Remove the review worktree when the stage ends.

## Record

```json
{"review": {"status": "ok", "verdict": "clean", "summary": "", "reasoning": "",
  "rounds": 1, "critical": 0, "high": 0, "open_medium": 0,
  "head_sha": "",
  "lanes": [{"lane": "deep", "status": "ok|failed", "finding_count": 0, "examined": []}],
  "findings": [{"id": "", "lanes": [], "severity": "", "validation": "", "file": "", "line": 0, "claim": "", "fix": ""}],
  "verification": {"verifier": "validator",
    "proof": [{"claim": "finding evidence matches at head_sha", "command": "git -C <review worktree> grep -n '<quoted evidence>'", "output": "<worker-pasted, trimmed>"}],
    "rerun": [{"command": "git -C <review worktree> grep -n '<quoted evidence>'", "exit": 0, "matches": true, "note": ""}],
    "rerun_by": "conductor", "verified": true},
  "next": "approve"}}
```
