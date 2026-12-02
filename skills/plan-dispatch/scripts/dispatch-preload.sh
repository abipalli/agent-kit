#!/usr/bin/env bash
# Opens an idle agent terminal in the dispatch home and types today's dispatch prompt without submitting it,
# so a person reviews it and presses Enter. Skips the day when there is no plan file.
set -euo pipefail
plans="${PLANS_DIR:-$HOME/.agents/plans}"
home="${DISPATCH_HOME:-$HOME/.agents/dispatch}"
agent="${DISPATCH_AGENT:-claude}"
plan="$plans/$(date +%F).md"
[ -f "$plan" ] || { echo "no plan at $plan; nothing preloaded"; exit 0; }
# Model flags: $DISPATCH_AGENT_ARGS, else agent-tier's conductor tier when installed, else the agent's default.
if [ -n "${DISPATCH_AGENT_ARGS:-}" ]; then
  read -r -a model_args <<< "$DISPATCH_AGENT_ARGS"
elif command -v agent-tier >/dev/null; then
  read -r -a tier <<< "$(agent-tier conductor --for orca --agent "$agent")"
  model_args=("${tier[@]:2}")
else
  model_args=()
fi
msg="You are today's dispatch conductor. Follow AGENTS.md in this folder. Read ${plan}, its Agent queue and Not today, plus the live handoffs and orca orchestration run-list. Show me, in under 15 lines: each queue item with its role and gate, anything still running from yesterday, and what could run in parallel. Then wait for my go on each item; start nothing until I say so."
cd "$home"
out=$(orca agent launch --agent "$agent" "${model_args[@]}" --surface terminal --worktree "path:$home" --json)
term=$(printf '%s' "$out" | grep -o -m1 -E 'term_[0-9a-f-]+' || true)
[ -n "$term" ] || { echo "launch gave no terminal handle: $out" >&2; exit 1; }
# Wait for the agent's input prompt before typing.
for _ in $(seq 1 30); do
  orca terminal read --terminal "$term" 2>/dev/null | grep -q '❯' && break
  sleep 2
done
orca terminal send --terminal "$term" --text "$msg" >/dev/null
echo "preloaded (not sent) in $term"
