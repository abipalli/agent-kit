#!/bin/sh
# Weekdays 07:00: open the dispatch home with today's dispatch prompt typed but not sent (skill: plan-dispatch).
repo="$(cd "$(dirname "$0")/../.." && pwd)"
home="${DISPATCH_HOME:-$HOME/.agents/dispatch}"
orca automations create \
  --name "Dispatch preload" \
  --provider claude --workspace "path:$home" --workspace-mode existing \
  --trigger "0 7 * * 1-5" --timezone "${ORCA_TZ:-America/Los_Angeles}" \
  --precheck "test -f \"\${PLANS_DIR:-\$HOME/.agents/plans}/\$(date +%F).md\"" \
  --prompt "Run $repo/skills/plan-dispatch/scripts/dispatch-preload.sh once and reply with its one-line output. Do nothing else: don't read the plan, don't type into or message the new terminal, and don't start any work."
