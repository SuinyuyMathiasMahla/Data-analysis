from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import owned_project
from ..models import Chart, Project
from ..schemas import ChartIn, ChartPatch, ChartSuggestIn
from ..services import charts as ch
from ..services import workspace as ws
from ..services.datasets import project_dir

router = APIRouter(prefix="/api/projects/{project_id}/charts", tags=["charts"])


def _json(c: Chart, project):
    return {"id": c.id, "chart_type": c.chart_type, "title": c.title, "params": c.params,
            "include_in_report": c.include_in_report, "created_at": c.created_at.isoformat(),
            "stale": c.data_version != project.data_version}


def _get(db, project, cid):
    c = db.query(Chart).filter(Chart.project_id == project.id, Chart.id == cid).first()
    if not c:
        raise HTTPException(404, "Chart not found.")
    return c


def _render(db, project, chart_type, x, y, options):
    df, meta = ws.analysis_frame(db, project)
    for v in (x, y):
        if v is not None and v not in df.columns:
            raise HTTPException(422, f"Unknown column '{v}'.")
    cm = dict(ws.settings(project).get("color_map", {}))
    before = dict(cm)
    try:
        png, title = ch.render(chart_type, df, meta, x, y, options, cm)
    except ch.ChartError as exc:
        raise HTTPException(422, str(exc))
    if cm != before:
        ws.save_settings(project, color_map=cm)
    return png, title


@router.get("/meta")
def meta(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    df, m = ws.analysis_frame(db, project)
    return {"available_types": ch.available_types(m), "columns": m, "lists": ws.column_lists(m)}


@router.post("/suggest")
def suggest(body: ChartSuggestIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    df, m = ws.analysis_frame(db, project)
    try:
        types = ch.suggest(m, body.x, body.y)
    except ch.ChartError as exc:
        raise HTTPException(422, str(exc))
    avail = ch.available_types(m)
    return {"suggested": [t for t in types if t in avail], "all_available": avail}


@router.get("")
def list_charts(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    rows = db.query(Chart).filter(Chart.project_id == project.id).order_by(Chart.id.desc()).all()
    return [_json(c, project) for c in rows]


@router.post("", status_code=201)
def create_chart(body: ChartIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    png, title = _render(db, project, body.chart_type, body.x, body.y, body.options)
    c = Chart(project_id=project.id, data_version=project.data_version, chart_type=body.chart_type,
              params={"x": body.x, "y": body.y, "options": body.options}, title=title, path="")
    db.add(c)
    db.flush()
    d = project_dir(project.id) / "charts"
    d.mkdir(exist_ok=True)
    path = d / f"chart_{c.id}.png"
    path.write_bytes(png)
    c.path = str(path)
    ws.touch(project)
    db.commit()
    return _json(c, project)


@router.get("/{chart_id}/image")
def image(chart_id: int, download: bool = Query(False), project: Project = Depends(owned_project),
          db: Session = Depends(get_db)):
    c = _get(db, project, chart_id)
    p = Path(c.path)
    if not p.exists():
        raise HTTPException(404, "Chart image is missing; regenerate it.")
    headers = {"Cache-Control": "private, max-age=3600"}
    if download:
        name = "".join(ch_ if ch_.isalnum() else "_" for ch_ in c.title)[:60] or f"chart_{c.id}"
        headers["Content-Disposition"] = f'attachment; filename="{name}.png"'
    return Response(p.read_bytes(), media_type="image/png", headers=headers)


@router.post("/{chart_id}/rerun")
def regenerate(chart_id: int, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    c = _get(db, project, chart_id)
    p = c.params
    png, title = _render(db, project, c.chart_type, p["x"], p.get("y"), p.get("options", {}))
    Path(c.path).write_bytes(png)
    c.title, c.data_version = title, project.data_version
    ws.touch(project)
    db.commit()
    return _json(c, project)


@router.patch("/{chart_id}")
def patch(chart_id: int, body: ChartPatch, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    c = _get(db, project, chart_id)
    c.include_in_report = body.include_in_report
    db.commit()
    return _json(c, project)


@router.delete("/{chart_id}", status_code=204)
def delete(chart_id: int, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    c = _get(db, project, chart_id)
    Path(c.path).unlink(missing_ok=True)
    db.delete(c)
    ws.touch(project)
    db.commit()
