"""Extract the lane occupancy schedule (vector PDF from sportsnivelles.be)
into the nivelles_pool YAML format.

    python3 extract_pdf.py Planning_occupation_couloir_09_2026.pdf > custom_components/nivelles_pool/schedule.yaml

Reads the coloured rectangles and the labels directly from the PDF: blue without
text = schools ("Scolaires"), otherwise the text inside the rectangle gives the
name. Anomalies (colour without label, text without background) are reported on
stderr.

Note: the literal strings and regexes matching French text (day names, labels,
"A partir du ...") are data found in the source PDF and are kept in French.
"""
import argparse
import json
import re
import sys
from collections import defaultdict

import pymupdf  # pip install pymupdf

# Day names as printed in the PDF -> YAML keys
DAYS = {
    "LUNDI": "monday",
    "MARDI": "tuesday",
    "MERCREDI": "wednesday",
    "JEUDI": "thursday",
    "VENDREDI": "friday",
    "SAMEDI": "saturday",
    "DIMANCHE": "sunday",
}
RE_SLOT = re.compile(r"^(\d{1,2})[hH](\d{2})\s*-\s*(\d{1,2})[hH](\d{2})$")
RE_VALID_FROM = re.compile(r"A partir du (\d{1,2}) septembre", re.I)

BLUE = (0.0, 0.44, 0.75)
IGNORED = {(0.0, 0.0, 0.0), (0.85, 0.85, 0.85), (0.44, 0.68, 0.28), (1.0, 1.0, 1.0)}
# Default name when the rectangle contains no text (label as published by the club)
DEFAULT = {BLUE: "Scolaires"}


def normalize_name(t):
    t = re.sub(r"\s+", " ", t).strip()
    t = RE_VALID_FROM.sub("", t).replace("()", "").strip(" ()")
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


def text_lines(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = " ".join(s["text"] for s in l["spans"]).strip()
            if t:
                out.append((t, pymupdf.Rect(l["bbox"])))
    return out


def fills(page):
    out = []
    for d in page.get_drawings():
        f = d.get("fill")
        if not f:
            continue
        c = tuple(round(v, 2) for v in f)
        if c in IGNORED:
            continue
        for it in d["items"]:
            if it[0] == "re":
                out.append((c, pymupdf.Rect(it[1])))
            elif it[0] == "qu":
                out.append((c, it[1].rect))
    return out


def extract(path):
    doc = pymupdf.open(path)
    days = defaultdict(list)  # day -> [(start, end, [reservations])]
    alerts = []
    for page in doc:
        L = text_lines(page)
        F = fills(page)
        headers = [(t.split()[0], r) for t, r in L if t.split()[0] in DAYS and "Occupation" in t]
        words = [(t, r) for t, r in L]
        middle = page.rect.width / 2
        for t, lab in L:
            m = RE_SLOT.match(t)
            if not m:
                continue
            start = f"{int(m[1]):02d}:{m[2]}"
            end = f"{int(m[3]):02d}:{m[4]}"
            half = lab.x0 < middle
            cands = [(n, r) for n, r in headers if (r.x0 < middle) == half and r.y1 < lab.y0]
            day = DAYS[max(cands, key=lambda e: e[1].y0)[0]]

            # Z1..Z10 header just above the grid
            zs = [(t2, r) for t2, r in words if re.fullmatch(r"Z\d+", t2)
                  and lab.x1 - 5 < r.x0 < lab.x1 + 200 and lab.y0 - 30 < r.y1 < lab.y0]
            ymax = max(r.y1 for _, r in zs)
            zs = sorted([(t2, r) for t2, r in zs if abs(r.y1 - ymax) < 2], key=lambda e: e[1].x0)
            assert [z for z, _ in zs] == [f"Z{i}" for i in range(1, 11)], (day, t, [z for z, _ in zs])
            zx = [(r.x0 + r.x1) / 2 for _, r in zs]
            step = zx[1] - zx[0]
            x0, x1 = zx[0] - step / 2, zx[-1] + step / 2

            # C1..C6 labels on the right, below the header
            cs = [(t2, r) for t2, r in words if re.fullmatch(r"C\d", t2)
                  and x1 < r.x0 < x1 + 25 and ymax - 4 < r.y0 < ymax + 45]
            cs = sorted(cs, key=lambda e: e[1].y0)[:6]
            assert [c for c, _ in cs] == [f"C{i}" for i in range(1, 7)], (day, t, [c for c, _ in cs])
            cy = [(r.y0 + r.y1) / 2 for _, r in cs]
            h = cy[1] - cy[0]
            y0, y1 = cy[0] - h / 2, cy[-1] + h / 2
            grid = pymupdf.Rect(x0, y0, x1, y1)

            cells_by_name = defaultdict(set)  # (colour, name) -> {(lane, zone)}
            valid_from = {}
            for color, r in F:
                center = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
                if not grid.contains(center):
                    continue
                zone_idx = [i for i, x in enumerate(zx, 1) if r.x0 - 0.5 < x < r.x1 + 0.5]
                lane_idx = [i for i, y in enumerate(cy, 1) if r.y0 - 0.5 < y < r.y1 + 0.5]
                if not zone_idx or not lane_idx:
                    continue
                texts = [t2 for t2, rt in words if r.contains(pymupdf.Point((rt.x0 + rt.x1) / 2, (rt.y0 + rt.y1) / 2))
                         and not re.fullmatch(r"(Z\d+|C\d|Public)", t2)]
                name = None
                if texts:
                    name = normalize_name(texts[0])
                    md = RE_VALID_FROM.search(texts[0])
                    if md:
                        valid_from[name] = f"2026-09-{int(md[1]):02d}"
                cells_by_name[(color, name)] |= {(c, z) for c in lane_idx for z in zone_idx}

            # Rectangles without text: reuse the name of a same-coloured rectangle of the grid
            merged_cells = defaultdict(set)
            for (color, name), cells in cells_by_name.items():
                if name is None:
                    names = {n for (c2, n) in cells_by_name if c2 == color and n}
                    if len(names) == 1:
                        name = names.pop()
                    elif color in DEFAULT:
                        name = DEFAULT[color]
                    else:
                        # same colour without text: nothing to infer from
                        name = f"?{color}"
                        alerts.append(f"{day} {start}-{end}: colour {color} without label")
                merged_cells[name] |= cells

            # Text inside the grid not covered by a coloured rectangle
            for t2, rt in words:
                c = pymupdf.Point((rt.x0 + rt.x1) / 2, (rt.y0 + rt.y1) / 2)
                if grid.contains(c) and not re.fullmatch(r"(Z\d+|C\d|Public)", t2):
                    if not any(r.contains(c) for _, r in F):
                        alerts.append(f"{day} {start}-{end}: text without background « {t2} »")

            reservations = []
            for name, cells in merged_cells.items():
                zones_by_lane = defaultdict(set)
                for c, z in cells:
                    zones_by_lane[c].add(z)
                # group the lanes that share the same set of zones
                groups = defaultdict(list)
                for c, zset in sorted(zones_by_lane.items()):
                    groups[frozenset(zset)].append(c)
                for zset, lanes in groups.items():
                    reservations.append({
                        "name": name,
                        "lanes": lanes,
                        "zones": sorted(zset),
                        "valid_from": valid_from.get(name),
                    })
            days[day].append((start, end, reservations))
    return days, alerts


def merge(slots):
    """Merge consecutive slots holding exactly the same reservation."""
    items = []
    for start, end, reservations in sorted(slots):
        for r in reservations:
            items.append(dict(r, start=start, end=end))
    items.sort(key=lambda r: (r["name"], r["lanes"], r["zones"], r["start"]))
    out = []
    for r in items:
        p = out[-1] if out else None
        if p and (p["name"], p["lanes"], p["zones"], p["valid_from"]) == (r["name"], r["lanes"], r["zones"], r["valid_from"]) and p["end"] == r["start"]:
            p["end"] = r["end"]
        else:
            out.append(dict(r))
    out.sort(key=lambda r: (r["start"], r["name"], r["lanes"]))
    return out


def yaml_reservation(r):
    parts = [f"name: {r['name']}", f'start: "{r["start"]}"', f'end: "{r["end"]}"']
    if r["lanes"] != list(range(1, 7)):
        parts.append("lanes: [" + ", ".join(f"C{c}" for c in r["lanes"]) + "]")
    if r["zones"] != list(range(1, 11)):
        parts.append("zones: [" + ", ".join(f"Z{z}" for z in r["zones"]) + "]")
    if r["valid_from"]:
        parts.append(f"valid_from: {r['valid_from']}")
    return "      - {" + ", ".join(parts) + "}"


def head(url):
    """HEAD request: (etag, last_modified), None for a missing header."""
    import urllib.request

    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "nivelles_pool-tools"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.headers.get("ETag"), resp.headers.get("Last-Modified")


def source_block(args):
    """YAML `source:` block, or [] without --url."""
    if not args.url:
        return []
    etag, last_modified = args.etag, args.last_modified
    if args.head:
        remote_etag, remote_modified = head(args.url)
        etag, last_modified = etag or remote_etag, last_modified or remote_modified
    out = ["source:", f"  url: {args.url}"]
    if etag:
        out.append("  etag: " + json.dumps(etag))
    if last_modified:
        out.append("  last_modified: " + json.dumps(last_modified))
    return out + [""]


def main():
    parser = argparse.ArgumentParser(description="Convert the official lane PDF to YAML")
    parser.add_argument("pdf")
    parser.add_argument("--url", help="public URL of the PDF: emits a `source:` block")
    parser.add_argument("--etag", help="ETag of the PDF (with --url)")
    parser.add_argument("--last-modified", dest="last_modified", help="Last-Modified (with --url)")
    parser.add_argument("--head", action="store_true",
                        help="fetch ETag/Last-Modified of --url with a HEAD request")
    args = parser.parse_args()
    if (args.etag or args.last_modified or args.head) and not args.url:
        parser.error("--etag, --last-modified and --head require --url")
    days, alerts = extract(args.pdf)
    out = [
        f"# Generated by extract_pdf.py from {args.pdf.rsplit('/', 1)[-1]}",
        '# "Public" zones are not reservations and are not listed.',
        *source_block(args),
        "lanes: [C1, C2, C3, C4, C5, C6]",
        "zones: [Z1, Z2, Z3, Z4, Z5, Z6, Z7, Z8, Z9, Z10]",
        "",
        "closures: []   # public holidays, e.g. [2026-12-25, 2027-01-01]",
        "last_entry_minutes: 45   # no pool access X min before closing",
        "",
        "days:",
    ]
    for pdf_day, j in DAYS.items():
        slots = sorted(days.get(j, []))
        if not slots:
            continue
        opening, closing = slots[0][0], max(s[1] for s in slots)
        gaps = [(a[1], b[0]) for a, b in zip(slots, slots[1:]) if a[1] < b[0]]
        overlaps = [(a[0], a[1], b[0]) for a, b in zip(slots, slots[1:]) if a[1] > b[0]]
        out.append(f"  {j}:")
        out.append(f'    opening: ["{opening}", "{closing}"]')
        if j == "thursday":
            out.append('    # member_opening: "07:00"   # to check on the website (members slot)')
        out.append("    # PDF slots: " + ", ".join(f"{a}-{b}" for a, b, _ in slots))
        if gaps:
            out.append("    # gaps between slots (considered free): " + ", ".join(f"{a}-{b}" for a, b in gaps))
        reservations = merge(slots)
        if reservations:
            out.append("    reservations:")
            out += [yaml_reservation(r) for r in reservations]
        else:
            out.append("    reservations: []")
        for c in overlaps:
            alerts.append(f"{j}: overlap {c}")
    print("\n".join(out))
    for a in alerts:
        print("ALERT", a, file=sys.stderr)


if __name__ == "__main__":
    main()
