#!/usr/bin/env bash
# Sets up the plan home and the items repo: folders with their AGENTS.md (kept if present), Orca registration, and
# on macOS a launchd job that re-renders the dashboard whenever the plans folder changes.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
plan_home="${PLAN_HOME:-$HOME/.agents/orchestrator}"
items_repo="${ITEMS_REPO:-$HOME/.agents/items}"
plans="${PLANS_DIR:-$HOME/.agents/plans}"
mkdir -p "$plan_home" "$items_repo" "$plans"
[ -e "$plan_home/AGENTS.md" ] || cp "$here/assets/plan-AGENTS.md" "$plan_home/AGENTS.md"
[ -e "$plan_home/CLAUDE.md" ] || ln -s AGENTS.md "$plan_home/CLAUDE.md"
if [ ! -e "$items_repo/.git" ]; then
  git -C "$items_repo" init -q
  cp "$here/assets/item-AGENTS.md" "$items_repo/AGENTS.md"
  ln -s AGENTS.md "$items_repo/CLAUDE.md"
  git -C "$items_repo" add AGENTS.md CLAUDE.md
  git -C "$items_repo" commit -q -m "chore: add item instructions"
fi
if command -v orca >/dev/null; then
  orca repo list --json | grep -q -F "\"path\": \"$plan_home\"" || orca repo add --path "$plan_home" --kind folder >/dev/null
  orca repo list --json | grep -q -F "\"path\": \"$items_repo\"" || orca repo add --path "$items_repo" >/dev/null
fi
if [ "$(uname)" = Darwin ]; then
  label="${PLAN_DASHBOARD_LABEL:-local.plan-dashboard}"
  plist="$HOME/Library/LaunchAgents/$label.plist"
  sed -e "s|__LABEL__|$label|" -e "s|__SCRIPT__|$here/scripts/plan-dashboard|" -e "s|__PLANS__|$plans|g" \
    "$here/assets/plan-dashboard.plist" > "$plist"
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$plist"
fi
PLANS_DIR="$plans" "$here/scripts/plan-dashboard"
echo "plan home: $plan_home  items repo: $items_repo  dashboard: $plans/dashboard.html"
