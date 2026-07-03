import math

import fitz
import pytest

from detector.doors import fit_arc, iter_subpaths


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
