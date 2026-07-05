"""Serveur FastAPI local de l'étage 2 (jalon 1 : voir et zoner).

create_app(folder) charge le workspace une fois et expose l'API sous /api.
project.json vit dans <folder>/.dwgpipe/. Sert aussi le viewer construit
(viewer/dist) à la racine s'il existe.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .overview import robust_bounds, cluster_bboxes
from .project import (DEFAULT_TAXONOMY, Project, add_zone, load_project,
                      save_project, set_calibration)
from .workspace import Workspace


class ZoneIn(BaseModel):
    name: str
    bbox: list


class HitIn(BaseModel):
    x: float
    y: float
    tol: float = 1.0


class CalibrationIn(BaseModel):
    p1: list | None = None
    p2: list | None = None
    real_m: float | None = None
    unit_scale: float | None = None


def create_app(folder):
    folder = Path(folder)
    workspace = Workspace.load(folder)
    if workspace.missing_xrefs:
        n = len(workspace.missing_xrefs)
        names = ", ".join(workspace.missing_xrefs)
        print(f"ATTENTION: {n} xref(s) introuvable(s): {names}")
    dwgpipe_dir = folder / ".dwgpipe"
    dwgpipe_dir.mkdir(exist_ok=True)
    project_path = dwgpipe_dir / "project.json"
    if not project_path.exists():
        save_project(Project(str(folder), [], list(DEFAULT_TAXONOMY),
                             unit_scale=workspace.prefill_scale), project_path)

    app = FastAPI()

    @app.get("/api/project")
    def get_project():
        proj = load_project(project_path)
        return {"source_dir": proj.source_dir,
                "taxonomy": proj.taxonomy,
                "zones": [{"id": z.id, "name": z.name, "bbox": z.bbox}
                          for z in proj.zones],
                "bounds": list(workspace.bounds()),
                "missing_xrefs": workspace.missing_xrefs,
                "unit_scale": proj.unit_scale,
                "insunits": workspace.insunits}

    @app.post("/api/zones")
    def create_zone(z: ZoneIn):
        zone = add_zone(project_path, z.name, z.bbox)
        return {"id": zone.id, "name": zone.name, "bbox": zone.bbox}

    @app.get("/api/zones/{zone_id}/entities")
    def zone_entities(zone_id: str):
        proj = load_project(project_path)
        zone = next((z for z in proj.zones if z.id == zone_id), None)
        if zone is None:
            raise HTTPException(status_code=404, detail="zone inconnue")
        return workspace.zone_payload(tuple(zone.bbox))

    @app.post("/api/hit")
    def hit(h: HitIn):
        return {"entity": workspace.hit(h.x, h.y, h.tol)}

    @app.get("/api/overview")
    def overview():
        return {"robust_bounds": list(robust_bounds(workspace._records)),
                "clusters": cluster_bboxes(workspace._records)}

    @app.post("/api/calibration")
    def calibration(c: CalibrationIn):
        if c.unit_scale is not None:
            proj = load_project(project_path)
            proj.unit_scale = c.unit_scale
            save_project(proj, project_path)
            return {"unit_scale": c.unit_scale}
        scale = set_calibration(project_path, c.p1, c.p2, c.real_m)
        return {"unit_scale": scale}

    dist = Path(__file__).resolve().parent.parent / "viewer" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="viewer")

    return app
