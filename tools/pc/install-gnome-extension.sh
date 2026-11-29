#!/bin/bash
# Install + enable the bs5-kiosk GNOME Shell extension (no sudo).
# GNOME on Wayland only picks up a new extension after you log out and back in.
set -euo pipefail
UUID=bs5-kiosk@beosound5c
SRC="$(cd "$(dirname "$0")" && pwd)/gnome-extension/$UUID"
DEST="$HOME/.local/share/gnome-shell/extensions/$UUID"

mkdir -p "$(dirname "$DEST")"
rm -rf "$DEST"
cp -r "$SRC" "$DEST"
echo "✓ copied to $DEST"

# Add to enabled-extensions directly: `gnome-extensions enable` refuses an
# extension the running shell hasn't loaded yet.
python3 - "$UUID" <<'EOF'
import ast, subprocess, sys
uuid = sys.argv[1]
cur = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                     capture_output=True, text=True, check=True).stdout.strip()
lst = [] if cur.startswith("@as") else ast.literal_eval(cur)
if uuid not in lst:
    lst.append(uuid)
    subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(lst)], check=True)
print("✓ enabled in GNOME settings:", lst)
EOF

# GNOME keeps running the copy it loaded at login, so compare versions.
VERSION="$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))['version'])" "$DEST/metadata.json")"
INFO="$(gnome-extensions info "$UUID" 2>/dev/null || true)"
if grep -qi "state: active" <<<"$INFO" && grep -qiE "version: $VERSION$" <<<"$INFO"; then
  echo "✓ version $VERSION active now"
else
  echo "→ Log out and back in to load it. To remove: rm -r $DEST"
fi
