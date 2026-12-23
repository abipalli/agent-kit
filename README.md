# agent-kit

Skills, agent roles and a delivery pipeline for coding agents.

- **Skills** are plain `SKILL.md` files in the [Agent Skills](https://agentskills.io)
  format, so they work in Claude Code, Codex, Cursor and anything else that reads
  them.
- **Agents** are role definitions in `agents/<slug>/AGENTS.md`: instructions, skills
  and an access level. Which model runs a role is the consumer's config.

Every file follows [CONVENTIONS.md](CONVENTIONS.md), and `scripts/validate.py`
enforces it on every push.

## Skills

Every installed skill's description stays in your agent's context all the time,
so descriptions here are capped at 300 characters. Long detail lives in
`references/` files that load only when needed. Install only the skills you use.

**Tier** is the `model` / `effort` a skill sets when you invoke it. "inherits"
marks a skill that other skills call: it runs at its caller's tier (see
[Tiers](CONVENTIONS.md#tiers)).

### Review

| Skill | Tier | Use it to |
| :--- | :--- | :--- |
| [`deep-code-review`](skills/deep-code-review/SKILL.md) | opus / xhigh | review a diff, branch or PR in depth, with parallel passes and calibrated findings |
| [`repo-review`](skills/repo-review/SKILL.md) | opus / xhigh | audit a whole repository and triage the fixes |
| [`re-review`](skills/re-review/SKILL.md) | opus / high | check a PR's updates against your earlier review |
| [`rust-review`](skills/rust-review/SKILL.md) | inherits | add a Rust idiom lane to a review |
| [`ui-review`](skills/ui-review/SKILL.md) | inherits | add a strict UI lane to a review of anything a person sees |
| [`rust-best-practices`](skills/rust-best-practices/SKILL.md) | inherits | write or refactor idiomatic Rust (adapted from Apollo GraphQL) |
| [`submit-review`](skills/submit-review/SKILL.md) | inherits | post findings as one PR review, after you approve the exact draft |

### Writing

| Skill | Tier | Use it to |
| :--- | :--- | :--- |
| [`human-copy`](skills/human-copy/SKILL.md) | inherits | write or edit copy that reads like a person wrote it, with a scanner for machine-sounding tells |
| [`academic-paper`](skills/academic-paper/SKILL.md) | opus / high | write and review research papers on cryptography, consensus and TEEs, LaTeX included |

### Planning

| Skill | Tier | Use it to |
| :--- | :--- | :--- |
| [`grill-me`](skills/grill-me/SKILL.md) | opus / high | get interviewed on a plan or design until every branch is resolved (adapted from Matt Pocock's skills) |

### Shipping

| Skill | Tier | Use it to |
| :--- | :--- | :--- |
| [`pr`](skills/pr/SKILL.md) | sonnet / medium | make a change and open a PR from your fork |
| [`merge`](skills/merge/SKILL.md) | inherits | approve and squash-merge a PR |
| [`github-updates`](skills/github-updates/SKILL.md) | inherits | brief the PRs that need you across your repos |

### The feature pipeline

[`feature-pipeline`](skills/feature-pipeline/SKILL.md) takes one work item through
intake, scope, optional spikes, build, a review panel and an approval gate, and
ends in a PR. It is assembled from parts you can reuse:

```text
feature-pipeline
├── conductor ─ runs feature-pipeline, records every stage with run-ledger
├── scoper    ─ stage-intake, stage-scope, read-only stage-spike
├── builder   ─ stage-build, local stage-spike, each in its own worktree
└── reviewer  ─ stage-review lanes: deep-code-review, ponytail-review, rust-review
```

| Skill | Tier | Role |
| :--- | :--- | :--- |
| [`feature-pipeline`](skills/feature-pipeline/SKILL.md) | sonnet / medium | the conductor: plans, routes, records |
| [`run-ledger`](skills/run-ledger/SKILL.md) | inherits | run state, repo gates and the approval policy (`scripts/feature-pipeline.py`) |
| `stage-intake` … `stage-approve` | inherit | one skill per stage |

- **State.** Each job is one run that survives the session: a local JSON file by
  default, or a [LiteLLM](https://github.com/BerriAI/litellm) workflow run (v1.81+)
  that any UI reading those runs can show and resume. See [`run-ledger`](skills/run-ledger/SKILL.md#prerequisites).
- **Per-repo config.** Optional. A `.feature-pipeline.json` at the repo root sets the
  gates (test, lint) and the approval policy; without one, defaults apply and a
  person approves every PR. See
  [`run-ledger`](skills/run-ledger/SKILL.md#repo-config).
- **Approval.** Code decides it, not the model. `fp approve` applies the repo's
  policy: diff size, sensitive paths, review severities, gates and scope risk.
  Anything not clearly low-stakes goes to a person. Nothing merges on its own
  unless the repo sets `policy.auto_merge`.
- **New pipelines.** Reuse the `stage-*` skills and the four agent roles: write a
  pipeline skill that declares its stages. See
  [Pipelines](CONVENTIONS.md#pipelines).

### Planning

| Skill | Tier | Use it to |
| :--- | :--- | :--- |
| [`backlog-triage`](skills/backlog-triage/SKILL.md) | opus / high | review finished work and timelines, scope work into tickets, triage the backlog with kind (`feel`, `think`, `do`), priority and milestone markers, and register the tickets |

The `scoper` runs the read-only modes and returns a triage record; registering tickets needs tracker
write access, so a conductor or a person applies it. Automation takes tickets that are `do`, have a
milestone and have no open dependencies, by priority; `product-pipeline` also needs an owner-set kind
label, no `needs-owner` or `hold` label and no blocking run.

### Running a company

The standing roster for a company run by agents:

| Agent | Does |
| :--- | :--- |
| [`delegator`](agents/delegator/AGENTS.md) | takes each delegated task, plans it, assigns the parts, follows up, and brings decisions to a person |
| [`researcher`](agents/researcher/AGENTS.md) | researches and drafts from public material on low-cost models; never sees personal data |
| [`conductor`](agents/conductor/AGENTS.md) | runs the feature pipeline for code changes |
| [`copywriter`](agents/copywriter/AGENTS.md) | drafts and edits product and marketing copy that reads like a person wrote it, from facts it is given |

Code goes to the conductor, research to the researcher, and anything that spends,
sends or commits goes to a person.

### Daily coordination

| Skill | Tier | Use it to |
| :--- | :--- | :--- |
| [`plan-home`](skills/plan-home/SKILL.md) | inherits | one plan workspace renamed daily, with a nested workspace and child session per plan item, status rolled back into the plan, and a live dashboard |

### Memory and session close-out

| Skill | Tier | Use it to |
| :--- | :--- | :--- |
| [`vault`](skills/vault/SKILL.md) | inherits | load, query and update your persistent Markdown memory at `~/.agents/vault` |
| [`done`](skills/done/SKILL.md) | inherits | close a session: settle handoffs and sent drafts, record decisions, prune, say if it is safe to clear |
| [`session-prune`](skills/session-prune/SKILL.md) | opus / high | inventory what a session wrote, move what matters to its durable home, delete the rest |

### Vendored skill packs

Third-party packs live under `vendor/` as git submodules pinned to a known
commit, so an upstream change arrives only as a reviewed submodule bump.

| Pack | License | Recommended skills |
| :--- | :--- | :--- |
| [ponytail](https://github.com/DietrichGebert/ponytail) | MIT | `ponytail` (always-on minimal-code ruleset), `ponytail-review` (the review panel's over-engineering lane), `ponytail-debt` |
| [diagram-design](https://github.com/cathrynlavery/diagram-design) | MIT | `diagram-design` (branded architecture, flow, sequence and other diagrams as HTML/SVG/PNG) |
| [hyperframes](https://github.com/heygen-com/hyperframes) | Apache-2.0 | `hyperframes` (HTML rendered to video), `hyperframes-cli`, `hyperframes-registry`, `media-use`, `slideshow`, `figma`, `style-sampling`, `reverse-any-video`, `remotion-to-hyperframes` |
| [janestreet-agent-skills](https://github.com/janestreet/agent_skills) | MIT | `socratic-tutor` (Socratic tutoring to mastery: diagnostic, skill map, spaced review) |

The pack ships more skills than these. Link only the ones you want, since every
linked skill adds its description to your context.

## Install

### Claude Code plugin

```text
/plugin marketplace add abipalli/agent-kit
/plugin install agent-kit@agent-kit
```

This installs every skill and agent in the repo. External callees, such as the
vendored `ponytail-review` ([pack](#vendored-skill-packs)) and `humanizer`,
are not part of the plugin: install them separately. `scripts/validate.py` lists them
under "external skills".

### Codex, Cursor, or a subset in Claude Code

Clone with submodules, then link the skills you want into your agent's skills
directory:

```sh
git clone --recurse-submodules https://github.com/abipalli/agent-kit
cd agent-kit
for s in deep-code-review rust-review submit-review; do
  ln -s "$PWD/skills/$s" ~/.claude/skills/$s      # Codex: ~/.codex/skills, Cursor: ~/.cursor/skills
done
ln -s "$PWD/vendor/ponytail/skills/ponytail-review" ~/.claude/skills/ponytail-review
ln -s "$PWD/vendor/diagram-design/skills/diagram-design" ~/.claude/skills/diagram-design
```

A callee skill must be installed next to the skill that calls it. For example,
`deep-code-review` uses `rust-review` and `ponytail-review`. The `metadata.calls`
list in each `SKILL.md` names what a skill needs.

To keep it in a dotfiles repo, add this repo as a submodule and link from there.
Update it with `git submodule update --remote`.

## Orca bots and automations

[`orca/`](orca/README.md) holds bot charters and `orca automations create` scripts.
`orca/install.sh` creates each automation Orca doesn't have yet.

## Contributing

1. Read [CONVENTIONS.md](CONVENTIONS.md). The rules that matter most:
   - descriptions of at most 300 characters;
   - the tier rule;
   - `metadata.calls`;
   - no private paths, hosts or emails.
2. Run the checks:

   ```sh
   pip install pyyaml
   python3 scripts/validate.py --test && python3 scripts/validate.py
   ```

   `--format` rewrites frontmatter into the portable style the validator requires.
3. If you change a skill's behaviour, run its `evals/` with
   Anthropic's [`skill-creator`](https://github.com/anthropics/skills/tree/main/skills/skill-creator).

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Vendored packs keep their
own licenses.
