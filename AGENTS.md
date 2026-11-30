# AGENTS.md

Rules for agents working on this repo. [CONVENTIONS.md](CONVENTIONS.md) is the source of truth for
layout, frontmatter, tiers and style; read it first and don't restate it here.

## Before you commit

- Run `python scripts/validate.py` and `python scripts/validate.py --test`; both must pass.
- Match the surrounding files: terse comments, one line at most, no narration.

## Commits

- Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`).
- One logical change per commit, self-contained and cherry-pickable.
- No AI attribution: no `Co-authored-by` or "Generated with" trailers.
- Never push, open a PR, or rewrite history unless asked.

## Repo rules

- `skills/` and `agents/` are the source of truth. Edit them in place; nothing is generated from elsewhere.
- No symlinks anywhere in the tree.
- `vendor/` is read-only: pinned submodules, never edit them.
- Keep org specifics (accounts, repos, people, channels) out of the repo; they live in the private context pack.
