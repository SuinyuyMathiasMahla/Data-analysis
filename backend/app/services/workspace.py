"""Glue between the database and the services. Every query here is scoped by project_id."""
import shutil
from datetime import datetime, timezone

import pandas as pd
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import (Chart, CleaningAction, Dataset, DemographicTable, DescriptiveResult, Project,
                      TestResult)
from . import cleaning as cl
from .datasets import load_frame, project_dir, save_frame, typed_frame

STEPS = [
    (1, "upload", "Upload data"), (2, "cleaning", "Data cleaning"), (3, "descriptive", "Descriptive analysis"),
    (4, "demographic", "Demographic table"), (5, "tests", "Inferential tests"),
    (6, "charts", "Visualizations"), (7, "export", "Export / report"),
]


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def touch(project: Project):
    project.updated_at = now()


def dataset(db: Session, project: Project, kind: str):
    return (db.query(Dataset).filter(Dataset.project_id == project.id, Dataset.kind == kind).first())


def actions(db: Session, project: Project):
    return (db.query(CleaningAction).filter(CleaningAction.project_id == project.id)
            .order_by(CleaningAction.seq).all())


def require_raw(db, project) -> Dataset:
    raw = dataset(db, project, "raw")
    if not raw:
        raise HTTPException(409, "Upload a dataset first.")
    return raw


def working_state(db, project):
    raw = require_raw(db, project)
    df = load_frame(raw.path)
    acts = actions(db, project)
    return cl.replay(df, raw.columns, acts), acts


def analysis_frame(db, project):
    """Typed dataframe + column meta of the FINALIZED cleaned snapshot."""
    ds = dataset(db, project, "cleaned")
    if not ds or not project.cleaning_finalized_at:
        raise HTTPException(409, "Finalize data cleaning (Step 2) before running analyses.")
    raw = load_frame(ds.path)
    return typed_frame(raw, ds.columns), ds.columns


def cleaning_dirty(db, project, acts=None):
    ds = dataset(db, project, "cleaned")
    acts = acts if acts is not None else actions(db, project)
    if not ds:
        return True
    return ds.actions_hash != cl.actions_hash(acts)


def finalize_cleaning(db, project):
    st, acts = working_state(db, project)
    snap_path = save_frame(project.id, "cleaned", st.df)
    project.data_version += 1
    project.cleaning_finalized_at = now()
    project.finalized = False
    ds = dataset(db, project, "cleaned")
    raw = dataset(db, project, "raw")
    if not ds:
        ds = Dataset(project_id=project.id, kind="cleaned", filename=raw.filename, path=snap_path)
        db.add(ds)
    ds.path = snap_path
    ds.n_rows, ds.n_cols = int(len(st.df)), int(len(st.df.columns))
    ds.columns = st.meta
    ds.actions_hash = cl.actions_hash(acts)
    ds.data_version = project.data_version
    ds.created_at = now()
    touch(project)
    return ds


def wipe_downstream(db, project):
    """Remove everything derived from the dataset (used on re-upload)."""
    for model in (CleaningAction, DescriptiveResult, DemographicTable, TestResult, Chart):
        db.query(model).filter(model.project_id == project.id).delete()
    db.query(Dataset).filter(Dataset.project_id == project.id).delete()
    d = project_dir(project.id)
    shutil.rmtree(d, ignore_errors=True)
    project.data_version += 1
    project.cleaning_finalized_at = None
    project.finalized = False
    project.last_exported_at = None
    project.settings = {k: v for k, v in (project.settings or {}).items() if k in ("color_map",)}


def settings(project) -> dict:
    return dict(project.settings or {})


def save_settings(project, **kw):
    s = settings(project)
    s.update(kw)
    project.settings = s  # reassign so SQLAlchemy sees the JSON change


# ------------------------------------------------------------------ workflow state
def latest(db, project, model):
    return (db.query(model).filter(model.project_id == project.id).order_by(model.id.desc()).first())


def workflow(db, project: Project) -> dict:
    raw = dataset(db, project, "raw")
    finalized = bool(project.cleaning_finalized_at)
    ver = project.data_version
    desc = latest(db, project, DescriptiveResult)
    demo = latest(db, project, DemographicTable)
    tests = db.query(TestResult).filter(TestResult.project_id == project.id).all()
    charts = db.query(Chart).filter(Chart.project_id == project.id).all()
    dirty = cleaning_dirty(db, project) if raw else False

    def stale_of(items):
        return any(i.data_version != ver for i in items)

    st = {
        "upload": {"complete": bool(raw), "stale": False, "locked": False},
        "cleaning": {"complete": finalized and not dirty, "stale": finalized and dirty, "locked": not raw,
                     "dirty": dirty},
        "descriptive": {"complete": bool(desc) and desc.data_version == ver, "stale": bool(desc) and desc.data_version != ver,
                        "locked": not finalized},
        "demographic": {"complete": bool(demo) and demo.data_version == ver, "stale": bool(demo) and demo.data_version != ver,
                        "locked": not finalized},
        "tests": {"complete": bool(tests) and not stale_of(tests), "stale": stale_of(tests), "locked": not finalized,
                  "count": len(tests)},
        "charts": {"complete": bool(charts) and not stale_of(charts), "stale": stale_of(charts), "locked": not finalized,
                   "count": len(charts)},
        "export": {"complete": project.last_exported_at is not None and project.exported_data_version == ver,
                   "stale": project.last_exported_at is not None and project.exported_data_version != ver,
                   "locked": not finalized},
    }
    steps = []
    for num, key, label in STEPS:
        steps.append({"number": num, "key": key, "label": label, **st[key]})
    # status badge
    analysed = any(st[k]["complete"] for k in ("descriptive", "demographic", "tests", "charts"))
    if project.finalized:
        badge = "Finalized"
    elif analysed:
        badge = "Analyzed"
    elif finalized and not dirty:
        badge = "Cleaned"
    else:
        badge = "Draft"
    labels = {"upload": "Dataset uploaded", "cleaning": "Cleaning done", "descriptive": "Descriptive analysis done",
              "demographic": "Demographic table done", "tests": "Tests run", "charts": "Charts created",
              "export": "Report exported"}
    last = "Project created"
    for s in steps:
        if s["complete"]:
            last = labels[s["key"]]
    if project.finalized:
        last = "Analysis complete"
    nxt = next((s["key"] for s in steps if not s["complete"] and not s["locked"]), "export")
    return {"steps": steps, "status": badge, "last_step": last, "next_step": nxt,
            "data_version": ver, "cleaning_finalized": finalized}


def project_json(db, project: Project, with_workflow=True):
    d = {"id": project.id, "name": project.name, "description": project.description,
         "research_question": project.research_question, "hypothesis": project.hypothesis,
         "created_at": project.created_at.isoformat(), "updated_at": project.updated_at.isoformat(),
         "finalized": project.finalized}
    if with_workflow:
        d["workflow"] = workflow(db, project)
        d["status"] = d["workflow"]["status"]
        d["last_step"] = d["workflow"]["last_step"]
    return d


def column_lists(meta):
    return {
        "numeric": [m["name"] for m in meta if m["type"] == "numeric"],
        "categorical": [m["name"] for m in meta if m["type"] == "categorical"],
        "date": [m["name"] for m in meta if m["type"] == "date"],
        "identifier": [m["name"] for m in meta if m["type"] == "identifier"],
    }
