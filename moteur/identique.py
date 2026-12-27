# Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
"""Word d'apparence identique : images, traits et tableaux à leur place, texte modifiable au même endroit."""
import html, re, zipfile
from pathlib import Path
from html.parser import HTMLParser
import cv2
import numpy as np
from PIL import ImageFont

F = "/System/Library/Fonts/Supplemental/"
W = "/Applications/Microsoft Word.app/Contents/Resources/DFonts/"
POLICES = [(n, g, ImageFont.truetype(f, 100)) for n, g, f in (
    ("Arial", False, F + "Arial.ttf"), ("Arial", True, F + "Arial Bold.ttf"),
    ("Times New Roman", False, F + "Times New Roman.ttf"), ("Times New Roman", True, F + "Times New Roman Bold.ttf"),
    ("Courier New", False, F + "Courier New.ttf"), ("Verdana", False, F + "Verdana.ttf"), ("Georgia", False, F + "Georgia.ttf"),
    ("Calibri", False, W + "Calibri.ttf"), ("Calibri", True, W + "Calibrib.ttf")) if Path(f).exists()]
SANS_TEXTE = {"image", "figure", "chart", "seal", "photo", "formula", "equation"}   # restent dans l'image
EMU = 914400


def redresser(im):
    """Corrige une légère inclinaison (±3°)."""
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    k = 900 / max(g.shape)
    p = cv2.resize(g, None, fx=min(k, 1), fy=min(k, 1), interpolation=cv2.INTER_AREA)
    p = 255 - p
    p[p < 60] = 0
    h, l = p.shape

    def note(a):
        r = cv2.warpAffine(p, cv2.getRotationMatrix2D((l / 2, h / 2), a, 1), (l, h))
        return float((np.diff(r.sum(1, dtype=np.float64)) ** 2).sum())
    angle = max(np.arange(-3, 3.01, 0.5), key=note)
    angle = max(np.arange(angle - 0.4, angle + 0.41, 0.1), key=note)
    if abs(angle) < 0.15 or note(angle) < 1.1 * note(0):
        return im
    H, L = g.shape
    return cv2.warpAffine(im, cv2.getRotationMatrix2D((L / 2, H / 2), angle, 1), (L, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def blanchir(im):
    """Papier clair : le ramène à un blanc franc. Les fonds colorés sont laissés tels quels."""
    fond, _ = encre(im[::4, ::4])
    if fond.min() < 170 or fond.max() - fond.min() > 32:
        return im, False
    # éclairage inégal (photo, reliure) : on ne corrige que si les bords du papier diffèrent vraiment
    p = cv2.resize(im, (60, 84), interpolation=cv2.INTER_AREA)
    papier = np.abs(p.astype(np.int16) - fond.astype(np.int16)).max(2) < 60
    if papier.mean() > 0.5 and np.ptp(np.percentile(p[papier].mean(1), (5, 95))) > 12:
        poids = cv2.GaussianBlur(papier.astype(np.float32), (0, 0), 6)
        local = cv2.GaussianBlur(p.astype(np.float32) * papier[..., None], (0, 0), 6) / np.maximum(poids, 0.02)[..., None]
        local[poids < 0.05] = fond
        im = np.clip(im / cv2.resize(local, im.shape[1::-1], interpolation=cv2.INTER_CUBIC) * fond, 0, 255).astype(np.uint8)
    im = np.clip(im.astype(np.float32) * (255 / fond), 0, 255).astype(np.uint8)
    im[im.min(2) > 238] = 255
    return im, True


def morceaux(im):
    """Ce qui reste une fois le texte retiré : photos, logos, traits. [(x1, y1, x2, y2)]"""
    m = (255 - im.min(2) > 22).astype(np.uint8)
    colle = cv2.dilate(m, np.ones((21, 21), np.uint8))
    n, etiq, st, _ = cv2.connectedComponentsWithStats(colle)
    r = []
    for i in range(1, n):
        x, y, l, h, _ = st[i]
        s = (m[y:y + h, x:x + l] > 0) & (etiq[y:y + h, x:x + l] == i)
        if s.sum() < 40:                       # poussière du scanner
            continue
        ys, xs = np.flatnonzero(s.any(1)), np.flatnonzero(s.any(0))
        r.append([x + xs[0], y + ys[0], x + xs[-1] + 1, y + ys[-1] + 1])
    change = True
    while change:                              # réunit les morceaux qui se chevauchent
        change = False
        for i in range(len(r)):
            for j in range(i + 1, len(r)):
                a, b = r[i], r[j]
                if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                    r[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del r[j]; change = True
                    break
            if change:
                break
    return r


def zone(im, boite, marge=0):
    H, L = im.shape[:2]
    x1, y1, x2, y2 = (int(boite[0] * L / 1000) - marge, int(boite[1] * H / 1000) - marge,
                      int(boite[2] * L / 1000) + marge, int(boite[3] * H / 1000) + marge)
    return max(x1, 0), max(y1, 0), min(x2, L), min(y2, H)


def encre(z):
    """Couleur du fond et masque de ce qui n'est pas le fond."""
    v = cv2.GaussianBlur(z, (3, 3), 0).reshape(-1, 3)
    q = (v // 16).astype(np.int32)
    n = np.bincount(q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2])
    fond, score = None, -1
    for c in np.argsort(n)[-6:]:               # le grain étale une même teinte sur plusieurs cases
        if n[c]:
            t = np.array([c // 256, c // 16 % 16, c % 16]) * 16 + 8
            pres = np.abs(v.astype(np.int16) - t).max(1) < 32
            if pres.sum() > score:
                fond, score = np.median(v[pres], axis=0), pres.sum()
    ecart = np.abs(z.astype(np.int16) - fond.astype(np.int16)).max(2)
    return fond, ecart > max(40, 0.35 * float(ecart.max()))


def sans_traits(m):
    """Retire du masque les longs traits (soulignés, cadres), à conserver dans le fond."""
    u = m.astype(np.uint8)
    h, l = u.shape
    n, etiq, st, _ = cv2.connectedComponentsWithStats(u, connectivity=8)
    garde = np.ones(n, bool)
    for i in range(1, n):
        w, hh = st[i, 2], st[i, 3]
        if (w > 0.5 * l and hh < 0.15 * w and w > 12 * hh) or (hh > 0.9 * h and w * 12 < hh) or (w > 0.95 * l and hh > 0.95 * h):
            garde[i] = False
    garde[0] = False
    return garde[etiq]


def lignes(m):
    """Bandes horizontales de texte : [(haut, bas, gauche, droite)]."""
    plein = m.sum(1) > 0
    bords = np.flatnonzero(np.diff(np.r_[0, plein.astype(np.int8), 0]))
    b = [list(x) for x in zip(bords[::2], bords[1::2])]
    if not b:
        return []
    ref = np.percentile([y2 - y1 for y1, y2 in b], 75)
    r = [b[0]]
    for y1, y2 in b[1:]:                      # recolle accents, points et jambages
        if (min(y2 - y1, r[-1][1] - r[-1][0]) < 0.45 * ref) and y1 - r[-1][1] < 0.35 * ref:
            r[-1][1] = y2
        else:
            r.append([y1, y2])
    sortie = []
    for y1, y2 in r:
        x = np.flatnonzero(m[y1:y2].any(0))
        if y2 - y1 >= 0.3 * ref and len(x):
            sortie.append((y1, y2, x[0], x[-1] + 1))
    return sortie


def couper(texte, f, larg):
    """Répartit les mots sur les lignes d'après la largeur occupée par chacune."""
    mots = texte.split()
    if len(larg) == 1 or len(mots) < len(larg):
        return [" ".join(mots)]
    total = f.getlength(" ".join(mots))
    cible = np.cumsum(larg) / sum(larg) * total
    r, k, cumul = [[] for _ in larg], 0, 0.0
    for i, w in enumerate(mots):
        l = f.getlength(w + " ")
        while k < len(larg) - 1 and cumul + l / 2 > cible[k] and r[k]:
            k += 1
        r[k].append(w); cumul += l
    return [" ".join(x) for x in r if x]


def style(texte, z, m, ls, familles=None):
    """Police, graisse, corps (en pixels) et découpage en lignes les plus proches de l'original."""
    plat = " ".join(texte.split())
    haut = float(np.median([l[1] - l[0] for l in ls]))
    e = np.abs(z.astype(np.float32) - np.median(z[~m], axis=0) if (~m).any() else z.astype(np.float32)).max(2)
    e = np.clip(e / max(np.percentile(e[m], 80), 1), 0, 1)
    larg = [l[3] - l[2] for l in ls]
    best = None
    for nom, gras, f in POLICES:
        lt = couper(plat, f, larg)
        corps = float(np.median([w / max(f.getlength(t) / 100, 0.1) for t, w in zip(lt, larg)]))
        note, nb = 0.0, 0
        for t, (y1, y2, x1, x2) in list(zip(lt, ls))[:3]:
            bb = f.getbbox(t)
            g = f.getmask(t)
            att = np.asarray(g, dtype=np.float32).reshape(g.size[1], g.size[0]) / 255
            vu = e[y1:y2, x1:x2]
            if att.size == 0 or vu.size == 0:
                continue
            H, L = 32, min(max(int(32 * (x2 - x1) / max(y2 - y1, 1)), 8), 1600)
            A, V = (cv2.GaussianBlur(cv2.resize(i, (L, H), interpolation=cv2.INTER_AREA), (0, 0), 1.2) for i in (att, vu))
            c = float(np.corrcoef(A.ravel(), V.ravel())[0, 1])
            dh = abs(np.log((bb[3] - bb[1]) / 100 * corps / (y2 - y1)))
            di = abs(np.log(max(A.mean(), 1e-3) / max(V.mean(), 1e-3)))
            note += (1 - (c if c == c else 0)) + 1.5 * dh + 0.7 * di; nb += 1
        note = note / nb if nb else 9
        if familles and nom != max(familles, key=familles.get):
            note += 0.3 if len(plat) < 12 else 0.08 if len(plat) < 30 else 0
        if best is None or note < best[0]:
            best = (note, nom, gras, corps, lt)
    _, nom, gras, corps, lt = best
    borne = haut / 0.75                       # garde-fou si les lignes sont mal séparées
    return nom, gras, float(np.clip(corps, 0.5 * borne, 1.6 * borne)), lt


def largeur(nom, gras, corps, lt):
    """Largeur de boîte qui redonne les mêmes retours à la ligne que l'original."""
    f = next(f for n, g, f in POLICES if (n, g) == (nom, gras))
    k = corps / 100
    mini = max(f.getlength(t) for t in lt) * k
    maxi = min([f.getlength(a + " " + b.split()[0]) * k for a, b in zip(lt, lt[1:])], default=mini + corps)
    return mini + max(min((maxi - mini) / 2, 0.5 * corps), 0.01 * mini)


def alignement(ls, l):
    if len(ls) < 2:
        g, d = ls[0][2], l - ls[0][3]
        return "left"
    g = np.std([x[2] for x in ls]); d = np.std([x[3] for x in ls]); c = np.std([(x[2] + x[3]) / 2 for x in ls])
    if c < 0.02 * l and g > 0.03 * l:
        return "center"
    if d < 0.01 * l and g > 0.05 * l:
        return "right"
    return "left"


def effacer(im, x1, y1, m, fond):
    """Retire le texte (halo compris) en prolongeant le fond autour."""
    z = im[y1:y1 + m.shape[0], x1:x1 + m.shape[1]]
    ecart = np.abs(z.astype(np.int16) - fond.astype(np.int16)).max(2)
    pres = cv2.dilate(m.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    e = cv2.dilate((pres & (ecart > max(14, 0.1 * ecart[m].max()))).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    e |= cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    lisse = cv2.medianBlur(z, 5).astype(np.int16)
    if e.all() or (np.abs(lisse - fond.astype(np.int16)).max(2)[~e] > 25).mean() < 0.08:
        z[e] = fond                            # fond uni
    else:
        z[:] = cv2.inpaint(z.copy(), e.astype(np.uint8), 5, cv2.INPAINT_TELEA)


def puce(m, ls):
    """Puce en début de première ligne : (début de la puce, début du texte), sinon None."""
    y1, y2, x1, x2 = ls[0]
    c = np.r_[0, m[y1:y2, x1:x2].any(0).astype(np.int8), 0]
    b = np.flatnonzero(np.diff(c))
    if len(b) < 4:
        return None
    h, l, vide = y2 - y1, b[1] - b[0], b[2] - b[1]
    trace = np.flatnonzero(m[y1:y2, x1 + b[0]:x1 + b[1]].any(1))
    if l < 0.6 * h and np.ptp(trace) + 1 < 0.6 * h and vide > 0.45 * h:
        return x1 + b[0], x1 + b[2]
    return None


class Tableau(HTMLParser):
    def __init__(s):
        super().__init__(); s.l = []; s.c = None

    def handle_starttag(s, t, a):
        a = dict(a)
        if t == "tr":
            s.l.append([])
        elif t in ("td", "th"):
            if not s.l:
                s.l.append([])
            s.c = [max(int(a.get("colspan") or 1), 1), max(int(a.get("rowspan") or 1), 1), ""]
            s.l[-1].append(s.c)
        elif t == "br" and s.c:
            s.c[2] += "\n"

    def handle_endtag(s, t):
        if t in ("td", "th"):
            s.c = None

    def handle_data(s, d):
        if s.c:
            s.c[2] += d


def positions(m, axe, attendu, z=None, fond=None):
    """Positions des traits d'un tableau, si on en trouve le nombre attendu."""
    if z is not None:                          # second essai : traits pâles ou hachés d'un scan, moyennés dans leur longueur
        c = positions(m, axe, attendu)
        if c:
            return c
        e = np.abs(z.astype(np.float32) - np.asarray(fond, np.float32)).max(2)
        n = 25
        e = cv2.blur(cv2.dilate(e, np.ones((1, 3) if axe == 1 else (3, 1), np.uint8)), (1, n) if axe == 1 else (n, 1))
        for seuil in (45, 30, 20):
            c = positions(e > seuil, axe, attendu)
            if c:
                return c
        return None
    u = m.astype(np.uint8)
    n = u.shape[1 - axe]
    noyau = np.ones((max(n // 3, 5), 1) if axe == 1 else (1, max(n // 3, 5)), np.uint8)
    p = cv2.dilate(cv2.morphologyEx(u, cv2.MORPH_OPEN, noyau), np.ones((3, 3), np.uint8)).sum(1 - axe) > 0.5 * n
    b = np.flatnonzero(np.diff(np.r_[0, p.astype(np.int8), 0]))
    c = [(a + z) // 2 for a, z in zip(b[::2], b[1::2])]
    return c if len(c) == attendu + 1 else None


x = lambda t: html.escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t), quote=True)
hexa = lambda c: "%02X%02X%02X" % tuple(int(v) for v in c[::-1])


def suite(texte, nom, gras, pt, coul):
    demi = max(int(round(pt * 2)), 8)
    p = f'<w:rPr><w:rFonts w:ascii="{nom}" w:hAnsi="{nom}" w:cs="{nom}"/>{"<w:b/>" if gras else ""}<w:color w:val="{coul}"/><w:sz w:val="{demi}"/><w:szCs w:val="{demi}"/></w:rPr>'
    return "".join(f'<w:r>{p}{"<w:br/>" if i else ""}<w:t xml:space="preserve">{x(t).replace(chr(9), '</w:t><w:tab/><w:t xml:space="preserve">')}</w:t></w:r>' for i, t in enumerate(texte.split("\n")))


def boite(i, x_, y_, l, h, contenu):
    X, Y, L, H = (int(v * EMU) for v in (x_, y_, max(l, 0.1), max(h, 0.1)))
    return (f'<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{1000 + i}" behindDoc="0" locked="1" layoutInCell="1" allowOverlap="1">'
            f'<wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="page"><wp:posOffset>{X}</wp:posOffset></wp:positionH><wp:positionV relativeFrom="page"><wp:posOffset>{Y}</wp:posOffset></wp:positionV>'
            f'<wp:extent cx="{L}" cy="{H}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/><wp:docPr id="{i}" name="Texte {i}"/><wp:cNvGraphicFramePr/>'
            f'<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"><wps:wsp><wps:cNvSpPr txBox="1"/><wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{L}" cy="{H}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/><a:ln><a:noFill/></a:ln></wps:spPr>'
            f'<wps:txbx><w:txbxContent>{contenu}</w:txbxContent></wps:txbx><wps:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="t"><a:noAutofit/></wps:bodyPr></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice></mc:AlternateContent></w:r>')


def image_xml(i, rid, x_, y_, l, h):
    X, Y, L, H = (int(v * EMU) for v in (x_, y_, l, h))
    return (f'<w:r><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="1" behindDoc="1" locked="1" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="page"><wp:posOffset>{X}</wp:posOffset></wp:positionH><wp:positionV relativeFrom="page"><wp:posOffset>{Y}</wp:posOffset></wp:positionV><wp:extent cx="{L}" cy="{H}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
            f'<wp:docPr id="{i}" name="Image {i}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noSelect="1" noMove="1" noResize="1" noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="{i}" name="image {i}"/><pic:cNvPicPr><a:picLocks noSelect="1" noMove="1" noResize="1" noChangeAspect="1"/></pic:cNvPicPr></pic:nvPicPr><pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{L}" cy="{H}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:anchor></w:drawing></w:r>')


def tableau_xml(im, b, texte, ppp):
    t = Tableau(); t.feed(texte)
    rangs = [r for r in t.l if r]
    if not rangs:
        return None
    # grille : (ligne, colonne) -> cellule d'origine
    grille, nl = {}, len(rangs)
    for i, r in enumerate(rangs):
        j = 0
        for cs, rs, tx in r:
            while (i, j) in grille:
                j += 1
            for a in range(i, min(i + rs, nl)):
                for k in range(j, j + cs):
                    grille[a, k] = (i, j, cs, tx.strip())
            j += cs
    nc = 1 + max(k for _, k in grille)
    x1, y1, x2, y2 = zone(im, b, max(im.shape[1] // 120, 6))
    z = im[y1:y2, x1:x2]
    fond, m = encre(z)
    h, l = m.shape
    vx, vy = positions(m, 1, nc, z, fond), positions(m, 0, nl, z, fond)
    trait = "A0A0A0"
    if vx is None:
        poids = [3 + max((len(c[3]) for (a, k), c in grille.items() if k == j and c[2] == 1), default=3) for j in range(nc)]
        vx = [0] + list((np.cumsum(poids) * l / sum(poids)).astype(int))
    elif vy is not None:
        trait = hexa(np.median(z[vy[0], vx[0]:vx[-1]], axis=0))
    grille_vue = vy is not None
    if vy is None:
        vy = [int(h * i / nl) for i in range(nl + 1)]
    # corps : médiane des cellules d'une seule colonne
    tailles, noms, retraits, coul = [], [], [], "000000"
    for (a, k), c in grille.items():
        if (a, k) == c[:2] and c[3]:
            s = z[vy[a] + 5:vy[a + 1] - 5, vx[k] + 5:vx[min(k + c[2], nc)] - 5]
            if grille_vue and s.size:
                f, mm = encre(s); mm = sans_traits(mm); q = lignes(mm)
                if q and mm.sum() > 20:
                    n, g, cp, _ = style(c[3], s, mm, q); tailles.append(cp); noms.append(n); retraits.append(min(v[2] for v in q) + 5); coul = hexa(np.median(s[mm], axis=0))
    if not tailles:                            # sans quadrillage : on mesure la hauteur des lignes de texte
        q = [b - a for a, b, _, _ in lignes(sans_traits(m))]
        if q and len(q) >= nl:
            tailles = [min(float(np.median(q)) / 0.93, 0.6 * h / nl)]
    corps = float(np.median(tailles)) if tailles else 0.5 * h / nl
    corps = min(corps, 0.8 * h / nl)
    nom = max(set(noms), key=noms.count) if noms else "Arial"
    retrait = min(max(min(retraits, default=0), 0.2 * corps), 1.2 * corps)
    tw = lambda px: int(px / ppp * 1440)
    bord = "".join(f'<w:{c} w:val="single" w:sz="6" w:space="0" w:color="{trait}"/>' for c in ("top", "left", "bottom", "right", "insideH", "insideV"))
    s = f'<w:tbl><w:tblPr><w:tblW w:w="{tw(vx[-1] - vx[0])}" w:type="dxa"/><w:tblBorders>{bord}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="{tw(retrait)}" w:type="dxa"/><w:right w:w="{tw(retrait)}" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
    s += "".join(f'<w:gridCol w:w="{tw(vx[j + 1] - vx[j])}"/>' for j in range(nc)) + "</w:tblGrid>"
    for i in range(nl):
        s += f'<w:tr><w:trPr><w:trHeight w:val="{tw(vy[i + 1] - vy[i])}" w:hRule="atLeast"/></w:trPr>'
        j = 0
        while j < nc:
            c = grille.get((i, j)) or (i, j, 1, "")
            n = min(c[2], nc - j)
            suitev = c[0] != i
            rs = any(grille.get((i + 1, j), (None,) * 4)[:2] == c[:2] for _ in [0])
            cel = z[vy[i] + 4:vy[i + 1] - 4, vx[j] + 4:vx[j + n] - 4]
            gras, ali, tein = False, "left", hexa(fond)
            coul_c = coul
            if grille_vue and cel.size:
                f, mm = encre(cel); tein = hexa(f); mm = sans_traits(mm); q = lignes(mm)
                if c[3] and q and mm.sum() > 20:
                    gras = len(c[3]) > 3 and style(c[3], cel, mm, q)[1]; coul_c = hexa(np.median(cel[mm], axis=0))
                    g, d = min(v[2] for v in q), cel.shape[1] - max(v[3] for v in q)
                    if g > 1.5 * corps:
                        ali = "center" if abs(g - d) < 0.35 * max(g, d) else ("right" if d < g / 3 else "left")
            s += (f'<w:tc><w:tcPr><w:tcW w:w="{tw(vx[j + n] - vx[j])}" w:type="dxa"/>{f"<w:gridSpan w:val=%s/>" % chr(34).join(["", str(n), ""]) if n > 1 else ""}'
                  f'{"<w:vMerge/>" if suitev else "<w:vMerge w:val=%srestart%s/>" % (chr(34), chr(34)) if rs else ""}<w:shd w:val="clear" w:color="auto" w:fill="{tein}"/><w:vAlign w:val="center"/></w:tcPr>'
                  f'<w:p><w:pPr><w:spacing w:before="0" w:after="0"/><w:jc w:val="{ali}"/></w:pPr>{"" if suitev else suite(c[3], nom, gras, corps * 72 / ppp, coul_c)}</w:p></w:tc>')
            j += n
        s += "</w:tr>"
    s += '</w:tbl><w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/></w:pPr></w:p>'
    im[max(y1 + vy[0] - 4, 0):y1 + vy[-1] + 5, max(x1 + vx[0] - 4, 0):x1 + vx[-1] + 5] = fond
    return (x1 + vx[0], y1 + vy[0], vx[-1] - vx[0], vy[-1] - vy[0], s)


def page_xml(im, blocs, ppp, num, blanc):
    """im est modifiée : le texte repris dans Word en est effacé. blocs = [(genre, bbox, texte)]."""
    propre = im.copy()
    objets = []
    familles = {}
    # du plus long au plus court : les textes courts, ambigus, suivent la police dominante
    for genre, b, texte in sorted(blocs, key=lambda v: -len(v[2])):
        if not texte or not b or len(b) != 4 or genre in SANS_TEXTE:
            continue
        if texte.startswith("<table"):
            r = tableau_xml(im, b, texte, ppp)
            if r:
                objets.append(r)
            continue
        texte = html.unescape(re.sub(r"</?(b|i|u|sub|sup|strong|em)>", "", texte))
        x1, y1, x2, y2 = zone(propre, b, 6)
        if x2 - x1 < 8 or y2 - y1 < 8:
            continue
        z = propre[y1:y2, x1:x2]
        fond, m = encre(z)
        m = sans_traits(m)
        ls = lignes(m)
        if not ls or m.sum() < 15:
            continue
        pc = puce(m, ls)
        if pc:                                 # les puces seront de vraies puces Word
            tout = m
            m = m.copy(); m[:, :pc[1]] &= False
            ls = [(q[0], q[1], max(q[2], pc[1]), max(q[3], pc[1] + 1)) for q in ls]
        texte = re.sub(r"(?m)^[-•*▪◦]\s+", "", texte)
        if m.sum() < 15:
            continue
        nom, gras, corps, lt = style(texte, z, m, ls, familles)
        familles[nom] = familles.get(nom, 0) + len(texte)
        fonce = z[m]
        coul = hexa(np.median(fonce[np.argsort(np.abs(fonce.astype(int) - fond).sum(1))[len(fonce) // 2:]], axis=0))
        ali = alignement(ls, x2 - x1)
        f = next(f for n, gr, f in POLICES if (n, gr) == (nom, gras))
        base = [q[1] - f.getbbox(t, anchor="ls")[3] / 100 * corps for t, q in zip(lt, ls)]
        pas = (base[-1] - base[0]) / (len(base) - 1) if len(base) > 1 else 1.15 * corps
        pas = max(pas, 0.95 * corps)
        effacer(im, x1, y1, tout if pc else m, fond)
        g, d = min(l[2] for l in ls), max(l[3] for l in ls)
        larg = largeur(nom, gras, corps, lt)
        gx = x1 + g - (larg - (d - g)) / 2 if ali == "center" else x1 + d - larg if ali == "right" else x1 + g
        haut = y1 + base[0] - 0.8 * pas        # interligne « exact » : la ligne de base est à 80 %
        ret, pre = "", ""
        if pc:
            e = int((pc[1] - pc[0]) / ppp * 1440)
            gx, larg = x1 + pc[0], larg + pc[1] - pc[0]
            ret, pre = f'<w:ind w:left="{e}" w:hanging="{e}"/>', "•\t"
        L = "".join(f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="{max(int(pas / ppp * 1440), 20)}" w:lineRule="exact"/>{ret}<w:jc w:val="{ali}"/></w:pPr>{suite(pre + t.strip(), nom, gras, corps * 72 / ppp, coul)}</w:p>'
                    for t in re.split(r"\n+", texte) if t.strip())
        objets.append((gx, haut, larg, pas * len(ls) + 0.3 * corps, L))
    objets.sort(key=lambda o: (round(o[1] / 20), o[0]))
    H, l = im.shape[:2]
    zones = morceaux(im) if blanc else [(0, 0, l, H)]
    s, images = "", []
    for k, (a, b_, c, d) in enumerate(zones, 1):
        images.append(im[b_:d, a:c])
        s += image_xml(num * 1000 + 500 + k, f"rId{num}_{k}", a / ppp, b_ / ppp, (c - a) / ppp, (d - b_) / ppp)
    s += "".join(boite(num * 1000 + i, a / ppp, max(b_, 0) / ppp, c / ppp, d / ppp, t) for i, (a, b_, c, d, t) in enumerate(objets, 1))
    return s, images, l / ppp, H / ppp


NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"')
TETE = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def ecrire(pages, sortie, langue="fr-FR"):
    """pages = [(xml, images, largeur, hauteur)] en pouces"""
    corps, rels = "", ""
    with zipfile.ZipFile(sortie, "x", zipfile.ZIP_DEFLATED) as z:
        for i, (xml, images, l, h) in enumerate(pages, 1):
            sect = f'<w:sectPr><w:type w:val="nextPage"/><w:pgSz w:w="{int(l * 1440)}" w:h="{int(h * 1440)}"/><w:pgMar w:top="360" w:right="360" w:bottom="360" w:left="360" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>'
            fin = i == len(pages)
            corps += f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/>{"" if fin else sect}</w:pPr>{xml}</w:p>' + (sect if fin else "")
            for k, im in enumerate(images, 1):
                z.writestr(f"word/media/image{i}_{k}.jpg", cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes())
                rels += f'<Relationship Id="rId{i}_{k}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image{i}_{k}.jpg"/>'
        z.writestr("word/document.xml", f'{TETE}<w:document {NS}><w:body>{corps}</w:body></w:document>')
        z.writestr("word/styles.xml", f'{TETE}<w:styles {NS}><w:docDefaults><w:rPrDefault><w:rPr><w:lang w:val="{langue}"/></w:rPr></w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>')
        z.writestr("word/settings.xml", f'{TETE}<w:settings {NS}><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>')
        z.writestr("word/_rels/document.xml.rels", f'{TETE}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}<Relationship Id="rStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/><Relationship Id="rReglages" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/></Relationships>')
        z.writestr("_rels/.rels", f'{TETE}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("[Content_Types].xml", f'{TETE}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="jpg" ContentType="image/jpeg"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/></Types>')
