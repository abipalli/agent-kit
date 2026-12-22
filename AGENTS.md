# AGENTS.md

Rules for agents working on this repo. [CONVENTIONS.md](CONVENTIONS.md) is the source of truth for
layout, frontmatter, tiers and style; read it first and don't restate it here.

## Before you commit

- Run `python3 scripts/validate.py`, `python3 scripts/validate.py --test` and `python3 -m unittest discover tests`; all must pass.
- Match the surrounding files: terse comments, one line at most, no narration.

## Commits

- Subjects and branches follow [Commits, branches and PRs](CONVENTIONS.md#commits-branches-and-prs).
- One logical change per commit, self-contained and cherry-pickable.
- No AI attribution, except the `Assisted-by: <tool>` trailer an organization requires: no `Co-authored-by` or "Generated with" trailers.
- Never push, open a PR, or rewrite history unless asked.

## Repo rules

- `skills/` and `agents/` are the source of truth. Edit them in place; nothing is generated from elsewhere.
- No symlinks anywhere in the tree.
- `vendor/` is read-only: pinned submodules, never edit them.
- Keep org specifics (accounts, repos, people, channels) out of the repo; they live in the private context pack.
