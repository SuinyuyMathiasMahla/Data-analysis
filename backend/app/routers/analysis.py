import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import owned_project
from ..models import DemographicTable, DescriptiveResult, Project, TestResult
from ..schemas import DemographicIn, DescriptiveIn, TestIn, TestOptionsIn
from ..services import charts as ch
from ..services import display as dsp
from ..services import reports as rp
from ..services import stats as sx
from ..services import workspace as ws
from ..services.common import clean, csv_safe

router = APIRouter(prefix="/api/projects/{project_id}", tags=["analysis"])


def _file(content: bytes, media: str, name: str):
    return Response(content=content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _slug(project):
    return "".join(c if c.isalnum() else "_" for c in project.name)[:40].strip("_") or "project"


# ============================================================ columns
@router.get("/columns")
def columns(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    df, meta = ws.analysis_frame(db, project)
    return {"columns": meta, "lists": ws.column_lists(meta), "n_rows": int(len(df))}


# ============================================================ descriptive
@router.get("/descriptive")
def get_descriptive(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    row = ws.latest(db, project, DescriptiveResult)
    ds = ws.dataset(db, project, "cleaned")
    avail = [m["name"] for m in (ds.columns if ds else []) if m["type"] in ("numeric", "categorical")]
    return {"result": row.results if row else None, "columns": row.columns if row else None,
            "stale": bool(row and row.data_version != project.data_version),
            "available_columns": avail, "data_version": project.data_version,
            "computed_at": row.created_at.isoformat() if row else None}


@router.put("/descriptive")
def put_descriptive(body: DescriptiveIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    df, meta = ws.analysis_frame(db, project)
    res = sx.descriptive(df, meta, body.columns)
    selected = [c["column"] for c in res["continuous"]] + [c["column"] for c in res["categorical"]]
    if not selected:
        raise HTTPException(422, "Select at least one numeric or categorical column.")
    db.query(DescriptiveResult).filter(DescriptiveResult.project_id == project.id).delete()
    db.add(DescriptiveResult(project_id=project.id, data_version=project.data_version, columns=selected, results=res))
    ws.touch(project)
    db.commit()
    return get_descriptive(project, db)


def _desc_chart(df, meta, column, cm):
    t = {m["name"]: m["type"] for m in meta}[column]
    return ch.render("histogram" if t == "numeric" else "bar", df, meta, column, None, {}, cm)


@router.get("/descriptive/chart")
def descriptive_chart(column: str, v: int | None = None, project: Project = Depends(owned_project),
                      db: Session = Depends(get_db)):
    df, meta = ws.analysis_frame(db, project)
    if column not in {m["name"] for m in meta if m["type"] in ("numeric", "categorical")}:
        raise HTTPException(404, "Column not found or not chartable.")
    cm = dict(ws.settings(project).get("color_map", {}))
    before = dict(cm)
    png, _ = _desc_chart(df, meta, column, cm)
    if cm != before:
        ws.save_settings(project, color_map=cm)
        db.commit()
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


# ============================================================ demographic
@router.get("/demographic")
def get_demographic(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    row = ws.latest(db, project, DemographicTable)
    ds = ws.dataset(db, project, "cleaned")
    return {"result": row.result if row else None, "config": row.config if row else None,
            "stale": bool(row and row.data_version != project.data_version),
            "columns": ds.columns if ds else [], "computed_at": row.created_at.isoformat() if row else None}


@router.put("/demographic")
def put_demographic(body: DemographicIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    df, meta = ws.analysis_frame(db, project)
    try:
        res = sx.demographic_table(df, meta, body.columns, body.group_var, body.split, body.alpha)
    except sx.StatsError as exc:
        raise HTTPException(422, str(exc))
    db.query(DemographicTable).filter(DemographicTable.project_id == project.id).delete()
    db.add(DemographicTable(project_id=project.id, data_version=project.data_version,
                            config=body.model_dump(), result=res))
    ws.touch(project)
    db.commit()
    return get_demographic(project, db)


@router.get("/demographic/export")
def export_demographic(fmt: str = Query("csv", pattern="^(csv|pdf|text)$"), project: Project = Depends(owned_project),
                       db: Session = Depends(get_db)):
    row = ws.latest(db, project, DemographicTable)
    if not row:
        raise HTTPException(404, "Generate the demographic table first.")
    blk = dsp.demographic_block(row.result)
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([csv_safe(h) for h in blk["header"]])
        for i, r in enumerate(blk["rows"]):
            w.writerow([csv_safe(("    " if i in blk["indent_rows"] and j == 0 else "") + c) for j, c in enumerate(r)])
        return _file(buf.getvalue().encode("utf-8-sig"), "text/csv", f"{_slug(project)}_table1.csv")
    if fmt == "text":
        lines = ["\t".join(blk["header"])]
        for i, r in enumerate(blk["rows"]):
            lines.append("\t".join([("    " if i in blk["indent_rows"] and j == 0 else "") + c for j, c in enumerate(r)]))
        return Response("\n".join(lines), media_type="text/plain; charset=utf-8")
    return _file(rp.simple_table_pdf(f"Demographic characteristics — {project.name}", blk), "application/pdf",
                 f"{_slug(project)}_table1.pdf")


# ============================================================ tests
def _test_json(t: TestResult, project, full=True):
    d = {"id": t.id, "created_at": t.created_at.isoformat(), "test_type": t.test_type,
         "label": t.result.get("label"), "family": t.result.get("family"), "dv": t.dv, "iv": t.iv,
         "alpha": t.alpha, "h0": t.h0, "h1": t.h1, "p_value": t.p_value,
         "decision": t.result.get("decision", {}).get("badge"),
         "significant": t.result.get("decision", {}).get("significant"),
         "statement": t.result.get("decision", {}).get("statement"),
         "stale": t.data_version != project.data_version, "n": t.result.get("n")}
    if full:
        d["result"] = t.result
        d["display"] = sx_display(t.result)
    return d


def sx_display(result):
    return clean(dsp.test_display(result))


@router.post("/tests/options")
def test_options(body: TestOptionsIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    df, meta = ws.analysis_frame(db, project)
    try:
        return clean(sx.test_options(df, meta, body.dv, body.iv))
    except sx.StatsError as exc:
        raise HTTPException(422, str(exc))


def _run_and_save(db, project, body: TestIn):
    df, meta = ws.analysis_frame(db, project)
    try:
        res = sx.run_test(df, meta, body.dv, body.iv, body.test, body.alpha, body.h0, body.h1, body.options)
    except sx.StatsError as exc:
        raise HTTPException(422, str(exc))
    t = TestResult(project_id=project.id, data_version=project.data_version, test_type=res["test"], dv=res["dv"],
                   iv=res["iv"], alpha=body.alpha, h0=res["h0"], h1=res["h1"], options=body.options, result=res,
                   decision=res["decision"]["code"], p_value=res["p_value"])
    db.add(t)
    ws.touch(project)
    db.commit()
    return t


@router.post("/tests", status_code=201)
def run_test(body: TestIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    return _test_json(_run_and_save(db, project, body), project)


@router.get("/tests")
def list_tests(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    rows = db.query(TestResult).filter(TestResult.project_id == project.id).order_by(TestResult.id.desc()).all()
    return [_test_json(t, project, full=False) for t in rows]


def _get_test(db, project, test_id):
    t = (db.query(TestResult).filter(TestResult.project_id == project.id, TestResult.id == test_id).first())
    if not t:
        raise HTTPException(404, "Test not found.")
    return t


@router.get("/tests/export")
def export_history(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    rows = db.query(TestResult).filter(TestResult.project_id == project.id).order_by(TestResult.id).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date run (UTC)", "Test", "Outcome variable", "Grouping/predictor variable", "H0", "H1", "alpha",
                "p-value", "Decision", "Result statement", "Current data"])
    for t in rows:
        d = t.result["decision"]
        w.writerow([csv_safe(x) for x in [t.created_at.strftime("%Y-%m-%d %H:%M"), t.result["label"], t.dv, t.iv, t.h0, t.h1,
                                          t.alpha, f"{t.p_value:.6g}", d["badge"], d["statement"],
                                          "yes" if t.data_version == project.data_version else "stale"]])
    return _file(buf.getvalue().encode("utf-8-sig"), "text/csv", f"{_slug(project)}_test_history.csv")


@router.get("/tests/{test_id}")
def get_test(test_id: int, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    return _test_json(_get_test(db, project, test_id), project)


@router.delete("/tests/{test_id}", status_code=204)
def delete_test(test_id: int, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    db.delete(_get_test(db, project, test_id))
    ws.touch(project)
    db.commit()


@router.post("/tests/{test_id}/rerun", status_code=201)
def rerun_test(test_id: int, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    old = _get_test(db, project, test_id)
    body = TestIn(dv=old.dv, iv=old.iv, test=old.test_type, alpha=old.alpha, h0=old.h0, h1=old.h1, options=old.options or {})
    return _test_json(_run_and_save(db, project, body), project)


@router.get("/tests/{test_id}/export")
def export_test(test_id: int, fmt: str = Query("pdf", pattern="^(pdf|docx)$"), project: Project = Depends(owned_project),
                db: Session = Depends(get_db)):
    t = _get_test(db, project, test_id)
    blocks = [("title", project.name)] + rp.test_blocks(1, {"result": t.result, "created_at": t.created_at})
    if fmt == "pdf":
        return _file(rp.build_pdf(blocks), "application/pdf", f"{_slug(project)}_test_{t.id}.pdf")
    return _file(rp.build_docx(blocks),
                 "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                 f"{_slug(project)}_test_{t.id}.docx")
