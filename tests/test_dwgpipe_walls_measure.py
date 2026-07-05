from dwgpipe.walls import measure_pair_thickness


def test_measures_perpendicular_gap():
    seg = ((0, 0), (10, 0))
    candidates = [((0, 0.2), (10, 0.2)), ((0, 5), (10, 5))]
    t = measure_pair_thickness(seg, candidates)
    assert abs(t - 0.2) < 1e-6  # le plus proche parallèle


def test_no_parallel_returns_none():
    seg = ((0, 0), (10, 0))
    candidates = [((0, 0), (0, 10))]  # perpendiculaire
    assert measure_pair_thickness(seg, candidates) is None
