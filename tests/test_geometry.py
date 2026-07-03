import math

import pytest

from detector.geometry import WallPiece, piece_from_points


def test_rect_axe_x():
    piece = piece_from_points([(0, 0), (10, 0), (10, 1), (0, 1)])
    assert isinstance(piece, WallPiece)
    assert piece.length_pt == pytest.approx(10.0)
    assert piece.thickness_pt == pytest.approx(1.0)
    ends = sorted(piece.centerline)
    assert ends[0] == pytest.approx((0, 0.5))
    assert ends[1] == pytest.approx((10, 0.5))


def test_rect_incline_30_degres():
    # rectangle 10 x 1 tourne de 30 degres autour de l'origine
    a = math.radians(30)
    base = [(0, 0), (10, 0), (10, 1), (0, 1)]
    pts = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
           for x, y in base]
    piece = piece_from_points(pts)
    assert piece.length_pt == pytest.approx(10.0, abs=1e-6)
    assert piece.thickness_pt == pytest.approx(1.0, abs=1e-6)


def test_degenere_retourne_none():
    assert piece_from_points([(0, 0), (10, 0)]) is None          # 2 points
    assert piece_from_points([(0, 0), (5, 0), (10, 0)]) is None  # colineaires


def test_auto_intersection_noeud_papillon():
    # polygone auto-intersectant repare via buffer(0) -> plus grand morceau
    piece = piece_from_points([(0, 0), (10, 1), (10, 0), (0, 1)])
    assert piece is not None
    assert piece.thickness_pt > 0
    assert piece.length_pt >= piece.thickness_pt
    assert piece.length_pt <= 10.0 + 1e-6


def test_points_dupliques():
    # points consecutifs dupliques : meme resultat que le rectangle dedoublonne
    piece = piece_from_points(
        [(0, 0), (0, 0), (10, 0), (10, 1), (10, 1), (0, 1)])
    assert piece is not None
    assert piece.length_pt == pytest.approx(10.0)
    assert piece.thickness_pt == pytest.approx(1.0)


def test_sliver_quasi_nul_ne_crashe_pas():
    # rectangle 10 x 1e-4 : aire juste au-dessus du seuil, ne doit pas lever
    piece = piece_from_points([(0, 0), (10, 0), (10, 1e-4), (0, 1e-4)])
    if piece is not None:
        assert piece.thickness_pt > 0
