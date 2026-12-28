#!/usr/bin/env python3
"""Pochoir · Interrompre les traits au bord des découpes SVG avant le tracé."""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from decimal import Decimal as D, localcontext
from pathlib import Path

SVG = "http://www.w3.org/2000/svg"
INK = "http://www.inkscape.org/namespaces/inkscape"
ET.register_namespace("", SVG)
ET.register_namespace("inkscape", INK)
ZERO, ONE = D(0), D(1)
TOUCH = D("1e-30")
STEP = D("1e-9")
MAX_SHIFT_MM = D("0.0005")
MAX_BYTES = 4 * 1024 * 1024
NUM = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
TOKEN = re.compile(NUM + r"|[MmLlHhVvZz]")
ID = r"[A-Za-z_][A-Za-z0-9_.-]*"
Point = tuple[D, D]


class Refus(ValueError):
    """Le profil ne permet pas de déduire les traits de façon fiable."""


def require(ok, message):
    if not ok:
        raise Refus(message)


def number(token):
    require(len(token) <= 32 and re.fullmatch(NUM, token), f"Nombre invalide {token[:30]!r}")
    try:
        n = D(token)
    except ArithmeticError as exc:
        raise Refus("Nombre hors limites") from exc
    require(n.is_finite() and -9 <= n.as_tuple().exponent <= 9 and abs(n) <= 1_000_000,
            "Coordonnée hors limites (±1 000 000, neuf décimales au maximum)")
    return n


def tokens(text: str, path=False):
    """Sépare les commandes et les nombres, y compris deux coordonnées comme 12-5."""
    end, was_number = 0, False
    for match in TOKEN.finditer(text):
        item = match.group()
        gap = text[end:match.start()].strip(" \t\r\n")
        numeric = not item.isalpha()
        require(not gap or (gap == "," and numeric and was_number),
                f"Syntaxe non prise en charge près de {text[end:end+22]!r} (M L H V Z seulement)")
        require(numeric or path, "Commande dans une liste de coordonnées")
        yield number(item) if numeric else item
        end, was_number = match.end(), numeric
    require(not text[end:].strip(" \t\r\n"), "Fin de coordonnées invalide")


def pairs(text):
    values = list(tokens(text))
    require(len(values) >= 4 and len(values) % 2 == 0, "Il faut des paires de coordonnées")
    return list(zip(values[::2], values[1::2]))


def paths(text: str) -> list[list[Point]]:
    data = list(tokens(text, path=True))
    require(data and data[0] in ("M", "m"), "Un chemin doit commencer par M ou m")
    x = y = ZERO
    lines, command, i = [], None, 0
    while i < len(data):
        if isinstance(data[i], str):
            command = data[i]
            i += 1
        require(command, "Commande manquante après la fermeture du chemin")
        op, relative = command.upper(), command.islower()
        if op == "Z":
            require(lines and len(lines[-1]) >= 2, "Fermeture sans segment")
            x, y = lines[-1][0]
            if lines[-1][-1] != (x, y):
                lines[-1].append((x, y))
            command = None
            require(i == len(data) or data[i] in ("m", "M"), "Après Z, commencer un nouveau M")
            continue
        count = 2 if op in ("M", "L") else 1
        args = data[i:i + count]
        require(len(args) == count and all(isinstance(v, D) for v in args),
                f"Coordonnées manquantes après {command}")
        i += count
        if op != "V":
            x = args[0] + (x if relative else ZERO)
        if op != "H":
            y = args[-1] + (y if relative else ZERO)
        require(max(abs(x), abs(y)) <= 1_000_000, "Coordonnées cumulées trop grandes")
        if op == "M":
            lines.append([])
            command = "l" if relative else "L"
        lines[-1].append((x, y))
    require(all(len(part) >= 2 for part in lines), "Sous-chemin sans segment")
    return lines


def sub(a, b):
    return a[0] - b[0], a[1] - b[1]


def cross(u, v):
    return u[0]*v[1] - u[1]*v[0]


def at(a, direction, t):
    return a[0] + direction[0]*t, a[1] + direction[1]*t


@dataclass
class Contours:
    edges: list[tuple[Point, Point]]
    rule: str

    def cuts(self, a, v):
        # Une arête exactement superposée ne détermine pas quel demi-trait encrer.
        for p, q in self.edges:
            d, w = sub(q, p), sub(p, a)
            denom = cross(v, d)
            if denom:
                u = cross(w, v) / denom
                if ZERO <= u <= ONE:
                    yield cross(w, d) / denom
            elif cross(w, v) == 0:
                k = 0 if abs(v[0]) >= abs(v[1]) else 1
                low, high = sorted((w[k] / v[k], (q[k] - a[k]) / v[k]))
                require(max(ZERO, low) >= min(ONE, high), "Un trait suit un bord de découpe. Décalez-le.")

    def contains(self, point):
        winding = 0
        for p, q in self.edges:
            if p[1] <= point[1] < q[1] and cross(sub(q, p), sub(point, p)) > 0:
                winding += 1
            elif q[1] <= point[1] < p[1] and cross(sub(q, p), sub(point, p)) < 0:
                winding -= 1
        return winding % 2 != 0 if self.rule == "evenodd" else winding != 0


@dataclass
class Oval:
    centre: Point
    rx: D
    ry: D

    def mapped(self, v):
        return v[0] * self.ry, v[1] * self.rx

    def cuts(self, a, v):
        x, y = self.mapped(sub(a, self.centre))
        dx, dy = self.mapped(v)
        aa = dx*dx + dy*dy
        b = x*dx + y*dy
        c = x*x + y*y - (self.rx*self.ry)**2
        discriminant = b*b - aa*c
        if discriminant >= 0:
            root = discriminant.sqrt()
            yield (-b - root) / aa
            yield (-b + root) / aa

    def contains(self, point):
        x, y = self.mapped(sub(point, self.centre))
        return x*x + y*y <= (self.rx*self.ry)**2


def spans(a, b, clips, budget):
    """Classe les intervalles ouverts entre deux rencontres avec le bord."""
    v = sub(b, a)
    if v == (ZERO, ZERO):
        return
    events = {ZERO, ONE}
    size = 0
    for clip in clips:
        for shape in clip:
            size += len(shape.edges) if isinstance(shape, Contours) else 1
            events.update(t for t in shape.cuts(a, v) if ZERO < t < ONE)
    budget[0] -= (len(events) + 1) * (size + 1)
    require(budget[0] >= 0, "Trop d’intersections. Séparez les calques.")
    last, start = ZERO, None
    for t in sorted(events):
        if t - last <= TOUCH:
            continue
        mid = at(a, v, (t + last) / 2)
        # Les silhouettes d’un clipPath se réunissent. Les ancêtres se recoupent.
        inside = all(any(shape.contains(mid) for shape in clip) for clip in clips)
        if inside and start is None:
            start = last
        if not inside and start is not None:
            yield at(a, v, start), at(a, v, last)
            start = None
        last = t
    if start is not None:
        yield at(a, v, start), b

def tag(element):
    require(element.tag.startswith("{" + SVG + "}"), "Espace de noms SVG requis")
    return element.tag.split("}", 1)[1]


def allow(node, keys):
    extra = set(node.attrib) - set(keys) - {"id"}
    require(not extra, f"<{tag(node)}> attribut non pris en charge {', '.join(sorted(extra))[:80]}")
    require(not (node.text or "").strip() and all(not (child.tail or "").strip() for child in node),
            "Texte graphique non pris en charge")


def value(node, key, default="0"):
    return number(node.get(key, default).strip())


GEOMETRY = {
    "path": {"d"}, "polyline": {"points"}, "polygon": {"points"},
    "rect": {"x", "y", "width", "height"}, "line": {"x1", "y1", "x2", "y2"},
    "circle": {"cx", "cy", "r"}, "ellipse": {"cx", "cy", "rx", "ry"},
}
PAINT = {"fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin"}
LAYER = {"{" + INK + "}label", "{" + INK + "}groupmode"}


def polylines(node):
    kind = tag(node)
    require(not len(node), f"Contenu de <{kind}> non pris en charge")
    if kind == "path":
        return paths(node.get("d", ""))
    if kind == "line":
        return [[(value(node, "x1"), value(node, "y1")), (value(node, "x2"), value(node, "y2"))]]
    if kind == "rect":
        x, y = value(node, "x"), value(node, "y")
        w, h = value(node, "width"), value(node, "height")
        require(w > 0 and h > 0, "Rectangle sans dimensions positives")
        return [[(x, y), (x+w, y), (x+w, y+h), (x, y+h), (x, y)]]
    pts = pairs(node.get("points", ""))
    if kind == "polygon" and pts[-1] != pts[0]:
        pts.append(pts[0])
    return [pts]


def definition(clip, inherited):
    allow(clip, {"clipPathUnits", "clip-rule"})
    require(clip.get("id"), "Découpe sans identifiant")
    require(clip.get("clipPathUnits", "userSpaceOnUse") == "userSpaceOnUse",
            "Seules les découpes en userSpaceOnUse sont acceptées")
    shapes = []
    for item in clip:
        kind = tag(item)
        require(kind in GEOMETRY and kind != "line" and not len(item),
                f"Silhouette non prise en charge <{kind}>")
        allow(item, GEOMETRY[kind] | {"clip-rule", "fill-rule", "fill", "stroke"})
        for key in ("fill", "stroke"):
            require("url" not in item.get(key, "").lower(), "Référence de peinture non prise en charge")
        rule = item.get("clip-rule", clip.get("clip-rule", inherited))
        require(rule in ("nonzero", "evenodd"), "Règle de découpe inconnue")
        if kind in ("circle", "ellipse"):
            rx = value(item, "r" if kind == "circle" else "rx")
            ry = value(item, "r" if kind == "circle" else "ry")
            require(rx > 0 and ry > 0, "Rayon non positif")
            shapes.append(Oval((value(item, "cx"), value(item, "cy")), rx, ry))
        else:
            edges = []
            for part in polylines(item):
                require(len(set(part)) >= 3, "Contour de découpe dégénéré")
                edges.extend((p, q) for p, q in zip(part, part[1:]+part[:1]) if p != q)
            require(len(edges) <= 2048, "Contour trop détaillé")
            shapes.append(Contours(edges, rule))
    require(0 < len(shapes) <= 128, "Découpe vide ou trop complexe")
    return shapes


def paint(node, parent):
    style = {**parent, **{k: node.attrib[k].strip() for k in PAINT if k in node.attrib}}
    if "stroke" in style:
        require(re.fullmatch(r"#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?|black|none", style["stroke"]),
                "Couleur de trait attendue en #RVB ou #RRVVBB")
    require(style.get("fill", "none") == "none", "Remplissage non pris en charge, utilisez fill=\"none\"")
    require(number(style.get("stroke-width", "1")) > 0, "Épaisseur non positive")
    require(style.get("stroke-linecap", "butt") in ("butt", "square", "round"), "Extrémité inconnue")
    require(style.get("stroke-linejoin", "miter") in ("miter", "bevel", "round"), "Jonction inconnue")
    return style


def squared_length(a, b):
    dx, dy = sub(b, a)
    return dx*dx + dy*dy


@dataclass(frozen=True)
class Page:
    bounds: tuple[D, D, D, D]
    mm: D

    def written(self, pt: Point) -> Point:
        left, top, right, bottom = self.bounds
        x, y = pt
        require(left - TOUCH <= x <= right + TOUCH and top - TOUCH <= y <= bottom + TOUCH,
                "Un trait visible sort de la page. Ajoutez une découpe explicite.")
        point = x.quantize(STEP), y.quantize(STEP)
        # Deux extrémités peuvent s'écarter en sens opposés.
        require(squared_length(pt, point) * self.mm**2 <= MAX_SHIFT_MM**2,
                "Précision insuffisante du viewBox. L’arrondi déplace un sommet de plus de "
                "0,0005 mm. Agrandissez ensemble le viewBox, les coordonnées et les épaisseurs.")
        return point


def formatted(pt):
    return " ".join(format(n, "f").rstrip("0").rstrip(".") if n else "0" for n in pt)


def draw(node, clips, budget, sheet, stats):
    data = []
    for line in polylines(node):
        previous = last_written = None
        for a, b in zip(line, line[1:]):
            require(a != b, "Segment de longueur nulle")
            stats["entree"] += 1
            stats["avant"] += squared_length(a, b).sqrt()
            for p, q in spans(a, b, clips, budget):
                start, end = sheet.written(p), sheet.written(q)
                require(start != end, "Fragment plus fin que la précision de sortie")
                if p != previous:
                    require(start != last_written, "Réserve plus fine que la précision de sortie")
                    data.append("M" + formatted(start))
                    stats["traits"] += 1
                data.append("L" + formatted(end))
                stats["sortie"] += 1
                stats["apres"] += squared_length(start, end).sqrt()
                previous, last_written = q, end
    return " ".join(data)


def pen_key(style):
    color = style["stroke"].lower()
    if color == "black":
        color = "#000000"
    elif len(color) == 4:
        color = "#" + "".join(c*2 for c in color[1:])
    return color, number(style.get("stroke-width", "1"))


def copy_ink(node, parent, stack, defs, style, budget, sheet, stats, pens, depth=1):
    require(depth <= 32, "Groupes trop profondément imbriqués")
    kind = tag(node)
    require(kind in {"g", "path", "rect", "line", "polyline", "polygon"},
            f"Élément graphique non pris en charge <{kind}>")
    allow(node, PAINT | {"clip-path"} | (LAYER if kind == "g" else GEOMETRY[kind]))
    attrs = {k: v for k, v in node.attrib.items() if k in PAINT | LAYER | {"id"}}
    style = paint(node, style)
    ref = node.get("clip-path", "none").strip()
    if ref != "none":
        link = re.fullmatch(r"url\(#(" + ID + r")\)", ref)
        require(link and link[1] in defs, "Référence de découpe absente ou externe")
        stack = (*stack, defs[link[1]])
    if kind == "g":
        group = ET.SubElement(parent, "{" + SVG + "}g", attrs)
        for child in node:
            copy_ink(child, group, stack, defs, style, budget, sheet, stats, pens, depth+1)
        # Un groupe vide garde son rang pour les lecteurs qui numérotent les calques.
    else:
        require(style.get("stroke", "none") != "none", "Trait sans couleur explicite")
        require(kind == "line" or style.get("fill") == "none", "Précisez fill=\"none\" sur les traits")
        d = draw(node, stack, budget, sheet, stats)
        if d:
            pens.add(pen_key(style))
            require(len(pens) == 1, "vpype réunirait des couleurs ou épaisseurs différentes. "
                    "Utilisez un groupe principal par plume, sans mélanger les encres.")
            ET.SubElement(parent, "{" + SVG + "}path", {**attrs, "d": d})


def layer_number(group, rank):
    """Règle de read dans vpype 1.15.0, y compris les chiffres décimaux Unicode."""
    for key in ("{" + INK + "}label", "id"):
        match = re.search(r"\d+", group.get(key, ""))
        if match:
            require(len(match[0]) <= sys.int_info.str_digits_check_threshold,
                    "Numéro de plume trop long pour vpype. Utilisez un numéro court.")
            return int(match[0]) or 1
    return rank


def check_layers(svg):
    """Les groupes vides comptent dans les rangs, mais ne réservent aucune plume."""
    used = {}
    rank = last = 0
    for node in svg:
        if tag(node) == "path":
            require(not last, "vpype place tous les traits hors groupe en tête, sur la plume 1. "
                    "Regroupez-les sur un calque numéroté dans l’ordre du dessin.")
            used[1] = "les traits hors groupe"
        elif tag(node) == "g":
            rank += 1
            pen = layer_number(node, rank)
            if next(node.iter("{" + SVG + "}path"), None) is None:
                continue
            if pen in used:
                raise Refus(f"vpype réunirait {used[pen]} et le groupe {rank} sur la plume {pen}. "
                            "Commencez les libellés Inkscape des groupes par des numéros "
                            "positifs distincts et croissants. Les traits hors groupe occupent le 1.")
            require(pen > last, f"vpype placerait le groupe {rank} avant la plume {last}. "
                    "Numérotez les libellés Inkscape dans l’ordre croissant du dessin.")
            used[pen] = f"le groupe {rank}"
            last = pen


def page(svg):
    factors = {"mm": ONE, "cm": D(10), "in": D("25.4"), "pt": D("25.4")/72,
               "px": D("25.4")/96, "": D("25.4")/96}
    def length(key):
        match = re.fullmatch("(" + NUM + ")(mm|cm|in|pt|px)?", svg.get(key, "").strip())
        require(match, "Dimensions de page explicites requises en mm, cm, in, pt ou px")
        return number(match[1]) * factors[match[2] or ""]

    w, h = length("width"), length("height")
    box = list(tokens(svg.get("viewBox", "")))
    require(len(box) == 4, "viewBox à quatre coordonnées requis")
    x, y, dx, dy = box
    require(min(w, h, dx, dy) > 0, "Dimensions de page non positives")
    require(abs(w*dy - h*dx) <= w*dy*D("0.000001"), "Proportions différentes entre page et viewBox")
    bounds = x, y, x+dx, y+dy
    scale = min(w/dx, h/dy)
    # Au transfert en flottants, le produit puis la translation peuvent s'annuler.
    # Garder une marge de huit epsilons à la plus grande coordonnée de la page.
    require(max(map(abs, bounds)) * scale * 8 * D(sys.float_info.epsilon) <= MAX_SHIFT_MM,
            "Origine du viewBox trop éloignée pour un transfert précis dans vpype. "
            "Recentrez le viewBox et toutes les coordonnées du dessin sur la même origine.")
    return Page(bounds, scale)


def convert(raw: bytes) -> tuple[bytes, dict]:
    """Retourne le SVG à traits explicites et les mesures, sans écrire de fichier."""
    require(len(raw) <= MAX_BYTES, "Fichier de plus de 4 Mio")
    text = raw.decode("utf-8-sig")
    declaration = re.match(r"^<\?xml\s+[^?]*\?>", text)
    if declaration and "encoding" in declaration[0]:
        require(re.search(r"""encoding\s*=\s*["']utf-8["']""", declaration[0], re.I),
                "Enregistrez le fichier en UTF-8")
    text = re.sub(r"^<\?xml\s+[^?]*\?>", "", text, count=1)
    require("<!DOCTYPE" not in text and "<!ENTITY" not in text and "<?" not in text and "\0" not in text,
            "DTD, entités déclarées et instructions de traitement refusées")
    svg = ET.fromstring(text)
    require(tag(svg) == "svg", "Document SVG attendu")
    allow(svg, PAINT | {"width", "height", "viewBox", "version", "clip-rule"})
    ids = set()
    for count, node in enumerate(svg.iter(), 1):
        require(count <= 50000, "Trop d’éléments")
        if "id" in node.attrib:
            key = node.get("id")
            require(re.fullmatch(ID, key) and key not in ids, "Identifiant invalide ou dupliqué")
            ids.add(key)

    with localcontext() as context:
        context.prec = 64
        sheet = page(svg)
        saved = {k: v for k, v in svg.attrib.items() if k != "clip-rule"}
        output = ET.Element(svg.tag, saved)
        style = paint(svg, {})
        defs, budget = {}, [5_000_000]
        stats = dict(entree=0, sortie=0, traits=0, avant=ZERO, apres=ZERO)
        for node in svg:
            if tag(node) == "defs":
                allow(node, {"clip-rule"})
                for clip in node:
                    require(tag(clip) == "clipPath", "Seuls les clipPath sont acceptés dans defs")
                    rule = node.get("clip-rule", svg.get("clip-rule", "nonzero"))
                    defs[clip.get("id")] = definition(clip, rule)
        ungrouped = set()
        for node in svg:
            if tag(node) == "defs":
                continue
            if tag(node) in ("title", "desc"):
                require(not len(node) and not node.attrib, "Titre ou description complexe")
                ET.SubElement(output, node.tag).text = node.text
                continue
            pens = set() if tag(node) == "g" else ungrouped
            copy_ink(node, output, (), defs, style, budget, sheet, stats, pens)
        require(stats["sortie"], "Aucun trait visible. Aucun fichier créé.")
        check_layers(output)
        for key in ("avant", "apres"):
            stats[key] = float(round(stats[key] * sheet.mm, 6))
        ET.indent(output, space="  ")
        return ET.tostring(output, encoding="utf-8", xml_declaration=True) + b"\n", stats


def main(argv=None):
    parser = argparse.ArgumentParser(description="Découper les axes de traits d’un SVG à hachures.")
    parser.add_argument("source", type=Path)
    parser.add_argument("sortie", type=Path, help="nouveau SVG, sans écraser de fichier")
    args = parser.parse_args(argv)
    try:
        require(args.source.is_file(), "Source introuvable")
        require(args.sortie.suffix.lower() == ".svg" and ":" not in args.sortie.name,
                "Choisissez un nom de sortie .svg")
        with args.source.open("rb") as f:
            result, stats = convert(f.read(MAX_BYTES+1))
        stream = args.sortie.open("xb")
        try:
            with stream:
                stream.write(result)
        except BaseException:
            args.sortie.unlink(missing_ok=True)
            raise
    except FileExistsError:
        print("Refus · Ce fichier existe déjà. Choisissez un autre nom.", file=sys.stderr)
        return 2
    except (ValueError, ArithmeticError, ET.ParseError, OSError) as error:
        print(f"Refus · {error}", file=sys.stderr)
        return 2
    print(f"Segments en entrée {stats['entree']} · en sortie {stats['sortie']} · "
          f"traits {stats['traits']} · longueur cumulée {stats['avant']:.3f} -> {stats['apres']:.3f} mm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
