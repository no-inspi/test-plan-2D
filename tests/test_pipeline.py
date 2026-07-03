from pathlib import Path

import fitz
import pytest

from detector.calibrate import pt_to_m
from detector.pipeline import detect_page, page_label

PDF = Path(__file__).resolve().parents[1] / "LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf"


def _page_avec_murs():
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    shape = page.new_shape()
    # voile de 8 m (75.6 pt) x 20 cm (1.89 pt), coupe en deux troncons
    shape.draw_rect(fitz.Rect(50, 100, 88, 101.89))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    shape.draw_rect(fitz.Rect(88.5, 100, 125.6, 101.89))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    # cloison de 2 m (18.9 pt) x 7 cm (0.66 pt)
    shape.draw_rect(fitz.Rect(50, 150, 68.9, 150.66))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    # fragment minuscule (10 cm de long) : doit etre filtre
    shape.draw_rect(fitz.Rect(200, 200, 200.95, 200.5))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    shape.commit()
    return page


def test_detect_page_synthetique():
    walls = detect_page(_page_avec_murs())
    assert len(walls) == 2  # les 2 troncons fusionnes + la cloison ; fragment filtre

    voiles = [w for w in walls if w["class"] == "voile"]
    cloisons = [w for w in walls if w["class"] == "cloison"]
    assert len(voiles) == 1 and len(cloisons) == 1

    voile = voiles[0]
    assert voile["length_m"] == pytest.approx(8.0, abs=0.1)
    assert voile["thickness_m"] == pytest.approx(0.20, abs=0.02)
    assert set(voile) == {
        "id", "class", "centerline", "thickness_m", "length_m", "polygon",
    }
    assert len(voile["centerline"]) == 2 and len(voile["centerline"][0]) == 2


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_plan_reel_page_r1():
    doc = fitz.open(PDF)
    walls = detect_page(doc[3])  # page R+1
    voiles = [w for w in walls if w["class"] == "voile"]
    assert len(voiles) > 30

    # Les refends verticaux longs doivent suivre la trame de 2.70 m.
    verticaux = [
        w for w in voiles
        if abs(w["centerline"][0][0] - w["centerline"][1][0]) < 1.0
        and w["length_m"] > 5
    ]
    xs = sorted(
        (w["centerline"][0][0] + w["centerline"][1][0]) / 2 for w in verticaux
    )
    entraxes = [pt_to_m(b - a) for a, b in zip(xs, xs[1:]) if b - a > 5]
    dans_la_trame = [e for e in entraxes if abs(e - 2.70) < 0.10]
    # NOTE si cette assertion echoue : imprimer `entraxes` et ajuster le seuil,
    # l'objectif est de verifier la calibration (valeurs proches de 2.70).
    #
    # Seuil de nouveau a 10 (mesure reelle sur la page R+1) grace a la fusion
    # laterale des bandes de hachures (merge_pieces / _can_merge_lateral,
    # cf. test_fusion_laterale_* dans test_geometry.py) : les refends dessines
    # en plusieurs bandes de remplissage gris fines cote a cote sont desormais
    # regroupes en un seul voile epais au lieu de rester des fragments
    # "cloison" separes. Voir test_mur_hachure_reconnu_comme_voile ci-dessous
    # pour un exemple concret (refend x~212.4).
    assert len(dans_la_trame) >= 10


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_page_label_reel():
    doc = fitz.open(PDF)
    assert page_label(doc[3]) == "R+1"


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_mur_hachure_reconnu_comme_voile():
    # mur dessine en bandes fines cote a cote (hachures) a x ~ 212 :
    # exactement 2 voiles (le refend est coupe par une ouverture de ~3.7 m
    # entre y=405 et y=441), chacun d'epaisseur realiste (pas un agregat
    # gonfle par une fausse fusion laterale)
    doc = fitz.open(PDF)
    walls = detect_page(doc[3])
    voiles_hachures = [
        w for w in walls
        if w["class"] == "voile" and w["length_m"] > 5
        and abs(w["centerline"][0][0] - w["centerline"][1][0]) < 1.0
        and 205 < w["centerline"][0][0] < 220
    ]
    assert len(voiles_hachures) == 2
    for w in voiles_hachures:
        assert 0.13 <= w["thickness_m"] <= 0.30


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_aucun_mur_plus_epais_que_max():
    # le re-filtre post-fusion garantit qu'aucun agregat ne depasse
    # l'epaisseur max d'un mur reel (0.60 m par defaut)
    doc = fitz.open(PDF)
    walls = detect_page(doc[3])
    assert walls
    assert all(w["thickness_m"] <= 0.60 for w in walls)
