"""Extrait le planning d'occupation des couloirs (PDF vectoriel de sportsnivelles.be)
vers le YAML de piscine_couloirs.

    python3 extract_pdf.py Planning_occupation_couloir_09_2026.pdf > piscine_planning.yaml

Lit les rectangles colorés et les libellés directement dans le PDF : bleu sans texte
= scolaires, sinon le texte dans le rectangle donne le nom. Les anomalies
(couleur sans libellé, texte sans fond) sont signalées sur stderr.
"""
import re
import sys
from collections import defaultdict

import pymupdf  # pip install pymupdf

JOURS = ["LUNDI", "MARDI", "MERCREDI", "JEUDI", "VENDREDI", "SAMEDI", "DIMANCHE"]
RE_SLOT = re.compile(r"^(\d{1,2})[hH](\d{2})\s*-\s*(\d{1,2})[hH](\d{2})$")
RE_DEPUIS = re.compile(r"A partir du (\d{1,2}) septembre", re.I)

BLEU = (0.0, 0.44, 0.75)
IGNORER = {(0.0, 0.0, 0.0), (0.85, 0.85, 0.85), (0.44, 0.68, 0.28), (1.0, 1.0, 1.0)}
# Nom par défaut quand le rectangle ne contient pas de texte
DEFAUT = {BLEU: "Scolaires"}


def norm_nom(t):
    t = re.sub(r"\s+", " ", t).strip()
    t = RE_DEPUIS.sub("", t).replace("()", "").strip(" ()")
    low = t.lower()
    if low.startswith("ecole de natation"):
        return "École de natation"
    if low.startswith("aquani"):
        return "Aquani (nage avec palmes)"
    if low in ("aquagym", "aquabike"):
        return t.capitalize()
    if low.startswith("enn") and "synchro" in low:
        return "ENN Synchro"
    return t


def lignes(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = " ".join(s["text"] for s in l["spans"]).strip()
            if t:
                out.append((t, pymupdf.Rect(l["bbox"])))
    return out


def remplissages(page):
    out = []
    for d in page.get_drawings():
        f = d.get("fill")
        if not f:
            continue
        c = tuple(round(v, 2) for v in f)
        if c in IGNORER:
            continue
        for it in d["items"]:
            if it[0] == "re":
                out.append((c, pymupdf.Rect(it[1])))
            elif it[0] == "qu":
                out.append((c, it[1].rect))
    return out


def extraire(chemin):
    doc = pymupdf.open(chemin)
    jours = defaultdict(list)  # jour -> [(debut, fin, [reservations])]
    alertes = []
    for page in doc:
        L = lignes(page)
        F = remplissages(page)
        entetes = [(t.split()[0], r) for t, r in L if t.split()[0] in JOURS and "Occupation" in t]
        mots = [(t, r) for t, r in L]
        milieu = page.rect.width / 2
        for t, lab in L:
            m = RE_SLOT.match(t)
            if not m:
                continue
            debut = f"{int(m[1]):02d}:{m[2]}"
            fin = f"{int(m[3]):02d}:{m[4]}"
            moitie = lab.x0 < milieu
            cands = [(n, r) for n, r in entetes if (r.x0 < milieu) == moitie and r.y1 < lab.y0]
            jour = max(cands, key=lambda e: e[1].y0)[0]

            # En-tête Z1..Z10 juste au-dessus de la grille
            zs = [(t2, r) for t2, r in mots if re.fullmatch(r"Z\d+", t2)
                  and lab.x1 - 5 < r.x0 < lab.x1 + 200 and lab.y0 - 30 < r.y1 < lab.y0]
            ymax = max(r.y1 for _, r in zs)
            zs = sorted([(t2, r) for t2, r in zs if abs(r.y1 - ymax) < 2], key=lambda e: e[1].x0)
            assert [z for z, _ in zs] == [f"Z{i}" for i in range(1, 11)], (jour, t, [z for z, _ in zs])
            zx = [(r.x0 + r.x1) / 2 for _, r in zs]
            pas = zx[1] - zx[0]
            x0, x1 = zx[0] - pas / 2, zx[-1] + pas / 2

            # Libellés C1..C6 à droite, sous l'en-tête
            cs = [(t2, r) for t2, r in mots if re.fullmatch(r"C\d", t2)
                  and x1 < r.x0 < x1 + 25 and ymax - 4 < r.y0 < ymax + 45]
            cs = sorted(cs, key=lambda e: e[1].y0)[:6]
            assert [c for c, _ in cs] == [f"C{i}" for i in range(1, 7)], (jour, t, [c for c, _ in cs])
            cy = [(r.y0 + r.y1) / 2 for _, r in cs]
            h = cy[1] - cy[0]
            y0, y1 = cy[0] - h / 2, cy[-1] + h / 2
            grille = pymupdf.Rect(x0, y0, x1, y1)

            cellules = defaultdict(set)  # nom -> {(couloir, zone)}
            depuis = {}
            for coul, r in F:
                centre = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
                if not grille.contains(centre):
                    continue
                zones = [i for i, x in enumerate(zx, 1) if r.x0 - 0.5 < x < r.x1 + 0.5]
                rangs = [i for i, y in enumerate(cy, 1) if r.y0 - 0.5 < y < r.y1 + 0.5]
                if not zones or not rangs:
                    continue
                textes = [t2 for t2, rt in mots if r.contains(pymupdf.Point((rt.x0 + rt.x1) / 2, (rt.y0 + rt.y1) / 2))
                          and not re.fullmatch(r"(Z\d+|C\d|Public)", t2)]
                nom = None
                if textes:
                    nom = norm_nom(textes[0])
                    md = RE_DEPUIS.search(textes[0])
                    if md:
                        depuis[nom] = f"2026-09-{int(md[1]):02d}"
                cellules[(coul, nom)] |= {(c, z) for c in rangs for z in zones}

            # Rectangles sans texte : reprendre le nom d'un rectangle de même couleur de la grille
            final = defaultdict(set)
            for (coul, nom), cells in cellules.items():
                if nom is None:
                    noms = {n for (c2, n) in cellules if c2 == coul and n}
                    if len(noms) == 1:
                        nom = noms.pop()
                    elif coul in DEFAUT:
                        nom = DEFAUT[coul]
                    else:
                        # même couleur sans texte : la ligne la plus proche
                        nom = f"?{coul}"
                        alertes.append(f"{jour} {debut}-{fin} : couleur {coul} sans libellé")
                final[nom] |= cells

            # Texte dans la grille non couvert par un rectangle coloré
            for t2, rt in mots:
                c = pymupdf.Point((rt.x0 + rt.x1) / 2, (rt.y0 + rt.y1) / 2)
                if grille.contains(c) and not re.fullmatch(r"(Z\d+|C\d|Public)", t2):
                    if not any(r.contains(c) for _, r in F):
                        alertes.append(f"{jour} {debut}-{fin} : texte sans fond « {t2} »")

            resas = []
            for nom, cells in final.items():
                par_couloir = defaultdict(set)
                for c, z in cells:
                    par_couloir[c].add(z)
                # regrouper les couloirs ayant le même jeu de zones
                groupes = defaultdict(list)
                for c, zset in sorted(par_couloir.items()):
                    groupes[frozenset(zset)].append(c)
                for zset, couls in groupes.items():
                    resas.append({
                        "nom": nom,
                        "couloirs": couls,
                        "zones": sorted(zset),
                        "depuis": depuis.get(nom),
                    })
            jours[jour].append((debut, fin, resas))
    return jours, alertes


def fusionner(slots):
    """Fusionne les créneaux consécutifs ayant exactement la même réservation."""
    items = []
    for debut, fin, resas in sorted(slots):
        for r in resas:
            items.append(dict(r, debut=debut, fin=fin))
    items.sort(key=lambda r: (r["nom"], r["couloirs"], r["zones"], r["debut"]))
    out = []
    for r in items:
        p = out[-1] if out else None
        if p and (p["nom"], p["couloirs"], p["zones"], p["depuis"]) == (r["nom"], r["couloirs"], r["zones"], r["depuis"]) and p["fin"] == r["debut"]:
            p["fin"] = r["fin"]
        else:
            out.append(dict(r))
    out.sort(key=lambda r: (r["debut"], r["nom"], r["couloirs"]))
    return out


def yaml_resa(r):
    parts = [f"nom: {r['nom']}", f'debut: "{r["debut"]}"', f'fin: "{r["fin"]}"']
    if r["couloirs"] != list(range(1, 7)):
        parts.append("couloirs: [" + ", ".join(f"C{c}" for c in r["couloirs"]) + "]")
    if r["zones"] != list(range(1, 11)):
        parts.append("zones: [" + ", ".join(f"Z{z}" for z in r["zones"]) + "]")
    if r["depuis"]:
        parts.append(f"depuis: {r['depuis']}")
    return "      - {" + ", ".join(parts) + "}"


def main():
    jours, alertes = extraire(sys.argv[1])
    out = [
        f"# Généré par extract_pdf.py depuis {sys.argv[1].rsplit('/', 1)[-1]}",
        "# Les zones « Public » ne sont pas des réservations et ne sont pas listées.",
        "couloirs: [C1, C2, C3, C4, C5, C6]",
        "zones: [Z1, Z2, Z3, Z4, Z5, Z6, Z7, Z8, Z9, Z10]",
        "",
        "fermetures: []   # jours fériés, ex. [2026-12-25, 2027-01-01]",
        "derniere_entree_minutes: 45   # accès au bassin interdit X min avant fermeture",
        "",
        "jours:",
    ]
    for j in JOURS:
        slots = sorted(jours.get(j, []))
        if not slots:
            continue
        ouv, ferm = slots[0][0], max(s[1] for s in slots)
        trous = [(a[1], b[0]) for a, b in zip(slots, slots[1:]) if a[1] < b[0]]
        chev = [(a[0], a[1], b[0]) for a, b in zip(slots, slots[1:]) if a[1] > b[0]]
        out.append(f"  {j.lower()}:")
        out.append(f'    ouverture: ["{ouv}", "{ferm}"]')
        if j == "JEUDI":
            out.append('    # ouverture_abonnes: "07:00"   # à vérifier sur le site (créneau abonnés)')
        out.append("    # créneaux du PDF : " + ", ".join(f"{a}-{b}" for a, b, _ in slots))
        if trous:
            out.append("    # trous entre créneaux (considérés libres) : " + ", ".join(f"{a}-{b}" for a, b in trous))
        resas = fusionner(slots)
        if resas:
            out.append("    reservations:")
            out += [yaml_resa(r) for r in resas]
        else:
            out.append("    reservations: []")
        for c in chev:
            alertes.append(f"{j} : chevauchement {c}")
    print("\n".join(out))
    for a in alertes:
        print("ALERTE", a, file=sys.stderr)


if __name__ == "__main__":
    main()
