# Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
"""Texte déjà présent dans un PDF : lu tel quel, sans reconnaissance, donc sans faute."""
import difflib, re, subprocess
import xml.etree.ElementTree as ET

SALE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd\ue000-\uf8ff]")
BALISE = re.compile(r"(<[^>]+>|\s+)")


def _sortie(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def images_par_page(poppler, pdf):
    """{page: surface de la plus grande image, en pouces carrés}"""
    r = {}
    for l in _sortie(poppler + "pdfimages", "-list", pdf).splitlines()[2:]:
        c = l.split()
        try:
            r[int(c[0])] = max(r.get(int(c[0]), 0), int(c[3]) / float(c[12]) * int(c[4]) / float(c[13]))
        except (ValueError, IndexError, ZeroDivisionError):
            continue
    return r


def lire(poppler, pdf):
    """{page: {"blocs": [(genre, bbox en millièmes, texte)], "mots": [(x, y, texte)], "image": part couverte}}
    Seulement les pages dont le texte est fiable. Un scan déjà passé dans un autre OCR ne l'est pas."""
    brut = _sortie(poppler + "pdftotext", "-bbox-layout", pdf, "-")
    brut = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "\ufffd", brut)
    try:
        racine = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", brut, count=1))
    except ET.ParseError:
        return {}
    im, r = images_par_page(poppler, pdf), {}
    n = lambda e: e.tag.rsplit("}", 1)[-1]
    for num, p in enumerate((e for e in racine.iter() if n(e) == "page"), 1):
        L, H = float(p.get("width")), float(p.get("height"))
        if L <= 0 or H <= 0:
            continue
        boite = lambda e: [min(max(float(e.get(k)) / d * 1000, 0), 1000) for k, d in (("xMin", L), ("yMin", H), ("xMax", L), ("yMax", H))]
        blocs, mots, tourne = [], [], False
        for b in (e for e in p.iter() if n(e) == "block"):
            lignes = []
            for l in (e for e in b if n(e) == "line"):
                ms = [(boite(m), m.text or "") for m in l if n(m) == "word" and m.text]
                if not ms:
                    continue
                t = " ".join(m[1] for m in ms)
                x1, y1, x2, y2 = boite(l)
                if len(t) > 3 and (y2 - y1) * H > 2 * (x2 - x1) * L:
                    tourne = True                      # texte à la verticale : on laisse faire le modèle
                lignes.append(t)
                mots += [((m[0] + m[2]) / 2, (m[1] + m[3]) / 2, t_) for m, t_ in ms]
            if lignes:
                blocs.append(("text", boite(b), "\n".join(lignes)))
        tout = "".join(b[2] for b in blocs)
        part = im.get(num, 0) * 72 * 72 / (L * H)
        if len(re.sub(r"\s", "", tout)) < 20 or len(SALE.findall(tout)) > 0.01 * len(tout) or part > 0.7:
            continue
        r[num] = {"blocs": blocs, "mots": mots, "image": part, "tourne": tourne}
    return r


def corriger(texte, bbox, mots):
    """Remplace les mots lus par le modèle par ceux du PDF, là où les deux se ressemblent."""
    if not bbox or len(bbox) != 4:
        return texte
    vrais = [t for x, y, t in mots if bbox[0] - 8 <= x <= bbox[2] + 8 and bbox[1] - 8 <= y <= bbox[3] + 8]
    if not vrais:
        return texte
    bouts = BALISE.split(texte)
    ids = [i for i, b in enumerate(bouts) if b and not BALISE.fullmatch(b)]
    lus = [bouts[i] for i in ids]
    for op, a, b, c, d in difflib.SequenceMatcher(None, lus, vrais, autojunk=False).get_opcodes():
        if op != "replace" or b - a != d - c:
            continue
        for k in range(b - a):
            v = vrais[c + k]
            if difflib.SequenceMatcher(None, lus[a + k], v).ratio() >= 0.6:
                bouts[ids[a + k]] = v.replace("&", "&amp;").replace("<", "&lt;")
    return "".join(bouts)


def quadrillage(im):
    """Vrai si la page contient un tableau tracé : le modèle en tirera de vraies cellules."""
    import cv2, numpy as np
    m = (cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) < 200).astype(np.uint8)
    H, L = m.shape
    h = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((1, L // 12), np.uint8))
    v = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((max(H // 60, 25), 1), np.uint8))
    # les aplats de couleur ne sont pas des traits
    plein = cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8)), np.ones((13, 13), np.uint8))
    h[plein > 0] = 0; v[plein > 0] = 0
    g = np.ones((5, 5), np.uint8)
    croix = cv2.dilate(h, g) & cv2.dilate(v, g)
    return cv2.connectedComponents(croix)[0] - 1 >= 6
