import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import owned_project
from ..models import CleaningAction, Dataset, Project
from ..schemas import TypeIn
from ..services import cleaning as cl
from ..services import datasets as dsv
from ..services import workspace as ws
from ..services.common import clean

router = APIRouter(prefix="/api/projects/{project_id}/dataset", tags=["dataset"])


def _info(db, project, raw):
    st, acts = ws.working_state(db, project)
    return {"filename": raw.filename, "n_rows_raw": raw.n_rows, "n_cols_raw": raw.n_cols,
            "n_rows": int(len(st.df)), "n_cols": int(len(st.df.columns)),
            "columns": st.meta, "uploaded_at": raw.created_at.isoformat(),
            "cleaning_finalized": bool(project.cleaning_finalized_at)}


@router.post("", status_code=201)
async def upload(file: UploadFile = File(...), replace: bool = Query(False),
                 project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    existing = ws.dataset(db, project, "raw")
    if existing and not replace:
        raise HTTPException(409, "This project already has a dataset. Replacing it deletes its cleaning history "
                                 "and all results. Confirm to continue.")
    content = await file.read()
    try:
        df = dsv.read_upload(file.filename or "upload.csv", content)
    except dsv.DatasetError as exc:
        raise HTTPException(422, str(exc))
    if existing:
        ws.wipe_downstream(db, project)
        db.flush()
    path = dsv.save_frame(project.id, "raw", df)
    raw = Dataset(project_id=project.id, kind="raw", filename=file.filename or "upload", path=path,
                  n_rows=int(len(df)), n_cols=int(len(df.columns)), columns=dsv.detect_types(df),
                  data_version=project.data_version)
    db.add(raw)
    ws.touch(project)
    db.commit()
    return _info(db, project, raw)


@router.get("")
def info(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    raw = ws.dataset(db, project, "raw")
    if not raw:
        return None
    return _info(db, project, raw)


@router.put("/types")
def set_type(body: TypeIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    ws.require_raw(db, project)
    st, acts = ws.working_state(db, project)
    if body.column not in st.df.columns:
        raise HTTPException(404, "Column not found.")
    # one set_type action per column: replace any earlier one
    for a in acts:
        if a.action_type == "set_type" and a.params.get("column") == body.column:
            db.delete(a)
    db.flush()
    acts = ws.actions(db, project)
    seq = (acts[-1].seq + 1) if acts else 1
    db.add(CleaningAction(project_id=project.id, seq=seq, action_type="set_type",
                          params={"column": body.column, "type": body.type},
                          result={"types_changed": 1}, summary=f"Set column '{body.column}' type to {body.type}"))
    ws.touch(project)
    db.commit()
    return _info(db, project, ws.dataset(db, project, "raw"))


@router.get("/rows")
def rows(source: str = Query("draft", pattern="^(raw|draft|cleaned)$"), offset: int = Query(0, ge=0),
         limit: int = Query(20, ge=1, le=200), sort: str | None = None, dir: str = Query("asc", pattern="^(asc|desc)$"),
         project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    raw = ws.require_raw(db, project)
    if source == "raw":
        df, meta = dsv.load_frame(raw.path), raw.columns
    elif source == "cleaned":
        c = ws.dataset(db, project, "cleaned")
        if not c:
            raise HTTPException(409, "No finalized cleaned dataset yet.")
        df, meta = dsv.load_frame(c.path), c.columns
    else:
        st, _ = ws.working_state(db, project)
        df, meta = st.df, st.meta
    total = len(df)
    if sort:
        if sort not in df.columns:
            raise HTTPException(422, "Unknown sort column.")
        t = dsv.meta_types(meta).get(sort)
        key = (dsv.to_numeric(df[sort]) if t == "numeric" else dsv.to_datetime(df[sort]) if t == "date" else df[sort])
        order = key.sort_values(ascending=(dir == "asc"), na_position="last", kind="mergesort").index
        df = df.loc[order]
    page = df.iloc[offset: offset + limit]
    data = [{"_rid": int(rid), **{c: (None if pd.isna(v) else v) for c, v in row.items()}}
            for rid, row in page.iterrows()]
    return clean({"total": int(total), "offset": offset, "limit": limit,
                  "columns": [m["name"] for m in meta], "types": dsv.meta_types(meta), "rows": data})
