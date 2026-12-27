<div align="center">

<a href="https://github.com/codancre"><img src="docs/logo.png" width="112" height="112" alt="Décalque"></a>

<h1>Décalque</h1>

<p><a href="README.md">Français</a> · <strong>English</strong></p>

<p><strong>Turn a scan, a photo or a PDF into an editable Word document that still looks like the original.</strong><br>Everything runs on your Mac: no account, no upload.</p>

<p>
<a href="LICENSE"><img src="https://img.shields.io/github/license/codancre/decalque?style=flat-square&labelColor=0b2136&color=ffb454" alt="License"></a>
<img src="https://img.shields.io/badge/macOS-15%2B%20%C2%B7%20Apple%20silicon-ffb454?style=flat-square&labelColor=0b2136" alt="macOS 15+, Apple silicon">
</p>

<p><a href="#install">Install</a> · <a href="#good-to-know">Good to know</a> · <a href="#origin-and-what-is-new">Origin</a> · <a href="#who-makes-it">Who makes it</a></p>

</div>

*Décalque* is French for a traced copy.

![A tilted scan on the left, the Word document made from it on the right](docs/before-after.png)

## What it does

- **Word, like the original**: text, tables and pictures stay in place, and tables become real Word tables.
- **Exact text when the PDF already has it**: those pages are copied, not guessed. No recognition errors, and about 2 seconds instead of 17.
- **Searchable PDF**: same look, but you can search and copy the text. Pages that already have text are kept untouched.
- **Markdown and plain text**, for notes and websites.
- **PDF tools**: merge, extract pages, compress, rotate.
- **Private**: no account, no upload. The test suite passes with the network blocked.

Your originals are never modified or overwritten.

![The app: read and convert, and PDF tools](docs/app.png)

## Install

You need an Apple silicon Mac, macOS 15 or later, [Homebrew](https://brew.sh), Apple's command line tools (`xcode-select --install`) and about 6 GB of free space.

```bash
git clone https://github.com/codancre/decalque.git
cd decalque
./installer.sh
```

The script lists what it will install and asks before starting. It does not need root. The reading model (3.9 GB) is downloaded once from Hugging Face at a pinned revision, and its fingerprint is checked.

To remove it, run `./desinstaller.sh`: everything goes to the Trash.

## Command line

```bash
decalque scan.pdf                        # Word, like the original
decalque scan.pdf --format pdf           # searchable PDF (also md, txt)
decalque book.pdf --pages 1-3,7 --langue en-US
```

## Good to know

- Reading a scan takes 10 to 20 seconds per page on a MacBook Air M4.
- **Proofread scans**, above all numbers, names and reference codes: `0`/`O` and `1`/`l`/`I` can be mixed up.
- In "like the original" mode each paragraph sits in its own text box. To rewrite a whole document, choose "plain layout".
- Password-protected PDFs are refused.
- The preview of the Word result uses [LibreOffice](https://www.libreoffice.org) if it is installed.
- The code and its comments are in French. The app is in English and French.

## Tests

```bash
DECALQUE_MODELE="$HOME/Library/Application Support/decalque/modele" \
  "$HOME/Library/Application Support/decalque/env/bin/python" tests/essai.py
```

The tests make their own documents. They need LibreOffice.

## Origin and what is new

This is not a fork: the app and its engine were written for this project. It stands on other people's work, listed under Credits. What this project adds on top of the Baidu model:

- rebuilding the page in Word: fonts, sizes, colors, alignment, bullets, real tables, pictures cut out and put back in place;
- straightening tilted scans and cleaning uneven paper;
- taking the exact text from the PDF when it exists, and correcting the model's words with it;
- ignoring the poor text layer left in scans by older OCR software;
- the searchable PDF writer, the PDF tools and the Mac app.

## Credits

- Reading model: [Unlimited-OCR-2](https://huggingface.co/baidu/Unlimited-OCR-2) by Baidu (MIT), [converted to MLX](https://huggingface.co/mlx-community/Unlimited-OCR-2-8bit) by mlx-community. It is not included in this repository.
- [MLX](https://github.com/ml-explore/mlx) and [mlx-vlm](https://github.com/Blaizzy/mlx-vlm) (MIT), [OpenCV](https://github.com/opencv/opencv) (Apache 2.0), [Pillow](https://python-pillow.org) (MIT-CMU), [Poppler](https://poppler.freedesktop.org) and [pandoc](https://pandoc.org) (GPL).

## Who makes it

- **[@itswinancher](https://github.com/itswinancher)**: idea, choices, feedback and trials on a real Mac.
- **[Claude Code](https://claude.com/claude-code)** (Anthropic): wrote the code, the tests and this page. Yes, this app was coded with AI.

## License

Copyright (C) 2026 Codancre ([@itswinancher](https://github.com/itswinancher)). The code in this repository is licensed under [GPL-3.0 or later](LICENSE): you may use, change and share it, as long as you keep the same license and the credits. The projects it relies on keep their own licenses ([CREDITS.md](CREDITS.md)).

Décalque is an independent project, not affiliated with or endorsed by Microsoft. Word is a trademark of Microsoft Corporation.
