<div align="center">

<a href="https://github.com/codancre"><img src="docs/logo.png" width="112" height="112" alt="Décalque"></a>

<h1>Décalque</h1>

<p><strong>Français</strong> · <a href="README_EN.md">English</a></p>

<p><strong>Transforme un scan, une photo ou un PDF en document Word modifiable qui garde l'apparence de l'original.</strong><br>Tout se passe sur ton Mac : ni compte, ni envoi.</p>

<p>
<a href="LICENSE"><img src="https://img.shields.io/github/license/codancre/decalque?style=flat-square&labelColor=0b2136&color=ffb454" alt="Licence"></a>
<img src="https://img.shields.io/badge/macOS-15%2B%20%C2%B7%20Apple%20silicon-ffb454?style=flat-square&labelColor=0b2136" alt="macOS 15+, Apple silicon">
</p>

<p><a href="#installation">Installation</a> · <a href="#à-savoir">À savoir</a> · <a href="#origine-et-nouveautés">Origine</a> · <a href="#qui-la-fait">Qui la fait</a></p>

</div>

![À gauche un scan penché, à droite le Word obtenu](docs/before-after.png)

## Ce que fait l'app

- **Word, comme l'original** : textes, tableaux et images restent en place, et les tableaux deviennent de vrais tableaux Word.
- **Texte exact quand le PDF le contient déjà** : ces pages sont copiées, pas devinées. Aucune faute de lecture, et environ 2 secondes au lieu de 17.
- **PDF cherchable** : même aspect, mais on peut chercher et copier le texte. Les pages qui ont déjà du texte restent intactes.
- **Markdown et texte brut**, pour les notes et les sites.
- **Outils PDF** : fusionner, extraire des pages, alléger, pivoter.
- **Privé** : ni compte, ni envoi. Les essais passent avec le réseau coupé.

Tes originaux ne sont jamais modifiés ni écrasés.

## Installation

Il faut un Mac Apple silicon, macOS 15 ou plus récent, [Homebrew](https://brew.sh), les outils d'Apple (`xcode-select --install`) et environ 6 Go libres.

```bash
git clone https://github.com/codancre/decalque.git
cd decalque
./installer.sh
```

Le script affiche ce qu'il va installer et demande avant de commencer, sans droits root. Le modèle de lecture (3,9 Go) est téléchargé une seule fois depuis Hugging Face, dans une version figée dont l'empreinte est vérifiée.

Pour tout retirer : `./desinstaller.sh`, qui met tout à la corbeille.

![L'app : lire et convertir, et les outils PDF](docs/app.png)

## En ligne de commande

```bash
decalque scan.pdf                        # Word, comme l'original
decalque scan.pdf --format pdf           # PDF cherchable (aussi md, txt)
decalque livre.pdf --pages 1-3,7
```

## Origine et nouveautés

Ce n'est pas la copie d'une autre app : l'app et son moteur ont été écrits pour ce projet. Il s'appuie sur le travail d'autres personnes, citées dans les crédits. Ce qu'il ajoute au modèle de Baidu :

- la page refaite dans Word : polices, tailles, couleurs, alignement, puces, vrais tableaux, images découpées et remises en place ;
- le redressement des scans penchés et le nettoyage du papier ;
- le texte exact repris du PDF quand il existe, qui sert aussi à corriger les mots du modèle ;
- la mauvaise couche de texte laissée par d'anciens logiciels d'OCR est ignorée ;
- la création de PDF cherchables, les outils PDF et l'app Mac.

## À savoir

- Lire un scan prend 10 à 20 secondes par page sur un MacBook Air M4.
- **Relis les scans**, surtout les chiffres, les noms et les références : `0`/`O` et `1`/`l`/`I` peuvent être confondus.
- En mode « comme l'original », chaque paragraphe est dans sa propre zone de texte. Pour réécrire tout un document, choisis « texte simple ».
- Les PDF protégés par un mot de passe sont refusés.
- L'aperçu du Word utilise [LibreOffice](https://www.libreoffice.org) s'il est installé.
- L'app est en français et en anglais, selon la langue du Mac.

## Essais

```bash
DECALQUE_MODELE="$HOME/Library/Application Support/decalque/modele" \
  "$HOME/Library/Application Support/decalque/env/bin/python" tests/essai.py
```

Les essais fabriquent leurs propres documents. Ils demandent LibreOffice.

## Crédits

- Modèle de lecture : [Unlimited-OCR-2](https://huggingface.co/baidu/Unlimited-OCR-2) de Baidu (MIT), [converti pour MLX](https://huggingface.co/mlx-community/Unlimited-OCR-2-8bit) par mlx-community. Il n'est pas dans ce dépôt.
- [MLX](https://github.com/ml-explore/mlx) et [mlx-vlm](https://github.com/Blaizzy/mlx-vlm) (MIT), [OpenCV](https://github.com/opencv/opencv) (Apache 2.0), [Pillow](https://python-pillow.org) (MIT-CMU), [Poppler](https://poppler.freedesktop.org) et [pandoc](https://pandoc.org) (GPL).

## Qui la fait

- **[@itswinancher](https://github.com/itswinancher)** : l'idée, les choix, les retours et les essais sur un vrai Mac.
- **[Claude Code](https://claude.com/claude-code)** (Anthropic) : l'écriture du code, des tests et de cette page. Oui, cette app a été codée avec une IA.

## Licence

Copyright (C) 2026 Codancre ([@itswinancher](https://github.com/itswinancher)). Le code de ce dépôt est sous [GPL-3.0 ou ultérieure](LICENSE) : tu peux l'utiliser, le modifier et le partager, à condition de garder la même licence et les crédits. Les projets cités gardent leur propre licence ([CREDITS.md](CREDITS.md)).

Décalque est un projet indépendant, sans lien avec Microsoft. Word est une marque de Microsoft Corporation.
