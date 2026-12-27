#!/bin/bash
# Moves Décalque to the Trash. Your documents are not touched.
set -euo pipefail
C="$HOME/.Trash/Décalque $(date +%Y-%m-%d-%H%M%S)"; mkdir -p "$C"
for f in "$HOME/Library/Application Support/decalque" "$HOME/Applications/Décalque.app"; do [ ! -e "$f" ] || mv "$f" "$C/"; done
if grep -qs 'decalque.py' "$HOME/.local/bin/decalque"; then mv "$HOME/.local/bin/decalque" "$C/decalque"; fi
echo "✓ In the Trash: $C"
