from dwgpipe.viewer_export import ModelBox, features_bbox


def test_features_bbox_covers_walls_and_markers():
    walls = [{"id": "w0", "class": "voile",
              "centerline": [[10, 20], [30, 20]], "thickness_m": 0.2,
              "length_m": 20.0, "polygon": []}]
    markers = [{"id": "m0", "class": "porte", "block_name": "P",
                "x": 40, "y": 25, "rotation": 0, "anonymous": False}]
    box = features_bbox(walls, markers, margin_ratio=0.0)
    assert isinstance(box, ModelBox)
    assert box.xmin == 10 and box.xmax == 40
    assert box.ymin == 20 and box.ymax == 25


def test_features_bbox_applies_margin():
    walls = [{"id": "w0", "class": "voile",
              "centerline": [[0, 0], [100, 0]], "thickness_m": 0.2,
              "length_m": 100.0, "polygon": []}]
    box = features_bbox(walls, [], margin_ratio=0.1)
    # marge de 10% de la largeur (100) = 10 sur X
    assert box.xmin == -10 and box.xmax == 110


def test_features_bbox_none_when_empty():
    assert features_bbox([], []) is None
