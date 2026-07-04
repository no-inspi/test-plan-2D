"""Conversion DWG -> DXF. ODA File Converter via ezdxf.addons.odafc.

ODA est un binaire externe (installation manuelle, voir README). En son
absence on tente LibreDWG (dwg2dxf). Un fichier .dxf en entree est retourne
tel quel (deja converti).
"""

import shutil
import subprocess
from pathlib import Path


class ConversionError(RuntimeError):
    pass


def _odafc_convert(src, dest, *, version="ACAD2018", audit=True):
    """Convertit via ezdxf.addons.odafc. Ecrit un DXF ASCII a `dest`."""
    from ezdxf.addons import odafc

    doc = odafc.readfile(str(src))
    doc.saveas(str(dest))


def _libredwg_convert(src, dest):
    exe = shutil.which("dwg2dxf")
    if not exe:
        return False
    result = subprocess.run(
        [exe, "-o", str(dest), str(src)],
        capture_output=True, text=True,
    )
    return result.returncode == 0 and Path(dest).is_file()


def to_dxf(src, dest):
    """Retourne le chemin du DXF exploitable pour `src`.

    - src .dxf  -> retourne src tel quel.
    - src .dwg  -> ODA d'abord, LibreDWG en secours ; leve ConversionError
      si les deux echouent (avec un message d'installation clair).
    """
    src = Path(src)
    dest = Path(dest)
    if not src.is_file():
        raise FileNotFoundError(f"fichier introuvable : {src}")
    if src.suffix.lower() == ".dxf":
        return src

    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        _odafc_convert(src, dest)
        if dest.is_file():
            return dest
    except Exception as exc:  # ODA absent ou en echec
        oda_error = exc
    else:
        oda_error = None

    if _libredwg_convert(src, dest):
        return dest

    raise ConversionError(
        "Conversion DWG->DXF impossible. Installez ODA File Converter "
        "(https://www.opendesign.com/guestfiles/oda_file_converter) ou "
        "LibreDWG (brew install libredwg). "
        f"Erreur ODA : {oda_error}"
    )
