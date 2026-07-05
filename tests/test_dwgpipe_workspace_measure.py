def test_measure_thickness_excludes_self(tmp_path):
    import ezdxf
    from dwgpipe.workspace import Workspace
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "VOILE"})
    msp.add_line((0, 0.2), (10, 0.2), dxfattribs={"layer": "VOILE"})
    doc.saveas(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    # prendre un record direct de la ligne du bas
    rec = next(r for r in ws._records
               if r.insert_ref is None and abs(r.points[0][1]) < 1e-9)
    d = ws.unit_descriptor(rec.source_file, rec.handle)
    is_insert, block, layer, seg = d
    assert is_insert is False and seg is not None
    t = ws.measure_thickness(layer, seg, rec.handle, rec.source_file)
    assert t is not None and abs(t - 0.2) < 1e-6   # PAS 0.0
