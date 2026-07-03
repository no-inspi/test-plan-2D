import pytest

from detector.calibrate import classify, pt_to_m


def test_pt_to_m_scale_300():
    # 1 pt = 25.4/72 mm papier ; x300 => 0.10583 m
    assert pt_to_m(1.0, scale=300) == pytest.approx(0.10583, abs=1e-4)


def test_pt_to_m_trame_270():
    # la trame de 2.70 m du plan fait 25.51 pt
    assert pt_to_m(25.51, scale=300) == pytest.approx(2.70, abs=0.01)


def test_pt_to_m_default_scale_is_300():
    assert pt_to_m(1.0) == pytest.approx(pt_to_m(1.0, scale=300))


def test_classify_voile_et_cloison():
    assert classify(0.18) == "voile"
    assert classify(0.07) == "cloison"
    assert classify(0.13) == "voile"  # seuil inclus
    assert classify(0.20, voile_min_thickness=0.25) == "cloison"
