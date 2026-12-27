# Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
"""Essais de bout en bout sur des documents fabriqués ici. Usage : python tests/essai.py [dossier]"""
import difflib, json, os, re, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
import cv2, numpy as np

ICI = Path(__file__).resolve().parent.parent
MOTEUR = [sys.executable, str(ICI / "moteur/decalque.py"), "--json"]
B = "/opt/homebrew/bin/"
T = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp())
T.mkdir(parents=True, exist_ok=True)
PARA = ["Réunion du 14 mars 2026 à 18 h 45", "L’association a voté un budget de 12 480,75 € pour l’année, soit 3,6 % de plus qu’en 2025. Les élèves inscrits l’été dernier garderont leur place jusqu’à Noël.",
        "Référence du dossier : AZ-0O1l-7789-Q. Contact : bureau@exemple.org, « Œuvre & Forêt »."]
TAB = [["Poste", "Prévu", "Dépensé"], ["Matériel", "4 200,00 €", "3 987,15 €"], ["Déplacements", "1 150,50 €", "1 310,00 €"], ["Imprimerie", "860,00 €", "0,00 €"]]
corps = f"<h1>{PARA[0]}</h1><p>{PARA[1]}</p><p>{PARA[2].replace('&', '&amp;')}</p>"
table = "<table border='1' cellspacing='0' cellpadding='6' width='90%'>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in TAB) + "</table>"
lance = lambda *c, **k: subprocess.run([str(x) for x in c], capture_output=True, text=True, **k)
ok = ko = 0


def verifier(nom, cond, detail=""):
    global ok, ko
    ok, ko = ok + bool(cond), ko + (not cond)
    print("OK " if cond else "KO ", nom, detail, flush=True)


def fabriquer(nom, contenu):
    (T / f"{nom}.html").write_text(f"<html><head><meta charset='utf-8'></head><body style='font-family:Arial;font-size:12pt'>{contenu}</body></html>")
    lance("/Applications/LibreOffice.app/Contents/MacOS/soffice", f"-env:UserInstallation=file://{T}/profil", "--headless", "--convert-to", "pdf:writer_web_pdf_Export", "--outdir", T, T / f"{nom}.html")
    return T / f"{nom}.pdf"


def scanner(pdf, nom, angle=0.8, ext="png"):
    lance(B + "pdftoppm", "-r", 150, "-png", "-singlefile", pdf, T / nom)
    im = cv2.imread(str(T / f"{nom}.png")); h, l = im.shape[:2]
    im = cv2.warpAffine(im, cv2.getRotationMatrix2D((l / 2, h / 2), angle, 1), (l, h), borderValue=(255, 255, 255))
    im = np.clip(im * 0.93 + np.random.default_rng(1).normal(0, 6, im.shape), 0, 255).astype(np.uint8)
    f = T / f"{nom}.{ext}"; cv2.imwrite(str(f), im); return f


def convertir(f, *o):
    d = time.time(); r = lance(*MOTEUR, "--dossier", T, *o, "--", f)
    e = {}
    for l in r.stdout.splitlines():
        v = json.loads(l); e[v["evt"]] = v
    if "fini" not in e and "echec" not in e:
        print(r.stderr[-600:])
    return e, time.time() - d


def texte_docx(f):
    x = zipfile.ZipFile(f).read("word/document.xml").decode()
    import xml.dom.minidom; xml.dom.minidom.parseString(x)
    import html
    return html.unescape("".join(m[1] or " " for m in re.finditer(r"<w:t(?: [^>]*)?>([^<]*)</w:t>|</w:p>|<w:br/>", x)))


plat = lambda t: " ".join(t.replace("\xa0", " ").replace("\u202f", " ").replace("'", "’").split())
texte_pdf = lambda f: plat(lance(B + "pdftotext", f, "-").stdout)
proche = lambda vrai, lu: difflib.SequenceMatcher(None, plat(vrai), plat(lu), autojunk=False).ratio()
VRAI = " ".join(PARA)

numerique, tableau = fabriquer("numerique", corps), fabriquer("tableau", corps + table)
e, s = convertir(numerique); t = texte_docx(e["fini"]["sortie"])
verifier("PDF numérique -> Word : texte exact", e["fini"]["exactes"] == 1 and all(plat(p) in plat(t) for p in PARA), f"{s:.1f} s")
e, s = convertir(tableau); t = texte_docx(e["fini"]["sortie"]); x = zipfile.ZipFile(e["fini"]["sortie"]).read("word/document.xml").decode()
verifier("Tableau : vraies cellules Word", "<w:tbl>" in x and all(plat(c) in plat(t) for l in TAB for c in l), f"{s:.1f} s")
verifier("Tableau : texte autour exact", all(plat(p) in plat(t) for p in PARA), f"{proche(VRAI, t[:len(VRAI) + 40]):.3f}")
e, s = convertir(tableau, "--format", "md"); m = Path(e["fini"]["sortie"]).read_text()
verifier("Markdown : titre et tableau", re.search(r"^#+ ", m, re.M) and m.count("|") > 12 and all(plat(c) in plat(m) for l in TAB for c in l), f"{s:.1f} s")
e, s = convertir(numerique, "--format", "txt"); m = Path(e["fini"]["sortie"]).read_text()
verifier("Texte : exact", all(plat(p) in plat(m) for p in PARA), f"{s:.1f} s")
scan = scanner(tableau, "scan"); photo = scanner(numerique, "photo", 0, "jpg")
e, s = convertir(scan, "--format", "pdf"); f = e["fini"]["sortie"]; t = texte_pdf(f)
verifier("Scan penché -> PDF cherchable", proche(VRAI, t[:len(VRAI) + 20]) > 0.95 and "12 480,75" in t, f"{proche(VRAI, t[:len(VRAI) + 20]):.3f} {s:.1f} s")
verifier("PDF cherchable : tableau trouvé", all(plat(l[0]) in t for l in TAB))
for angle in (1.4, -2):
    e, s = convertir(scanner(tableau, f"penche{angle}", angle)); x = zipfile.ZipFile(e["fini"]["sortie"]).read("word/document.xml").decode()
    c = [int(v) / 2 for v in re.findall(r'<w:sz w:val="(\d+)"', x.split("<w:tbl>")[1].split("</w:tbl>")[0])]; a = [int(v) / 2 for v in re.findall(r'<w:sz w:val="(\d+)"', x.split("<w:tbl>")[0])]
    verifier(f"Scan penché de {angle}° : taille du texte du tableau", all(abs(v - 12) <= 1 for v in c), f"tableau {sorted(set(c))}, texte {sorted(set(a))} {s:.1f} s")
sans = fabriquer("sans", corps + table.replace("border='1'", "border='0'"))
e, s = convertir(scanner(sans, "sansbords", 1)); x = zipfile.ZipFile(e["fini"]["sortie"]).read("word/document.xml").decode()
c = [int(v) / 2 for v in re.findall(r'<w:sz w:val="(\d+)"', x)]
verifier("Tableau sans bords : aucun texte géant", max(c) <= 25 and abs(sorted(c)[len(c) // 2] - 12) <= 1, f"{sorted(set(c))} {s:.1f} s")
e, s = convertir(photo); t = texte_docx(e["fini"]["sortie"])
verifier("Photo -> Word", proche(VRAI, t) > 0.95, f"{proche(VRAI, t):.3f} {s:.1f} s")
lance(B + "pdfunite", numerique, f, T / "mixte.pdf")
e, s = convertir(T / "mixte.pdf", "--format", "pdf"); g = e["fini"]["sortie"]
verifier("Mixte -> page numérique gardée intacte", e["fini"]["exactes"] == 1 and "2" in lance(B + "pdfinfo", g).stdout.split("Pages:")[1][:12] and PARA[0] in texte_pdf(g), f"{s:.1f} s")
sys.path.insert(0, str(ICI / "moteur")); import texte, decalque
c = texte.lire(B, T / "mixte.pdf")
verifier("Scan déjà passé à l'OCR : couche ignorée", set(c) == {1}, str(set(c)))
verifier("Correction : garde les mots du modèle qui ne ressemblent pas", texte.corriger("le chat 12 480,15 €", [0, 0, 1000, 1000], [(1, 1, w) for w in "le chien 12 480,75 €".split()]) == "le chat 12 480,75 €")
verifier("Tableau piégé nettoyé", "img" not in decalque.tableau_propre('<table><tr><td colspan="2"><img src="http://x/y">a</td></tr></table>') and 'colspan="2"' in decalque.tableau_propre('<table><tr><td colspan="2">a</td></tr></table>'))
(T / "casse.pdf").write_bytes(b"%PDF-1.4 rien")
e, _ = convertir(T / "casse.pdf"); verifier("PDF abîmé : message clair", "illisible" in e["echec"]["message"])
e, _ = convertir(T / "casse.pdf", "--langue", "en-US"); verifier("Message en anglais", "unreadable" in e["echec"]["message"])
e, _ = convertir(numerique, "--pages", "9"); verifier("Page inexistante : message clair", "echec" in e, e.get("echec", {}).get("message", ""))
print(f"\n{ok} réussis, {ko} échoués — {T}")
sys.exit(ko > 0)
