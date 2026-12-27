<img src="docs/logo.png" width="112" alt="Décalque logo">

# Décalque

Transforme un scan, une photo ou un PDF en document Word modifiable qui garde l'apparence de l'original. Tout se passe sur ton Mac.

*[Read in English](README.md)*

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

Décalque est un projet indépendant, sans lien avec Microsoft. Word est une marque de Microsoft Corporation. Le code a été écrit par Claude Code (Anthropic), à partir des idées, des choix et des retours de la personne qui porte le projet. Crédits et essais : voir le [README en anglais](README.md). Licence : [GPL-3.0](LICENSE).
