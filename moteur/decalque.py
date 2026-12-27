# Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
"""OCR local : PDF ou image -> Word, PDF cherchable, Markdown ou texte. L'original n'est jamais modifié."""
import argparse, html, json, os, re, shutil, signal, subprocess, sys, tempfile
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"          # aucun accès réseau pendant la lecture
os.environ["TRANSFORMERS_OFFLINE"] = "1"
MODELE = Path(os.environ.get("DECALQUE_MODELE") or Path(__file__).resolve().parent / "modele")
BREW = "/opt/homebrew/bin/"
ANGLAIS = False
IMAGES = {".png", ".jpg", ".jpeg", ".heic", ".tif", ".tiff", ".webp", ".bmp", ".gif"}
MAX_JETONS = 6000
BLOC = re.compile(r"<BLOCK>\s*([A-Za-z_]+)\s*(?:<LEVEL(\d+)>)?\s*(?:\[([\d,\s-]+)\])?\s*(?:<LEVEL(\d+)>)?\s*<FORK>")


def L(fr, en):
    return en if ANGLAIS else fr


def tableau_propre(t):
    """Ne garde que la structure du tableau : un document ne doit pas pouvoir glisser d'autres balises."""
    def balise(m):
        nom = m[2].lower()
        if nom not in ("table", "thead", "tbody", "tr", "td", "th", "br"):
            return ""
        return f"<{m[1]}{nom}{''.join(f' {a.lower()}={chr(34)}{v}{chr(34)}' for a, v in re.findall(r'(?i)(colspan|rowspan)=.?([0-9]{1,2})', m[3]))}>"
    return re.sub(r"<(/?)([A-Za-z]+)([^<>]*)>", balise, t)


def lancer(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-400:] or f"{cmd[0]} ({r.returncode})")


def pages_demandees(texte):
    if not texte:
        return None
    s = set()
    for bout in texte.split(","):
        a, _, b = bout.partition("-")
        s.update(range(int(a), int(b or a) + 1))
    return s


def en_images(src, dossier, pages):
    if src.suffix.lower() == ".pdf":
        zone = ["-f", min(pages), "-l", max(pages)] if pages else []
        try:
            lancer(BREW + "pdftoppm", "-r", 200, *zone, "-png", src, dossier / "p")
        except RuntimeError as e:
            if "page range" in str(e):
                raise RuntimeError(L("ces pages n'existent pas dans le PDF", "these pages do not exist in the PDF"))
            raise RuntimeError(L("PDF illisible : abîmé ou protégé par un mot de passe", "unreadable PDF: damaged or password protected"))
        im = sorted(dossier.glob("p-*.png"))
        return [i for i in im if not pages or int(i.stem.split("-")[1]) in pages]
    if src.suffix.lower() in IMAGES:
        from PIL import Image, ImageOps
        if src.suffix.lower() == ".heic":
            lancer("/usr/bin/sips", "-s", "format", "png", src, "--out", dossier / "h.png")
            src = dossier / "h.png"
        with Image.open(src) as i:
            ImageOps.exif_transpose(i).convert("RGB").save(dossier / "p-1.png")
        return [dossier / "p-1.png"]
    raise RuntimeError(L("format non pris en charge (PDF ou image attendu)", "unsupported format (PDF or image expected)"))


def en_html(brut, image, dossier):
    """Convertit la sortie du modèle pour une page en HTML."""
    from PIL import Image
    brut = brut.replace("<PAGE>", "")
    marques = list(BLOC.finditer(brut))
    if not marques:
        return "".join(f"<p>{html.escape(l)}</p>" for l in brut.splitlines() if l.strip())
    sortie, liste = [], []

    def vider():
        if liste:
            sortie.append("<ul>" + "".join(f"<li><p>{x}</p></li>" for x in liste) + "</ul>")
            liste.clear()

    for n, m in enumerate(marques):
        fin = marques[n + 1].start() if n + 1 < len(marques) else len(brut)
        genre = re.sub(r"^(cross|append)_", "", m[1].lower())
        texte = brut[m.end():fin].strip()
        if genre in ("image", "figure", "chart", "seal", "photo") and m[3]:
            c = [int(x) for x in m[3].split(",")]
            with Image.open(image) as i:
                L, H = i.size
                z = (c[0] * L // 1000, c[1] * H // 1000, c[2] * L // 1000, c[3] * H // 1000)
                if len(c) == 4 and z[2] - z[0] > 15 and z[3] - z[1] > 15:
                    vider()
                    f = dossier / f"{image.stem}-img{n}.png"
                    i.crop(z).save(f, dpi=(200, 200))
                    sortie.append(f'<p><img src="{f}"></p>')
        if not texte:
            continue
        if genre == "table" or texte.startswith("<table"):
            vider()
            sortie.append(re.sub(r"<table>", '<table border="1">', tableau_propre(texte)))
            continue
        t = html.escape(html.unescape(texte), quote=False)
        if genre == "title":
            vider()
            sortie.append(f"<h{min(int(m[2] or m[4] or 1), 6)}>{t}</h{min(int(m[2] or m[4] or 1), 6)}>")
        elif re.match(r"[-•*]\s+", t):
            liste += [re.sub(r"^[-•*]\s+", "", l) for l in t.splitlines() if l.strip()]
        else:
            vider()
            sortie += [f"<p>{p.strip().replace(chr(10), '<br>')}</p>" for p in re.split(r"\n\s*\n", t)]
    vider()
    return "\n".join(sortie)


def blocs(brut):
    """[(genre, bbox, texte)] pour une page."""
    brut = brut.replace("<PAGE>", "")
    m = list(BLOC.finditer(brut))
    return [(re.sub(r"^(cross|append)_", "", a[1].lower()), [int(v) for v in a[3].split(",")] if a[3] else None,
             brut[a.end():b.start() if b else len(brut)].strip()) for a, b in zip(m, m[1:] + [None])]


def fidele(brut, mots):
    """Sortie du modèle, avec les mots exacts du PDF là où ils existent."""
    import texte
    m = list(BLOC.finditer(brut))
    r = brut[:m[0].start()] if m else brut
    for a, b in zip(m, m[1:] + [None]):
        r += a[0] + texte.corriger(brut[a.end():b.start() if b else len(brut)], [int(v) for v in a[3].split(",")] if a[3] else None, mots)
    return r


def apercu(docx, pdf):
    """Rend un Word en PDF avec LibreOffice, pour l'aperçu de l'app."""
    with tempfile.TemporaryDirectory() as t:
        lancer("/Applications/LibreOffice.app/Contents/MacOS/soffice", f"-env:UserInstallation=file://{t}/profil", "--headless",
               "--convert-to", "pdf", "--outdir", t, docx)
        os.replace(next(Path(t).glob("*.pdf")), pdf)


def destination(src, dossier, ext):
    suffixe = L("cherchable", "searchable") if ext == "pdf" else L("modifiable", "editable") if ext == "docx" else L("texte", "text")
    base = (Path(dossier) if dossier else src.parent) / f"{src.stem} - {suffixe}"
    sortie, n = base.with_name(f"{base.name}.{ext}"), 2
    while sortie.exists():
        sortie, n = base.with_name(f"{base.name} {n}.{ext}"), n + 1
    return sortie


def main():
    a = argparse.ArgumentParser(prog="decalque", description="Transforme un scan, une photo ou un PDF en Word modifiable, sur ce Mac.")
    a.add_argument("fichiers", nargs="+", type=Path)
    a.add_argument("--pages", help="pages à lire dans un PDF, ex. 1-3,7")
    a.add_argument("--dossier", help="où ranger le résultat (par défaut : à côté de l'original)")
    a.add_argument("--ouvrir", action="store_true", help="ouvrir le résultat à la fin")
    a.add_argument("--simple", action="store_true", help="texte au fil de la page, sans garder l'apparence de l'original")
    a.add_argument("--format", choices=("docx", "pdf", "md", "txt"), default="docx", help="docx (par défaut), pdf cherchable, md ou txt")
    a.add_argument("--tout-relire", action="store_true", help="relit aussi les pages qui contiennent déjà du texte")
    a.add_argument("--langue", default="fr-FR", help="langue des messages et du correcteur de Word, ex. en-US")
    a.add_argument("--apercu", type=Path, metavar="PDF", help="ne lit rien : rend le Word donné en PDF")
    a.add_argument("--json", action="store_true", help="progression en JSON (utilisé par l'app)")
    o = a.parse_args()
    global ANGLAIS
    if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", o.langue):
        a.error("--langue attend par exemple fr-FR")
    ANGLAIS = not o.langue.lower().startswith("fr")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))   # annulation : nettoie les fichiers temporaires

    def dire(texte, erreur=False, **evt):
        if o.json:
            print(json.dumps(evt, ensure_ascii=False), flush=True)
        else:
            print(texte, file=sys.stderr if erreur else sys.stdout, flush=True)

    try:
        pages = pages_demandees(o.pages)
    except ValueError:
        a.error("--pages attend par exemple 1-3,7")
    absents = [str(f) for f in o.fichiers if not f.is_file()]
    if absents:
        dire("Fichier introuvable : " + ", ".join(absents), True, evt="echec", message=L("Fichier introuvable", "File not found"))
        sys.exit(1)

    if o.apercu:
        apercu(o.fichiers[0].resolve(), o.apercu)
        return

    import cv2, cherchable, identique, texte
    charge = []

    def reconnaitre(image):
        """Lit une image avec le modèle, chargé seulement au premier besoin."""
        if not charge:
            if not (MODELE / "config.json").is_file():
                raise RuntimeError(L("modèle de lecture absent : relance l'installation", "reading model missing: run the installer again"))
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()):
                from mlx_vlm import generate, load
                from mlx_vlm.prompt_utils import apply_chat_template
                modele, proc = load(str(MODELE))
            charge.extend((generate, modele, proc, apply_chat_template(proc, modele.config, "Multi page parsing.", num_images=1)))
        generate, modele, proc, invite = charge
        return generate(modele, proc, invite, image=[str(image)], max_tokens=MAX_JETONS, temperature=0.0, verbose=False)

    identite = o.format == "docx" and not o.simple
    echecs = 0
    for src in o.fichiers:
        src = src.resolve()
        try:
            with tempfile.TemporaryDirectory() as t:
                t = Path(t)
                pdf = src.suffix.lower() == ".pdf"
                images = en_images(src, t, pages)
                if not images:
                    raise RuntimeError(L("aucune page à lire", "no page to read"))
                connu = texte.lire(BREW, src) if pdf and not o.tout_relire else {}
                corps, coupees, vraies, feuilles, exactes = [], [], [], [], 0
                for n, im in enumerate(images, 1):
                    dire(f"{src.name} : page {n}/{len(images)}…", evt="page", n=n, total=len(images))
                    num = int(im.stem.split("-")[1])
                    k = connu.get(num)
                    if o.format == "pdf" and k and k["image"] < 0.35:      # déjà cherchable : page d'origine intacte
                        lancer(BREW + "pdfseparate", "-f", num, "-l", num, src, t / f"f-{n}.pdf")
                        feuilles.append(t / f"f-{n}.pdf"); exactes += 1
                        continue
                    if o.format == "txt" and k and k["image"] < 0.35 and not k["tourne"]:
                        corps.append("".join(f"<p>{html.escape(' '.join(b[2].split()))}</p>" for b in k["blocs"])); exactes += 1
                        continue
                    px, blanc = cv2.imread(str(im)), False
                    if k is None:
                        px = identique.redresser(px)
                    if identite or k is None:
                        clair, blanc = identique.blanchir(px)
                        cv2.imwrite(str(im), clair)
                    else:
                        clair = px
                    # une photo n'a pas de taille réelle fiable : on la ramène à une page A4
                    ppp = 200 if pdf else max(min(px.shape[:2]) / 8.27, max(px.shape[:2]) / 11.69)
                    if identite and k and k["image"] < 0.35 and not k["tourne"] and not texte.quadrillage(px):
                        lus = [(g, b, html.escape(v, quote=False)) for g, b, v in k["blocs"]]; exactes += 1
                    else:
                        r = reconnaitre(im)
                        if r.generation_tokens >= MAX_JETONS:
                            coupees.append(str(num))
                        brut = r.text
                        if k:
                            brut = fidele(brut, k["mots"])
                        lus = blocs(brut)
                        if not identite and o.format != "pdf":
                            corps.append(en_html(brut, im, t))
                    if identite:
                        corps.append("".join(b[2] for b in lus))
                        vraies.append(identique.page_xml(clair, lus, ppp, n, blanc))
                    elif o.format == "pdf":
                        corps.append("".join(b[2] for b in lus))
                        cherchable.ecrire(px, lus, ppp, t / f"f-{n}.pdf"); feuilles.append(t / f"f-{n}.pdf")
                if not feuilles and not re.sub(r"<[^>]+>", "", "".join(corps)).strip() and "<img" not in "".join(corps):
                    raise RuntimeError(L("aucun texte trouvé", "no text found"))
                sortie = destination(src, o.dossier, o.format)
                if identite:
                    identique.ecrire(vraies, sortie, o.langue)
                elif o.format == "pdf":
                    if len(feuilles) == 1:
                        shutil.copyfile(feuilles[0], sortie)
                    else:
                        lancer(BREW + "pdfunite", *feuilles, sortie)
                else:
                    page = t / "doc.html"
                    tout = "\n".join(corps)
                    if o.format != "docx":
                        tout = re.sub(r"<p><img[^>]*></p>", "", tout)
                    page.write_text('<html><head><meta charset="utf-8"></head><body>' + tout + "</body></html>", encoding="utf-8")
                    vers = {"docx": ["docx", "-M", f"lang={o.langue}"], "md": ["gfm", "--wrap=none"], "txt": ["plain", "--wrap=none"]}[o.format]
                    lancer(BREW + "pandoc", "-f", "html", "-t", *vers, page, "-o", sortie)
            dire(L(f"Créé : {sortie}", f"Created: {sortie}"), evt="fini", sortie=str(sortie), pages=len(images), exactes=exactes)
            if coupees:
                m = L(f"Page(s) {', '.join(coupees)} trop longue(s) : texte peut-être incomplet.", f"Page(s) {', '.join(coupees)} too long: text may be incomplete.")
                dire(m, True, evt="attention", message=m)
            if o.ouvrir:
                subprocess.run(["/usr/bin/open", str(sortie)])
        except Exception as e:
            echecs += 1
            dire(L("ÉCHEC", "FAILED") + f" {src.name} : {e}", True, evt="echec", message=str(e))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
