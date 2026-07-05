"""Serveur FastAPI local de l'étage 2 (jalon 1 : voir et zoner).

create_app(folder) charge le workspace une fois et expose l'API sous /api.
project.json vit dans <folder>/.dwgpipe/. Sert aussi le viewer construit
(viewer/dist) à la racine s'il existe.
"""

from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .classify import classify_features
from .overview import robust_bounds, cluster_bboxes
from .project import (DEFAULT_TAXONOMY, Project, add_zone, load_project,
                      save_project, set_calibration)
from .ruleset import Ruleset
from .teach import Example, synthesize
from .teach_store import (add_counter_example, add_example, load_examples,
                          write_ruleset)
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


class TeachIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    zone_id: str
    class_name: str = Field(alias="class")
    ref: dict
    kind: str = "example"   # "example" | "counter"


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

    def _descriptors(stored, unit_scale):
        out = []
        for item in stored:
            ref = item["ref"]
            d = workspace.unit_descriptor(ref["file"], ref["handle"])
            if d is None:
                continue  # ref non résolue (session différente) -> ignorée
            is_insert, block, layer, seg = d
            thickness_m = None
            if not is_insert and seg is not None and unit_scale:
                t = workspace.measure_thickness(layer, seg,
                                                ref["handle"], ref["file"])
                thickness_m = t * unit_scale if t is not None else None
            out.append(Example(ref=ref, class_name=item["class"],
                               is_insert=is_insert, block=block, layer=layer,
                               thickness_m=thickness_m))
        return out

    def _synthesize_current(proj):
        ex_raw, ct_raw = load_examples(dwgpipe_dir)
        exs = _descriptors(ex_raw, proj.unit_scale)
        counters = _descriptors(ct_raw, proj.unit_scale)
        return synthesize(exs, counters, proj.taxonomy)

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
        else:
            set_calibration(project_path, c.p1, c.p2, c.real_m)
        proj = load_project(project_path)
        syn = _synthesize_current(proj)
        write_ruleset(dwgpipe_dir, Ruleset(0, str(folder), syn.rules),
                      datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S"))
        return {"unit_scale": proj.unit_scale}

    @app.post("/api/teach")
    def teach(t: TeachIn):
        proj = load_project(project_path)
        zone = next((z for z in proj.zones if z.id == t.zone_id), None)
        if zone is None:
            raise HTTPException(status_code=404, detail="zone inconnue")
        if t.kind == "counter":
            add_counter_example(dwgpipe_dir, t.ref, t.class_name)
        else:
            add_example(dwgpipe_dir, t.ref, t.class_name)
        syn = _synthesize_current(proj)
        ruleset = Ruleset(0, str(folder), syn.rules)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
        write_ruleset(dwgpipe_dir, ruleset, stamp)
        result = classify_features(workspace.assembly(), ruleset,
                                   proj.unit_scale or 1.0, tuple(zone.bbox))
        return {"walls": result["walls"], "markers": result["markers"],
                "metre": result["metre"], "unresolved": syn.unresolved,
                "conflicts": syn.conflicts,
                "calibration_required": proj.unit_scale is None}

    @app.get("/api/zones/{zone_id}/classified")
    def classified(zone_id: str):
        proj = load_project(project_path)
        zone = next((z for z in proj.zones if z.id == zone_id), None)
        if zone is None:
            raise HTTPException(status_code=404, detail="zone inconnue")
        syn = _synthesize_current(proj)
        ruleset = Ruleset(0, str(folder), syn.rules)
        result = classify_features(workspace.assembly(), ruleset,
                                   proj.unit_scale or 1.0, tuple(zone.bbox))
        return {"walls": result["walls"], "markers": result["markers"],
                "metre": result["metre"], "unresolved": syn.unresolved,
                "conflicts": syn.conflicts,
                "calibration_required": proj.unit_scale is None}

    dist = Path(__file__).resolve().parent.parent / "viewer" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="viewer")

    return app
