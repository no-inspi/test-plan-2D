import math

import pytest

from detector.geometry import WallPiece, merge_pieces, piece_from_points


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


def _seg(x1, x2, y=0.0, t=1.0):
    """Petit mur horizontal de x1 a x2, epaisseur t, centre en y."""
    return piece_from_points(
        [(x1, y - t / 2), (x2, y - t / 2), (x2, y + t / 2), (x1, y + t / 2)]
    )


def test_fusion_colineaires_avec_petit_trou():
    merged = merge_pieces([_seg(0, 5), _seg(5.5, 10)])
    assert len(merged) == 1
    assert merged[0].length_pt == pytest.approx(10.0, abs=0.1)
    assert merged[0].thickness_pt == pytest.approx(1.0, abs=0.05)


def test_pas_de_fusion_grand_trou():
    merged = merge_pieces([_seg(0, 5), _seg(10, 15)])  # trou de 5 pt > 2 pt
    assert len(merged) == 2


def test_pas_de_fusion_perpendiculaires():
    horizontal = _seg(0, 5)
    vertical = piece_from_points([(2, 0), (3, 0), (3, 5), (2, 5)])
    assert len(merge_pieces([horizontal, vertical])) == 2


def test_pas_de_fusion_paralleles_decales():
    # deux murs paralleles distants de 5 pt : ce sont deux murs distincts
    assert len(merge_pieces([_seg(0, 5, y=0), _seg(0, 5, y=5)])) == 2


def test_fusion_en_chaine():
    merged = merge_pieces([_seg(0, 3), _seg(3.2, 6), _seg(6.2, 9)])
    assert len(merged) == 1
    assert merged[0].length_pt == pytest.approx(9.0, abs=0.1)


def test_pas_de_fusion_epaisseurs_differentes():
    # epaisseurs 1.0 et 2.0 : ecart de 50 % > 25 %, pas de fusion
    merged = merge_pieces([_seg(0, 5, t=1.0), _seg(5.2, 10, t=2.0)])
    assert len(merged) == 2


def test_polygone_fusionne_couvre_les_deux():
    # le polygone fusionne doit couvrir l'emprise des deux troncons
    merged = merge_pieces([_seg(0, 5), _seg(5.5, 10)])
    assert len(merged) == 1
    xs = [x for x, _ in merged[0].polygon]
    assert min(xs) < 0.5
    assert max(xs) > 9.5


def test_fusion_laterale_bandes_adjacentes():
    # deux bandes paralleles qui se touchent = un seul mur plus epais
    a = piece_from_points([(0, 0.0), (10, 0.0), (10, 0.5), (0, 0.5)])
    b = piece_from_points([(0, 0.5), (10, 0.5), (10, 1.0), (0, 1.0)])
    merged = merge_pieces([a, b])
    assert len(merged) == 1
    assert merged[0].thickness_pt == pytest.approx(1.0, abs=0.05)
    assert merged[0].length_pt == pytest.approx(10.0, abs=0.1)


def test_pas_de_fusion_laterale_murs_distants():
    # deux murs paralleles separes par un vide d'air (2 pt entre faces)
    a = piece_from_points([(0, 0.0), (10, 0.0), (10, 0.5), (0, 0.5)])
    b = piece_from_points([(0, 2.5), (10, 2.5), (10, 3.0), (0, 3.0)])
    assert len(merge_pieces([a, b])) == 2


def test_pas_de_fusion_laterale_faible_recouvrement():
    # chevauchement longitudinal tres faible (20 %) : pas la meme portion de mur
    a = piece_from_points([(0, 0.0), (10, 0.0), (10, 0.5), (0, 0.5)])
    b = piece_from_points([(8, 0.5), (18, 0.5), (18, 1.0), (8, 1.0)])
    assert len(merge_pieces([a, b])) == 2


def test_pas_de_fusion_laterale_voile_plein_et_cloison_accolee():
    # un voile plein (dessine d'un bloc, epais) et une cloison fine collee
    # contre sa face : deux murs distincts, pas des hachures d'un meme mur
    voile = piece_from_points([(0, 0.0), (10, 0.0), (10, 1.6), (0, 1.6)])
    cloison = piece_from_points([(0, 1.6), (10, 1.6), (10, 2.3), (0, 2.3)])
    assert len(merge_pieces([voile, cloison])) == 2


def test_pas_de_fusion_laterale_bandes_decalees():
    # bandes decalees de 50 % : pas co-etendues, donc pas le meme mur
    # (l'enveloppe convexe donnerait un faux mur 15 x 1.0)
    a = piece_from_points([(0, 0.0), (10, 0.0), (10, 0.5), (0, 0.5)])
    b = piece_from_points([(5, 0.5), (15, 0.5), (15, 1.0), (5, 1.0)])
    assert len(merge_pieces([a, b])) == 2


def test_fusion_laterale_multi_bandes():
    strips = [
        piece_from_points([(0, i * 0.3), (68, i * 0.3), (68, (i + 1) * 0.3), (0, (i + 1) * 0.3)])
        for i in range(5)
    ]
    merged = merge_pieces(strips)
    assert len(merged) == 1
    assert merged[0].thickness_pt == pytest.approx(1.5, abs=0.1)
