# Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
"""PDF cherchable : l'image de la page, avec le texte lu posé dessus de façon invisible."""
import html, re
import cv2
import identique


def _lignes(im, blocs):
    """[(x1, y1, x2, y2, texte)] en pixels"""
    r = []
    for genre, b, texte in blocs:
        if not texte or not b or len(b) != 4:
            continue
        x1, y1, x2, y2 = identique.zone(im, b)
        if x2 - x1 < 4 or y2 - y1 < 4:
            continue
        if texte.startswith("<table"):
            t = identique.Tableau(); t.feed(texte)
            rangs = [q for q in t.l if q]
            nc = max((sum(c[0] for c in q) for q in rangs), default=0)
            if not nc:
                continue
            z = im[y1:y2, x1:x2]
            fond, m = identique.encre(z)
            vx = identique.positions(m, 1, nc, z, fond) or [int((x2 - x1) * i / nc) for i in range(nc + 1)]
            vy = identique.positions(m, 0, len(rangs), z, fond) or [int((y2 - y1) * i / len(rangs)) for i in range(len(rangs) + 1)]
            occupe = set()
            for i, q in enumerate(rangs):
                j = 0
                for cs, rs, tx in q:
                    while (i, j) in occupe:
                        j += 1
                    occupe |= {(a, k) for a in range(i, i + rs) for k in range(j, j + cs)}
                    if tx.strip() and j < nc:
                        r.append((x1 + vx[j] + 4, y1 + vy[i] + 4, x1 + vx[min(j + cs, nc)] - 4, y1 + vy[i + 1] - 4, " ".join(tx.split())))
                    j += cs
            continue
        texte = html.unescape(re.sub(r"</?(b|i|u|sub|sup|strong|em)>", "", texte))
        _, m = identique.encre(im[y1:y2, x1:x2])
        ls = identique.lignes(identique.sans_traits(m))
        if ls:
            morceaux = identique.couper(texte, identique.POLICES[0][2], [l[3] - l[2] for l in ls])
        if not ls or len(morceaux) != len(ls):
            morceaux = [t for t in texte.split("\n") if t.strip()]
            h = (y2 - y1) / max(len(morceaux), 1)
            ls = [(int(i * h), int((i + 1) * h), 0, x2 - x1) for i in range(len(morceaux))]
        r += [(x1 + l[2], y1 + l[0], x1 + l[3], y1 + l[1], t) for l, t in zip(ls, morceaux) if t.strip()]
    return r


def ecrire(im, blocs, ppp, sortie):
    """Une page : im (BGR), blocs [(genre, bbox, texte)], ppp = pixels par pouce."""
    H, L = im.shape[:2]
    k = 72 / ppp
    vus, corps = set(), []
    for x1, y1, x2, y2, t in _lignes(im, blocs):
        t = "".join(c for c in t if 32 <= ord(c) <= 0xFFFF and not 0xD800 <= ord(c) <= 0xDFFF)
        if not t or x2 <= x1:
            continue
        vus |= set(t)
        corps_pt = max((y2 - y1) * k, 1)
        etire = (x2 - x1) * k / (len(t) * 0.5 * corps_pt) * 100
        corps.append(f"/F {corps_pt:.2f} Tf {etire:.2f} Tz 1 0 0 1 {x1 * k:.2f} {(H - y2) * k + 0.2 * corps_pt:.2f} Tm <{t.encode('utf-16-be').hex()}> Tj")
    flux = f"q {L * k:.2f} 0 0 {H * k:.2f} 0 0 cm /I Do Q\nBT 3 Tr\n" + "\n".join(corps) + "\nET"
    car = sorted(vus)
    cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /U def /CMapType 2 def\n"
            "1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
            + "".join(f"{len(car[i:i + 100])} beginbfchar\n" + "".join(f"<{ord(c):04X}> <{ord(c):04X}>\n" for c in car[i:i + 100]) + "endbfchar\n" for i in range(0, len(car), 100))
            + "endcmap CMapName currentdict /CMap defineresource pop end end")
    jpg = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()
    st = lambda d, o: f"<< {d} /Length {len(o)} >>\nstream\n".encode() + o + b"\nendstream"
    objets = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {L * k:.2f} {H * k:.2f}] /Contents 4 0 R /Resources << /XObject << /I 5 0 R >> /Font << /F 6 0 R >> >> >>".encode(),
        st("", flux.encode()),
        st(f"/Type /XObject /Subtype /Image /Width {L} /Height {H} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode", jpg),
        b"<< /Type /Font /Subtype /Type0 /BaseFont /Helvetica /Encoding /Identity-H /DescendantFonts [7 0 R] /ToUnicode 8 0 R >>",
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Helvetica /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /DW 500 /FontDescriptor 9 0 R >>",
        st("", cmap.encode()),
        b"<< /Type /FontDescriptor /FontName /Helvetica /Flags 4 /FontBBox [0 -200 1000 900] /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 >>",
    ]
    f, places = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n"), []
    for i, o in enumerate(objets, 1):
        places.append(len(f)); f += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    x = len(f)
    f += f"xref\n0 {len(objets) + 1}\n0000000000 65535 f \n".encode() + "".join(f"{p:010d} 00000 n \n" for p in places).encode()
    f += f"trailer << /Size {len(objets) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
    sortie.write_bytes(f)
