#!/bin/bash
# Installs Décalque on this Mac, without root. Usage: ./installer.sh [--yes]
# Everything goes into ~/Library/Application Support/decalque, ~/Applications and ~/.local/bin/decalque.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
D="$HOME/Library/Application Support/decalque"; APP="$HOME/Applications/Décalque.app"; CMD="$HOME/.local/bin/decalque"
DEPOT=mlx-community/Unlimited-OCR-2-8bit; REVISION=455c2df42a9df93fe4fbd945784d635d74b6261c
SOMME=50cde2235082e36f8f097fd946db387dd71b007157e469b22a206c2326093b10
BREW="${BREW:-/opt/homebrew/bin}"
stop() { echo "✗ $*" >&2; exit 1; }

[ "$(uname -m)" = arm64 ] || stop "An Apple silicon Mac is required."
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 15 ] || stop "macOS 15 or later is required."
xcrun --find swiftc >/dev/null 2>&1 || stop "Apple's command line tools are missing. Run: xcode-select --install"
[ -x "$BREW/brew" ] || stop "Homebrew is missing. See https://brew.sh"
if [ -e "$CMD" ] && ! grep -q 'decalque.py' "$CMD"; then stop "$CMD already exists and is not ours. Nothing was changed."; fi

manque=(); for p in pdftoppm:poppler pandoc:pandoc uv:uv; do [ -x "$BREW/${p%%:*}" ] || manque+=("${p#*:}"); done
UV="$BREW/uv"; if [ ! -x "$UV" ] && command -v uv >/dev/null; then UV="$(command -v uv)"; manque=($(printf '%s\n' "${manque[@]}" | grep -vx uv || true)); fi
echo "This will install:"
[ ${#manque[@]} -eq 0 ] || echo "  · with Homebrew: ${manque[*]}"
echo "  · a private Python environment, versions and fingerprints pinned (moteur/requirements.txt)"
[ -f "$D/modele/model.safetensors" ] || echo "  · the reading model $DEPOT (MIT, 3.9 GB) from huggingface.co"
echo "  · $APP, built on this Mac"
if [ "${1:-}" != --yes ]; then read -r -p "Continue? [y/N] " r; [[ "$r" = [yYoO]* ]] || exit 0; fi

[ ${#manque[@]} -eq 0 ] || "$BREW/brew" install "${manque[@]}"
mkdir -p "$D/modele" "$(dirname "$CMD")" "$(dirname "$APP")"
cp "$ICI"/moteur/*.py "$D/"
[ -x "$D/env/bin/python" ] || "$UV" venv --quiet --python 3.13 "$D/env"
"$UV" pip install --quiet --python "$D/env/bin/python" --require-hashes -r "$ICI/moteur/requirements.txt"

for f in config.json generation_config.json processor_config.json special_tokens_map.json tokenizer_config.json chat_template.jinja README.md model.safetensors.index.json tokenizer.json model.safetensors; do
  [ -f "$D/modele/$f" ] && continue
  echo "↓ $f"
  curl --fail --location --proto '=https' --retry 3 -C - -# -o "$D/modele/$f.part" "https://huggingface.co/$DEPOT/resolve/$REVISION/$f"
  mv "$D/modele/$f.part" "$D/modele/$f"
done
echo "Checking the model…"
if [ "$(shasum -a 256 "$D/modele/model.safetensors" | cut -d' ' -f1)" != "$SOMME" ]; then
  mv "$D/modele/model.safetensors" "$D/modele/model.safetensors.bad"; stop "The model does not match its published fingerprint. It was set aside; run this script again."
fi

cat > "$CMD" <<'C'
#!/bin/sh
D="$HOME/Library/Application Support/decalque"
exec "$D/env/bin/python" "$D/decalque.py" "$@"
C
chmod 755 "$CMD"
bash "$ICI/app/construire.sh" "$APP"
echo "✓ Done. Open “Décalque” from ~/Applications."
[ -d /Applications/LibreOffice.app ] || echo "  Optional: LibreOffice gives an exact preview of the Word result inside the app."
