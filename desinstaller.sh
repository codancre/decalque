#!/bin/bash
# Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
# Met Décalque à la corbeille, sans toucher aux documents. Moves Décalque to the Trash.
set -euo pipefail
C="$HOME/.Trash/Décalque $(date +%Y-%m-%d-%H%M%S)"; mkdir -p "$C"
for f in "$HOME/Library/Application Support/decalque" "$HOME/Applications/Décalque.app"; do [ ! -e "$f" ] || mv "$f" "$C/"; done
if grep -qs 'decalque.py' "$HOME/.local/bin/decalque"; then mv "$HOME/.local/bin/decalque" "$C/decalque"; fi
echo "✓ Corbeille / Trash : $C"
