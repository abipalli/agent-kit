# Orchestration and variance

Read when running the pipeline for more than one post, or when a batch reads like one template.

## Stages, roles and tiers

Launch each stage by role, never by hand-picked model. Roles and tiers come from the user's tier file (`agent-tier <role>`); the table gives the defaults at the time of writing.

| Stage | Role | Default tier | What it does |
|---|---|---|---|
| 0 Context | conductor | balanced, medium | Loads the vault note, reads the case, runs the scripted checks below. |
| 1 Gate and plan | scoper | reasoning, high | Gates the case (facts, permission), picks the post type and a shape card (variance plan below). |
| 2 Draft | builder | balanced, medium | Writes the post to its shape card. Use `builder --risk high` (reasoning, high) for flagship posts or ones that carry a hard judgement. |
| 3 Humanize | builder (inline) | same as stage 2 | Runs the `humanizer` skill on the body; keeps every figure, label and period. |
| 4 Review | reviewer | reasoning, high, cross-family | An independent reviewer on a different model family from the builder scores readability, fit and cold-reader clarity against the review rubric. |
| 5 Fidelity | validator | reasoning, xhigh | Checks every figure and claim in the post against the case source and the Verify-before-publish table. Fails on an invented or altered number, or a forecast or quote written as an achieved result. |
| 6 Revise | builder | as stage 2 | Applies the review edits that need no new facts. One round; a second round only after a validator failure. |
| 7 Approval | human | none | Clears every row of the Verify table. Nothing is published before that. |

Scripted checks (the utility role, fast, low, or a plain script): word count 150 to 400, first line under 40 characters, no dashes, no banned words, no data hedges ("pilot", "estimate", "not measured yet" used as disclaimers), a Verify table row per figure, `verification` front matter present, front-matter word count matches. Run them before stage 4 and after stage 6.

Varying models on purpose: the builder and reviewer are different families, so the reviewer does not share the builder's habits. For a flagship post, draft twice (balanced and reasoning), let the reviewer pick or merge, and keep the one with the stronger hook and ending.

## Variance across a batch

A set of posts must not read as one template. At planning time (stage 1) give every post a shape card with these choices, and check the batch against the rules.

| Dimension | Options |
|---|---|
| Length band | short 180 to 230, medium 250 to 320, long 340 to 390 |
| Opening | number, scene, plain claim, quoted client line (paraphrased), rule statement |
| Spine | chronological, result first, contrast of two accounts, rule then its origin, arithmetic walk, assumption then re-read then change |
| Format | plain paragraphs, one short list (numbered or lines), a ledger in prose |
| Voice | I, we |
| Ending | a one-sentence lesson, a rule of thumb, what you check first now, a split of duties, a short decision list |

Rules for a batch:
- Spread lengths across all three bands; no more than a third of the posts in any one band.
- No two posts share both opening type and ending type.
- "What we learned" and "We learned" appear in at most one post of a batch.
- Mix paragraph rhythm: some one-line paragraphs, some three-sentence ones; avoid starting consecutive paragraphs with "Then", "So" or "That is".
- Keep the non-negotiables in every shape: first line under 40 characters, cold-reader context early, one bridge at most, one concrete takeaway, no dashes or banned words, figures only as given.
- Two posts on the same client sit at least a week apart and use different openings and endings.
