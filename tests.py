"""Tests de Pochoir, sans dépendance. Lancer avec python -B tests.py."""
import math
import random
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from pochoir import Refus, convert

S = "{http://www.w3.org/2000/svg}"
BOX = '<rect x="2" y="2" width="6" height="6"/>'


def fixture(clip=BOX, line='<path d="M0 5H10"/>', extra=""):
    return (f'<svg xmlns="{S[1:-1]}" width="10mm" height="10mm" viewBox="0 0 10 10">'
            f'<defs><clipPath id="a">{clip}</clipPath>{extra}</defs>'
            f'<g fill="none" stroke="#135" stroke-width=".2" clip-path="url(#a)">{line}</g></svg>').encode()


def geometry(source):
    doc = ET.fromstring(convert(source)[0])
    return [p.get("d") for p in doc.iter(S+"path")]


class Decoupe(unittest.TestCase):
    def test_meme_sens_deux_regles(self):
        a = (ROOT/"exemples/reserve.svg").read_bytes()
        b = (ROOT/"exemples/plein.svg").read_bytes()
        self.assertEqual(a.replace(b"evenodd", b"nonzero"), b)
        self.assertEqual(geometry(a), ["M12 40 L44 40 M76 40 L108 40"])
        self.assertEqual(geometry(b), ["M12 40 L108 40"])
        self.assertEqual(geometry(a.replace(b'clip-rule="evenodd"', b'fill-rule="evenodd"')), geometry(b))
        self.assertEqual(geometry(b.replace(b"H76 V56 H44", b"V56 H76 V24")), geometry(a))

    def test_union_sans_double_passage(self):
        clip = '<rect x="1" width="5" height="9"/><rect x="4" width="5" height="9"/>'
        self.assertEqual(geometry(fixture(clip)), ["M1 5 L9 5"])

    def test_deux_triangles_par_translation(self):
        a = '<polygon id="pic" points="1,1 5,1 3,5"/>'
        line = '<path d="M0 3H10"/>'
        for b in ('<use href="#pic" x="5"/>',
                  '<polygon transform="translate(5 0)" points="1,1 5,1 3,5"/>'):
            with self.subTest(b=b), self.assertRaisesRegex(Refus, "use|transform"):
                convert(fixture(a+b, line))
        b = '<polygon points="6,1 10,1 8,5"/>'
        self.assertEqual(geometry(fixture(a+b, line)), ["M2 3 L4 3 M7 3 L9 3"])

    def test_ancetres_et_ordre_inverse(self):
        line = '<g clip-path="url(#b)"><path d="M10 5h-10"/></g>'
        extra = '<clipPath id="b"><rect x="6" width="4" height="9"/></clipPath>'
        self.assertEqual(geometry(fixture(BOX, line, extra)), ["M8 5 L6 5"])

    def test_concave_et_points_sur_sommets(self):
        u = '<polygon points="1,1 9,1 9,9 7,9 7,3 3,3 3,9 1,9"/>'
        self.assertEqual(geometry(fixture(u)), ["M1 5 L3 5 M7 5 L9 5"])
        diamond = '<path d="M1 5L5 1L9 5L5 9Z"/>'
        self.assertEqual(geometry(fixture(diamond)), ["M1 5 L9 5"])

    def test_contour_croise(self):
        bow = '<path d="M1 1L9 9H1L9 1Z" clip-rule="evenodd"/>'
        self.assertEqual(geometry(fixture(bow, '<path d="M0 3H10 M0 5H10 M0 7H10"/>')),
                         ["M3 3 L7 3 M3 7 L7 7"])

    def test_cercle_ellipse_tangente(self):
        circle = '<circle cx="5" cy="5" r="5"/>'
        self.assertEqual(geometry(fixture(circle, '<path d="M0 2H10 M0 0H10 M10 8H0"/>')),
                         ["M1 2 L9 2 M9 8 L1 8"])
        ellipse = '<ellipse cx="4.125" cy="5" rx="3" ry="1.25"/>'
        self.assertEqual(geometry(fixture(ellipse, '<line x1="4.125" x2="4.125" y2="10"/>')),
                         ["M4.125 3.75 L4.125 6.25"])

    def test_traits_joints_seulement_si_contigus(self):
        line = '<polyline points="0,5 4,5 4,0 6,0 6,5 10,5"/>'
        self.assertEqual(geometry(fixture(BOX,line)), ["M2 5 L4 5 L4 2 M6 2 L6 5 L8 5"])
        self.assertEqual(geometry(fixture(BOX,'<path d="M2 5L5 5 M5 5L8 5"/>')),
                         ["M2 5 L5 5 M5 5 L8 5"])

    def test_absolu_relatif_et_exposant(self):
        line = '<path d="m0,0 5e0,5 5-5M2,2h6v6H2z"/>'
        self.assertEqual(geometry(fixture('<rect width="10" height="10"/>',line)),
                         ["M0 0 L5 5 L10 0 M2 2 L8 2 L8 8 L2 8 L2 2"])

    def test_pages_et_unites(self):
        doc = fixture()
        self.assertEqual(convert(doc)[1]["apres"], 6.0)
        self.assertEqual(convert(doc.replace(b'10mm',b'1in'))[1]["apres"],15.24)
        self.assertEqual(convert(doc.replace(b'10mm',b'96px'))[1]["apres"],15.24)
        self.assertEqual(convert(doc.replace(b'10mm',b'72pt'))[1]["apres"],15.24)
        root = ET.fromstring(convert(doc)[0])
        self.assertEqual(root.get("viewBox"), "0 0 10 10")
        self.assertEqual(root.find(S+"g").get("stroke"), "#135")
        self.assertEqual(root.find(S+"g").get("stroke-width"), ".2")

    def test_carte_et_seconde_conversion(self):
        example = ROOT/"exemples"
        # Un clone peut adapter les sauts de ligne des témoins au système.
        expected = (example/"le-feu-du-large-traits.svg").read_bytes().replace(b"\r\n", b"\n")
        data, stats = convert((example/"le-feu-du-large.svg").read_bytes())
        self.assertEqual(data, expected)
        self.assertEqual(convert(data)[0], data)
        self.assertNotIn(b"clip", data)
        self.assertEqual((stats["entree"], stats["sortie"], stats["traits"]), (3332,2128,844))
        self.assertAlmostEqual(stats["apres"], 13317.0185, places=3)
        self.assertEqual([g.get("stroke") for g in ET.fromstring(data).findall(S+"g")],
                         ["#E84B2D","#048884","#133755"])

    def test_240_diagonales_avec_reference_par_axe(self):
        # Coupe paramétrique par les deux axes, indépendante du parcours des contours.
        rng = random.Random(734)
        for _ in range(240):
            x, y = rng.uniform(3,7), rng.uniform(3,7)
            theta = rng.uniform(0,math.tau)
            dx,dy = 12*math.cos(theta), 12*math.sin(theta)
            x0,y0,x1,y1 = [round(s,6) for s in (x-dx,y-dy,x+dx,y+dy)]
            line = f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}"/>'
            a, b = 0, 1
            for p,q in [(x0,x1), (y0,y1)]:
                if p != q:
                    l, r = sorted(((2-p)/(q-p), (8-p)/(q-p)))
                    a, b = max(a,l), min(b,r)
            expect = [c+(d-c)*t for t in (a,b) for c,d in [(x0,x1), (y0,y1)]]
            result, = geometry(fixture(BOX, line))
            values = [float(s) for s in re.findall(r"-?[\d.]+", result)]
            self.assertEqual(len(values),4)
            for observed, wanted in zip(values,expect):
                self.assertAlmostEqual(observed,wanted,places=8)


def paper(body, box="0 0 10 10"):
    return (f'<svg xmlns="{S[1:-1]}" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
            f'width="10mm" height="10mm" viewBox="{box}" fill="none" stroke="#159">'
            f'{body}</svg>').encode()


def band(name, y, label=""):
    return f'<g id="{name}" inkscape:label="{label}"><path d="M1 {y}H9"/></g>'


class Plumes(unittest.TestCase):
    def test_premier_nombre_et_priorites(self):
        for a, b, number in [
            (band("mer04", 2), band("ciel4", 8), 4),
            (band("mer1", 2, "Mine 0.2"), band("ciel2", 8, "Mine 0.5"), 1),
            (band("mer2", 2, "Lac"), band("ciel", 8), 2),
            (band("mer4", 2, "Brume ٠٧ puis 8"), band("ciel7", 8), 7),
        ]:
            with self.subTest(n=number), self.assertRaisesRegex(Refus, f"plume {number}"):
                convert(paper(a+b))
        # Deux identifiants finissant par 4, deux libellés distincts prioritaires.
        a, b = band("mer4", 2, "2 Lac"), band("ciel4", 8, "6 Ciel")
        self.assertEqual(geometry(paper(a+b)), ["M1 2 L9 2", "M1 8 L9 8"])

    def test_groupe_efface_garde_son_rang(self):
        mask = '<defs><clipPath id="coin"><rect width="1" height="1"/></clipPath></defs>'
        hidden = band("ombre1", 5).replace("<g ", '<g clip-path="url(#coin)" ')
        a = mask + band("mer1", 2) + hidden
        data, stats = convert(paper(a+band("ciel", 8)))
        groups = ET.fromstring(data).findall(S+"g")
        self.assertEqual([g.get("id") for g in groups], ["mer1", "ombre1", "ciel"])
        self.assertEqual((len(groups[1]), stats["traits"]), (0, 2))
        with self.assertRaisesRegex(Refus, "plume 3"):
            convert(paper(a+band("ciel", 8)+band("neige3", 9)))

    def test_ordre_et_hors_groupe(self):
        free = '<path d="M1 3H9"/>'
        for body in (free+band("lac1", 6), band("lac2", 6)+free, band("lac9", 3)+band("pic2", 6)):
            with self.subTest(body=body), self.assertRaisesRegex(Refus, "vpype"):
                convert(paper(body))
        self.assertEqual(geometry(paper(free+band("lac2", 6))), ["M1 3 L9 3", "M1 6 L9 6"])

    def test_encres_heritees_et_sous_groupes(self):
        a = band("bleu1", 1)
        b = band("vert2", 4).replace("<g ", '<g stroke="#226655" ')
        c = band("bleu3", 7).replace("<g ", '<g stroke-width="2" ')
        for group in (a+b, a+c):
            with self.subTest(group=group), self.assertRaisesRegex(Refus, "épaisseurs"):
                convert(paper("<g>"+group+"</g>"))
            self.assertEqual(len(geometry(paper(group))), 2)
        same = b.replace("#226655", "#115599")
        self.assertEqual(len(geometry(paper("<g>"+a+same+"</g>"))), 2)


def scaled(size, contour, line, repeat=1):
    # Les entiers du dessin sont exprimés en milliardièmes d’unité SVG.
    def units(text):
        return re.sub(r"\d+", r"\g<0>e-9", text)
    return paper('<defs><clipPath id="p"><path clip-rule="evenodd" '
                 f'd="{units(contour)}"/></clipPath></defs>'
                 f'<path clip-path="url(#p)" d="{units(" ".join([line]*repeat))}"/>',
                 f"0 0 {size}e-9 {size}e-9")


class Precision(unittest.TestCase):
    def test_reserve_oblique_et_voisine_exacte(self):
        narrow = scaled(10, "M1 1H9V9H1Z M2 3H8L7 7H3Z", "M0 5H10")
        with self.assertRaisesRegex(Refus, "0,0005 mm"):
            convert(narrow)
        good = narrow.replace(b"e-9", b"e-8")
        self.assertEqual(geometry(good), ["M0.00000001 0.00000005 L0.000000025 0.00000005 "
                                          "M0.000000075 0.00000005 L0.00000009 0.00000005"])
        self.assertEqual(convert(good)[1]["apres"], 3)

    def test_seuil_sur_la_distance_et_non_par_axe(self):
        # À mi-hauteur, décalage de 0,0005 mm sur un seul axe.
        edge = scaled(10000, "M2000 2000H8000V8000H2001Z", "M0 5000H9000")
        self.assertEqual(convert(edge)[1]["apres"], 6)
        # À x = y = 2000,4, la distance dépasse 0,0005 mm.
        diagonal = scaled(10000, "M1998 2002L2004 1998H8000V8000H1998Z", "M0 0L9000 9000")
        with self.assertRaisesRegex(Refus, "0,0005 mm"):
            convert(diagonal)

    def test_cumul_mesure_sur_le_fichier_ecrit(self):
        # Trois traits de 5,999666… mm avant arrondi deviennent trois fois 6 mm.
        doc = scaled(10000, "M2000 2000H8000V8000H2001Z", "M0 4000H9000", 3)
        data, stats = convert(doc)
        self.assertEqual(data.count(b"M0.000002 0.000004 L0.000008 0.000004"), 3)
        self.assertEqual(stats["apres"], 18)
        self.assertEqual(convert(data)[1]["apres"], stats["apres"])

    def test_reperes_decentres(self):
        bad = paper('<path d="M400000.000000002 5e-9H400000.000000008"/>',
                    "400000 0 10e-9 10e-9")
        with self.assertRaisesRegex(Refus, "Origine du viewBox"):
            convert(bad)
        # La taille du repère seule ne suffit pas à conclure.
        good = paper('<path d="M2e-9 5e-9H8e-9"/>', "0 0 10e-9 10e-9")
        self.assertEqual(convert(good)[1]["apres"], 6)


class Limites(unittest.TestCase):
    def test_refus_explicites(self):
        original = fixture()
        bad = [
            original.replace(b'<clipPath ',b'<clipPath clipPathUnits="objectBoundingBox" '),
            original.replace(b'id="a"',b'id="b"'),
            original.replace(b'<g ',b'<g id="a" '),
            original.replace(b'url(#a)',b'url(externe.svg#a)'),
            original.replace(b'stroke="#135"',b'stroke="url(#motif)"'),
            original.replace(b'<svg ',b'<svg transform="translate(2)" '),
            original.replace(b'<path ',b'<path style="opacity:0" '),
            original.replace(b'<rect ',b'<rect rx="1" '),
            original.replace(b'fill="none"',b'fill="#fff"'),
            original.replace(b'10mm', b'10%', 1),
            original.replace(b'10mm', b'12mm', 1),
            original.replace(b'width=".2"',b'width="0"'),
            original.replace(b'<g ',b'<g stroke-dasharray="1 2" '),
            original.replace(b'<defs>', b'<script/><defs>'),
            original.replace(b'<defs>', b'<use href="#a"/><defs>'),
            original.replace(b'<g ',b'<g mask="url(#a)" '),
            b'<?xml-stylesheet href="ailleurs.css"?>'+original,
            b'<!DOCTYPE svg>'+original,
            b'<?xml version="1.0" encoding="ISO-8859-1"?>'+original,
            b'x'*(4*1024*1024+1),
        ]
        for d in ("M0 5 C2 1 8 1 10 5","M0 5Q5 2 10 5","M0 5A1 1 0 0 0 10 5",
                  "M0 2H10","M0 0H10","M1 1L1 1","M1,,1L2 2","M3 2H5ZL2 2",
                  "M1 5H1e50","M1 5L4","M1 5L3 5,","M1 2M3 5H9","L2 4"):
            bad.append(original.replace(b"M0 5H10",d.encode()))
        for i, raw in enumerate(bad):
            with self.subTest(cas=i), self.assertRaises(Refus):
                convert(raw)

    def test_commande_retrait_et_refus_ecrasement(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            src = Path(temp)/"réserve [1].svg"
            dest = Path(temp)/"au trait.svg"
            src.write_bytes(fixture())

            def launch(target):
                return subprocess.run([sys.executable,"-I","-S","-B","-X","utf8",ROOT/"pochoir.py",
                                       src,target], capture_output=True, timeout=12, cwd=temp)

            self.assertEqual(launch(dest).returncode,0)
            self.assertEqual(dest.read_bytes(), convert(fixture())[0])
            dest.write_bytes(b"conserver")
            for file in (dest,src):
                self.assertEqual(launch(file).returncode,2)
            self.assertEqual(dest.read_bytes(),b"conserver")
            self.assertEqual(src.read_bytes(),fixture())
            dest.unlink()
            src.write_bytes(fixture().replace(b'M0 5H10',b'M0 5Q5 5 10 5'))
            result=launch(dest)
            self.assertEqual(result.returncode,2)
            self.assertIn(b"Refus", result.stderr)
            self.assertEqual(list(Path(temp).iterdir()),[src])
            for raw in (paper(band("mer1", 3)+band("lac1", 7)),
                        scaled(10, "M2 1H9V9H3Z", "M0 5H10")):
                src.write_bytes(raw)
                self.assertEqual(launch(dest).returncode, 2)
                self.assertEqual(list(Path(temp).iterdir()), [src])
                self.assertEqual(src.read_bytes(), raw)
        self.assertFalse(Path(temp).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
