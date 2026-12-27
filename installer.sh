#!/bin/bash
# Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
# Installe Décalque sur ce Mac, sans root. Installs Décalque, without root. Usage: ./installer.sh [--yes]
# Everything goes into ~/Library/Application Support/decalque, ~/Applications and ~/.local/bin/decalque.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
D="$HOME/Library/Application Support/decalque"; APP="$HOME/Applications/Décalque.app"; CMD="$HOME/.local/bin/decalque"
DEPOT=mlx-community/Unlimited-OCR-2-8bit; REVISION=455c2df42a9df93fe4fbd945784d635d74b6261c
SOMME=50cde2235082e36f8f097fd946db387dd71b007157e469b22a206c2326093b10
BREW="${BREW:-/opt/homebrew/bin}"
case "$(defaults read -g AppleLanguages 2>/dev/null | sed -n 2p)" in *fr*) FR=1;; *) FR=;; esac
m() { if [ -n "$FR" ]; then echo "$1"; else echo "$2"; fi; }
stop() { echo "✗ $*" >&2; exit 1; }

[ "$(uname -m)" = arm64 ] || stop "$(m "Il faut un Mac Apple silicon." "An Apple silicon Mac is required.")"
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 15 ] || stop "$(m "Il faut macOS 15 ou plus récent." "macOS 15 or later is required.")"
xcrun --find swiftc >/dev/null 2>&1 || stop "$(m "Les outils d'Apple manquent. Lance : xcode-select --install" "Apple's command line tools are missing. Run: xcode-select --install")"
[ -x "$BREW/brew" ] || stop "$(m "Homebrew manque. Voir https://brew.sh" "Homebrew is missing. See https://brew.sh")"
if [ -e "$CMD" ] && ! grep -q 'decalque.py' "$CMD"; then stop "$(m "$CMD existe déjà et ne vient pas d'ici. Rien n'a été changé." "$CMD already exists and is not ours. Nothing was changed.")"; fi

manque=(); for p in pdftoppm:poppler pandoc:pandoc uv:uv; do [ -x "$BREW/${p%%:*}" ] || manque+=("${p#*:}"); done
UV="$BREW/uv"; if [ ! -x "$UV" ] && command -v uv >/dev/null; then UV="$(command -v uv)"; manque=($(printf '%s\n' "${manque[@]}" | grep -vx uv || true)); fi
m "À installer :" "This will install:"
[ ${#manque[@]} -eq 0 ] || m "  · avec Homebrew : ${manque[*]}" "  · with Homebrew: ${manque[*]}"
m "  · un environnement Python à part, versions et empreintes figées (moteur/requirements.txt)" "  · a private Python environment, versions and fingerprints pinned (moteur/requirements.txt)"
[ -f "$D/modele/model.safetensors" ] || m "  · le modèle de lecture $DEPOT (MIT, 3,9 Go) depuis huggingface.co" "  · the reading model $DEPOT (MIT, 3.9 GB) from huggingface.co"
m "  · $APP, construite sur ce Mac" "  · $APP, built on this Mac"
if [ "${1:-}" != --yes ]; then read -r -p "$(m "Continuer ? [o/N] " "Continue? [y/N] ")" r; [[ "$r" = [yYoO]* ]] || exit 0; fi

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
m "Vérification du modèle…" "Checking the model…"
if [ "$(shasum -a 256 "$D/modele/model.safetensors" | cut -d' ' -f1)" != "$SOMME" ]; then
  mv "$D/modele/model.safetensors" "$D/modele/model.safetensors.bad"; stop "$(m "Le modèle ne correspond pas à son empreinte publiée. Il est mis de côté ; relance ce script." "The model does not match its published fingerprint. It was set aside; run this script again.")"
fi

cat > "$CMD" <<'C'
#!/bin/sh
D="$HOME/Library/Application Support/decalque"
exec "$D/env/bin/python" "$D/decalque.py" "$@"
C
chmod 755 "$CMD"
bash "$ICI/app/construire.sh" "$APP"
m "✓ C'est prêt. Ouvre « Décalque » dans le dossier Applications de ton compte." "✓ Done. Open “Décalque” from ~/Applications."
[ -d /Applications/LibreOffice.app ] || m "  En option : LibreOffice donne un aperçu fidèle du Word dans l'app." "  Optional: LibreOffice gives an exact preview of the Word result inside the app."
