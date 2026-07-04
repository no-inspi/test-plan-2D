from pathlib import Path

import pytest

from dwgpipe import convert


def test_returns_existing_dxf_untouched(tmp_path):
    dxf = tmp_path / "already.dxf"
    dxf.write_text("dummy")
    out = convert.to_dxf(dxf, tmp_path / "out.dxf")
    assert Path(out) == dxf  # un DXF en entree est retourne tel quel


def test_missing_input_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        convert.to_dxf(tmp_path / "nope.dwg", tmp_path / "out.dxf")


def test_uses_odafc_for_dwg(tmp_path, monkeypatch):
    dwg = tmp_path / "plan.dwg"
    dwg.write_bytes(b"\x00")  # contenu factice
    out = tmp_path / "plan.dxf"

    calls = {}

    def fake_convert(src, dest, *, version="ACAD2018", audit=True):
        calls["src"] = str(src)
        calls["dest"] = str(dest)
        Path(dest).write_text("converted")

    monkeypatch.setattr(convert, "_odafc_convert", fake_convert)
    result = convert.to_dxf(dwg, out)
    assert Path(result) == out
    assert out.read_text() == "converted"
    assert calls["src"] == str(dwg)
