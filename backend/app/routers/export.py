import io
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import owned_project
from ..models import Chart, DemographicTable, DescriptiveResult, Project, TestResult
from ..schemas import ReportIn
from ..services import charts as ch
from ..services import datasets as dsv
from ..services import reports as rp
from ..services import workspace as ws
from ..services.common import csv_safe

router = APIRouter(prefix="/api/projects/{project_id}/export", tags=["export"])
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _slug(project):
    return "".join(c if c.isalnum() else "_" for c in project.name)[:40].strip("_") or "project"


@router.get("/dataset.csv")
def dataset_csv(source: str = Query("cleaned", pattern="^(cleaned|draft|raw)$"), project: Project = Depends(owned_project),
                db: Session = Depends(get_db)):
    raw = ws.require_raw(db, project)
    if source == "raw":
        df, meta = dsv.load_frame(raw.path), raw.columns
    elif source == "draft" or not ws.dataset(db, project, "cleaned"):
        st, _ = ws.working_state(db, project)
        df, meta = st.df, st.meta
    else:
        c = ws.dataset(db, project, "cleaned")
        df, meta = dsv.load_frame(c.path), c.columns
    types = dsv.meta_types(meta)
    out = df.copy()
    for col in out.columns:
        if types.get(col) != "numeric":
            out[col] = out[col].map(csv_safe)
    buf = io.StringIO()
    out.to_csv(buf, index=False)
    name = f"{_slug(project)}_{'cleaned' if source == 'cleaned' else source}.csv"
    return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/preview")
def preview(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    """What is available to put in the report, with staleness."""
    ver = project.data_version
    desc = ws.latest(db, project, DescriptiveResult)
    demo = ws.latest(db, project, DemographicTable)
    tests = db.query(TestResult).filter(TestResult.project_id == project.id).order_by(TestResult.id).all()
    charts = db.query(Chart).filter(Chart.project_id == project.id, Chart.include_in_report.is_(True)).all()
    return {
        "demographic": {"available": bool(demo), "stale": bool(demo and demo.data_version != ver)},
        "descriptive": {"available": bool(desc), "stale": bool(desc and desc.data_version != ver)},
        "tests": {"available": bool(tests), "count": len(tests),
                  "stale": any(t.data_version != ver for t in tests),
                  "items": [{"id": t.id, "label": t.result["label"], "dv": t.dv, "iv": t.iv,
                             "stale": t.data_version != ver} for t in tests]},
        "charts": {"available": bool(charts), "count": len(charts), "stale": any(c.data_version != ver for c in charts)},
    }


@router.post("/report")
def report(body: ReportIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    ws.analysis_frame(db, project)   # 409 if cleaning is not finalized
    ver = project.data_version
    sec = body.sections
    data, stale = {}, []
    if sec.get("demographic"):
        d = ws.latest(db, project, DemographicTable)
        if d:
            data["demographic"] = d.result
            if d.data_version != ver:
                stale.append("Demographic table")
    if sec.get("descriptive"):
        d = ws.latest(db, project, DescriptiveResult)
        if d:
            data["descriptive"] = d.results
            if d.data_version != ver:
                stale.append("Descriptive analysis")
    if sec.get("tests"):
        q = db.query(TestResult).filter(TestResult.project_id == project.id)
        if body.test_ids is not None:
            q = q.filter(TestResult.id.in_(body.test_ids))
        tests = q.order_by(TestResult.id).all()
        data["tests"] = [{"result": t.result, "created_at": t.created_at} for t in tests]
        if any(t.data_version != ver for t in tests):
            stale.append("Inferential tests")
    if sec.get("charts"):
        cs = (db.query(Chart).filter(Chart.project_id == project.id, Chart.include_in_report.is_(True))
              .order_by(Chart.id).all())
        data["charts"] = [(c.title, Path(c.path).read_bytes()) for c in cs if Path(c.path).exists()]
        if any(c.data_version != ver for c in cs):
            stale.append("Charts")
    if stale and not body.allow_stale:
        raise HTTPException(409, detail={"message": "Some sections were computed on an earlier version of the data.",
                                         "stale": stale})
    if sec.get("descriptive") and data.get("descriptive"):
        df, meta = ws.analysis_frame(db, project)
        cm = dict(ws.settings(project).get("color_map", {}))
        imgs = []
        for c in data["descriptive"]["continuous"] + data["descriptive"]["categorical"]:
            try:
                t = "histogram" if "mean" in c else "bar"
                png, title = ch.render(t, df, meta, c["column"], None, {}, cm)
                imgs.append((title, png))
            except ch.ChartError:
                continue
        data["descriptive_charts"] = imgs
        ws.save_settings(project, color_map=cm)
    blocks = rp.assemble(project, sec, data)
    if body.format == "pdf":
        content, media, ext = rp.build_pdf(blocks), "application/pdf", "pdf"
    else:
        content, media, ext = rp.build_docx(blocks), DOCX, "docx"
    project.last_exported_at = ws.now()
    project.exported_data_version = ver
    db.commit()
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{_slug(project)}_report.{ext}"'})
