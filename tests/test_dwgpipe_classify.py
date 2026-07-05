import ezdxf
from dwgpipe.classify import classify_features
from dwgpipe.ruleset import Ruleset, Rule


def _msp_with_door_and_wall():
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    blk = doc.blocks.new("PORTE")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE", (5, 5), dxfattribs={"layer": "PORTES"})
    # un voile : deux lignes parallèles écartées de 0.2 sur calque MUR
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "MUR"})
    msp.add_line((0, 0.2), (10, 0.2), dxfattribs={"layer": "MUR"})
    return msp


def test_classify_counts_blocks_and_walls():
    msp = _msp_with_door_and_wall()
    ruleset = Ruleset(0, "p", [
        Rule("porte", "layer", ["PORTES"], {}, "learned"),
        Rule("voile", "layer", ["MUR"], {"min_thickness_m": 0.1}, "learned"),
    ])
    res = classify_features(msp, ruleset, unit_scale=1.0)
    assert res["metre"]["counts"].get("porte") == 1
    assert res["metre"]["voile_ml"] > 0
    assert isinstance(res["walls"], list) and isinstance(res["markers"], list)


def test_classify_filters_to_bbox():
    msp = _msp_with_door_and_wall()
    ruleset = Ruleset(0, "p", [Rule("porte", "layer", ["PORTES"], {}, "learned")])
    # bbox loin de la porte (5,5)
    res = classify_features(msp, ruleset, unit_scale=1.0, bbox=(100, 100, 200, 200))
    assert res["metre"]["counts"].get("porte", 0) == 0
