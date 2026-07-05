from dwgpipe.overview import robust_bounds, cluster_bboxes


class _Rec:
    def __init__(self, bbox):
        self.bbox = bbox


def _amas(cx, cy, n, spread=1.0):
    # n petits records autour de (cx,cy)
    out = []
    for i in range(n):
        x = cx + (i % 5) * spread
        y = cy + (i // 5) * spread
        out.append(_Rec((x, y, x + 0.2, y + 0.2)))
    return out


def test_robust_bounds_ignore_outlier():
    recs = _amas(0, 0, 40) + [_Rec((1e8, 1e8, 1e8 + 1, 1e8 + 1))]
    x0, y0, x1, y1 = robust_bounds(recs)
    assert x1 < 1000  # l'outlier à 1e8 est écarté par les percentiles


def test_cluster_two_amas_plus_outlier():
    recs = _amas(0, 0, 40) + _amas(500, 500, 40) + [_Rec((5000, 5000, 5001, 5001))]
    clusters = cluster_bboxes(recs)
    # au moins deux gros amas séparés
    big = [c for c in clusters if c["count"] >= 20]
    assert len(big) >= 2
    # chaque cluster porte bbox/count/label
    for c in clusters:
        assert len(c["bbox"]) == 4 and c["count"] >= 1 and c["label"]
