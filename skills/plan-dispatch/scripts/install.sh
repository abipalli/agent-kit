#!/usr/bin/env bash
# Sets up the plan and dispatch homes: folders with their AGENTS.md (kept if present), Orca folder workspaces, and
# on macOS a launchd job that re-renders the dashboard whenever the plans folder changes.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
plan_home="${PLAN_HOME:-$HOME/.agents/plan}"
dispatch_home="${DISPATCH_HOME:-$HOME/.agents/dispatch}"
plans="${PLANS_DIR:-$HOME/.agents/plans}"
mkdir -p "$plan_home" "$dispatch_home" "$plans"
for pair in "plan:$plan_home" "dispatch:$dispatch_home"; do
  role="${pair%%:*}" dir="${pair#*:}"
  [ -e "$dir/AGENTS.md" ] || cp "$here/assets/$role-AGENTS.md" "$dir/AGENTS.md"
  [ -e "$dir/CLAUDE.md" ] || ln -s AGENTS.md "$dir/CLAUDE.md"
  if command -v orca >/dev/null; then
    orca worktree list 2>/dev/null | grep -q -F "$dir" || orca repo add --path "$dir" --kind folder >/dev/null
    orca worktree set --worktree "path:$dir" --display-name "$role" >/dev/null
  fi
done
if [ "$(uname)" = Darwin ]; then
  label="${PLAN_DASHBOARD_LABEL:-local.plan-dashboard}"
  plist="$HOME/Library/LaunchAgents/$label.plist"
  sed -e "s|__LABEL__|$label|" -e "s|__SCRIPT__|$here/scripts/plan-dashboard|" -e "s|__PLANS__|$plans|g" \
    "$here/assets/plan-dashboard.plist" > "$plist"
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$plist"
fi
PLANS_DIR="$plans" "$here/scripts/plan-dashboard"
echo "plan: $plan_home  dispatch: $dispatch_home  dashboard: $plans/dashboard.html"
