import math
from pathlib import Path

import fitz
import pytest

from detector.doors import detect_doors, fit_arc, iter_subpaths

PDF = Path(__file__).resolve().parents[1] / "LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf"


def _arc_points(cx, cy, r, a0, a1, n=16):
    return [
        (cx + r * math.cos(a0 + (a1 - a0) * i / (n - 1)),
         cy + r * math.sin(a0 + (a1 - a0) * i / (n - 1)))
        for i in range(n)
    ]


def test_fit_arc_quart_de_cercle():
    pts = _arc_points(100, 100, 8, 0, math.pi / 2)
    res = fit_arc(pts)
    assert res is not None
    cx, cy, r, a0, a1, span = res
    assert cx == pytest.approx(100, abs=0.1)
    assert cy == pytest.approx(100, abs=0.1)
    assert r == pytest.approx(8, abs=0.1)
    assert span == pytest.approx(90, abs=5)


def test_fit_arc_cercle_complet_grande_amplitude():
    pts = _arc_points(50, 50, 5, 0, 2 * math.pi * 0.97, n=24)
    res = fit_arc(pts)
    assert res is not None
    assert res[5] > 300  # span en degres : quasi complet


def test_fit_arc_rejette_ligne_droite():
    pts = [(0, 0), (5, 0.01), (10, 0), (15, 0.01), (20, 0)]
    assert fit_arc(pts) is None


def test_decoupe_deux_souschemins():
    # un tracé qui saute (deux polylignes disjointes) doit donner 2 sous-chemins
    doc = fitz.open()
    page = doc.new_page(width=200, height=200)
    shape = page.new_shape()
    shape.draw_polyline([(10, 10), (20, 10), (15, 20), (10, 15)])
    shape.draw_polyline([(50, 50), (60, 50), (55, 60), (50, 55)])
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()

    subs = list(iter_subpaths(page))
    assert len(subs) == 2
    assert all(len(s) >= 4 for s in subs)
    xs = [p[0] for p in subs[0]]
    assert min(xs) == 10 and max(xs) == 20


def test_ignore_souschemins_trop_courts():
    doc = fitz.open()
    page = doc.new_page(width=100, height=100)
    shape = page.new_shape()
    shape.draw_line((0, 0), (10, 10))  # 2 points seulement
    shape.finish(color=(0, 0, 0))
    shape.commit()
    assert list(iter_subpaths(page)) == []


def _draw_arc(shape, cx, cy, r, a0, a1, n=16):
    pts = _arc_points(cx, cy, r, a0, a1, n)
    shape.draw_polyline(pts)


def test_detect_doors_porte_synthetique():
    # une porte : mur horizontal (voile) + arc de rayon ~0.8 m dont le gond
    # touche le mur. 0.8 m = 7.56 pt ; gond a (100, 100) sur le mur.
    doc = fitz.open()
    page = doc.new_page(width=300, height=300)
    shape = page.new_shape()
    # voile : bande grise horizontale a y=100
    shape.draw_rect(fitz.Rect(40, 99, 200, 101))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    # arc de battement (quart de cercle) au gond (100, 100)
    _draw_arc(shape, 100, 100, 7.56, 0, math.pi / 2)
    shape.finish(color=(0, 0, 0), width=0.5)
    # ligne de vantail (rayon du gond vers l'extremite ouverte)
    shape.draw_line((100, 100), (107.56, 100))
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()

    doors = detect_doors(page)
    assert len(doors) == 1
    d = doors[0]
    assert d["width_m"] == pytest.approx(0.8, abs=0.1)
    assert d["hinge"] == pytest.approx([100, 100], abs=1.5)
    assert set(d) == {"id", "hinge", "width_m", "opening", "arc_points"}
    assert len(d["arc_points"]) >= 6
    assert len(d["opening"]) == 2


def test_detect_doors_rejette_cercle_complet_loin_des_murs():
    # cercle PMR complet, sans mur a proximite : pas une porte
    doc = fitz.open()
    page = doc.new_page(width=300, height=300)
    shape = page.new_shape()
    _draw_arc(shape, 150, 150, 7, 0, 2 * math.pi * 0.98, n=24)
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()
    assert detect_doors(page) == []


def test_detect_doors_rejette_arc_sans_mur():
    # arc au bon profil mais loin de tout voile (mobilier isole)
    doc = fitz.open()
    page = doc.new_page(width=300, height=300)
    shape = page.new_shape()
    _draw_arc(shape, 150, 150, 7.56, 0, math.pi / 2)
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()
    assert detect_doors(page) == []


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_detect_doors_plan_reel_r1():
    doc = fitz.open(PDF)
    doors = detect_doors(doc[3])  # R+1
    # Ordre de grandeur calibre en verification (~21 gonds distincts).
    # NOTE si echec : imprimer len(doors) et les largeurs, comprendre avant
    # d'ajuster (best-effort, pas exhaustif — cf. spec).
    assert len(doors) >= 15
    widths = [d["width_m"] for d in doors]
    assert all(0.35 <= w <= 1.3 for w in widths)
    plausibles = [w for w in widths if 0.35 <= w <= 1.0]
    assert len(plausibles) >= 0.6 * len(doors)


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_detect_doors_accepte_voiles_precalcules():
    doc = fitz.open(PDF)
    page = doc[3]
    from detector.pipeline import detect_page
    walls = detect_page(page)
    segs = [w["centerline"] for w in walls]
    doors_shared = detect_doors(page, wall_segments=segs)
    doors_standalone = detect_doors(page)
    # meme ordre de grandeur (les voiles publies incluent voiles+cloisons filtres,
    # corroboration au moins aussi bonne)
    assert len(doors_shared) >= 15
