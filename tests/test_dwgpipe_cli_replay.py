import ezdxf
from dwgpipe.workspace import Workspace
from dwgpipe.classify import classify_features
from dwgpipe.ruleset import Ruleset, Rule


def _make_folder(tmp_path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    blk = doc.blocks.new("PORTE_90")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE_90", (5, 5), dxfattribs={"layer": "PORTES"})
    msp.add_blockref("PORTE_90", (7, 5), dxfattribs={"layer": "PORTES"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def test_replay_matches_expected_counts(tmp_path):
    folder = _make_folder(tmp_path)
    ws = Workspace.load(folder)
    ruleset = Ruleset(0, "p", [Rule("porte", "layer", ["PORTES"], {}, "learned")])
    res = classify_features(ws.assembly(), ruleset, unit_scale=1.0)
    assert res["metre"]["counts"]["porte"] == 2
