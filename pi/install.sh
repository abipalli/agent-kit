#!/bin/sh
# Symlink Pi extensions from pi/extensions/ into ~/.pi/agent/extensions/.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
dest="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/extensions"
mkdir -p "$dest"

for f in "$here/extensions"/*.ts; do
    [ -e "$f" ] || continue
    name="$(basename "$f")"
    target="$dest/$name"
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$f" ]; then
        echo "  ok    $name"
        continue
    fi
    ln -sf "$f" "$target"
    echo "  link  $name -> $f"
done
