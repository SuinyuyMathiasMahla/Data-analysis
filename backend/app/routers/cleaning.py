import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import owned_project
from ..models import CleaningAction, Project
from ..schemas import ActionIn, ConfigIn, DecisionIn, FormulaIn
from ..services import cleaning as cl
from ..services import formula as fx
from ..services import workspace as ws
from ..services.common import clean
from ..services.datasets import meta_types

router = APIRouter(prefix="/api/projects/{project_id}/cleaning", tags=["cleaning"])


def _action_json(a: CleaningAction):
    return {"id": a.id, "seq": a.seq, "action_type": a.action_type, "params": a.params,
            "result": {k: v for k, v in (a.result or {}).items() if k != "flagged"},
            "summary": a.summary, "created_at": a.created_at.isoformat()}


def _persist(db, project, st, action_type, params):
    """Validate against the live draft state, then append to the audit log."""
    try:
        result, summary = cl.apply_action(st, action_type, params)
    except cl.ActionError as exc:
        raise HTTPException(422, str(exc))
    acts = ws.actions(db, project)
    seq = (acts[-1].seq + 1) if acts else 1
    a = CleaningAction(project_id=project.id, seq=seq, action_type=action_type, params=params,
                       result=clean(result), summary=summary)
    db.add(a)
    db.flush()
    return a


def _remap_settings(project, mapping):
    s = ws.settings(project)
    for key in ("valid_ranges", "units"):
        if key in s:
            s[key] = {mapping.get(c, c): v for c, v in s[key].items()}
    for r in s.get("logic_rules", []):
        r["if_col"] = mapping.get(r["if_col"], r["if_col"])
        r["then_col"] = mapping.get(r["then_col"], r["then_col"])
    project.settings = s


def _expand(st, settings, action_type, params):
    """Resolve 'apply to all similar issues' into explicit per-column actions."""
    types = st.types()
    if action_type == "impute" and params.get("columns") == "ALL":
        method = params.get("method")
        cols = [c for c in st.df.columns if st.df[c].isna().any()
                and ((types[c] == "numeric") if method in ("mean", "median") else types[c] in ("categorical",))]
        if not cols:
            raise HTTPException(422, "No columns with missing values match this method.")
        return [(action_type, {**params, "columns": cols})]
    if action_type == "set_missing_codes" and params.get("all_columns"):
        wanted = {str(c).strip().lower() for c in params.get("codes", [])}
        found = cl.find_placeholders(st)
        cols = [c for c, hits in found.items() if wanted & {h["value"].strip().lower() for h in hits}]
        if not cols:
            raise HTTPException(422, "These codes do not appear in any column.")
        return [(action_type, {"column": c, "codes": params["codes"]}) for c in cols]
    return [(action_type, params)]


@router.get("/report")
def report(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    st, acts = ws.working_state(db, project)
    rep = cl.build_report(st, ws.settings(project), acts)
    rep["summary"] = cl.summarise(acts)
    rep["config"] = {k: ws.settings(project).get(k, d) for k, d in
                     (("valid_ranges", {}), ("units", {}), ("logic_rules", []))}
    rep["n_actions"] = len(acts)
    rep["dirty"] = ws.cleaning_dirty(db, project, acts)
    rep["finalized"] = bool(project.cleaning_finalized_at)
    rep["finalized_at"] = project.cleaning_finalized_at.isoformat() if project.cleaning_finalized_at else None
    rep["raw_rows"] = ws.require_raw(db, project).n_rows
    return clean(rep)


@router.get("/actions")
def list_actions(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    return [_action_json(a) for a in ws.actions(db, project)]


@router.put("/config")
def put_config(body: ConfigIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    st, _ = ws.working_state(db, project)
    cols, types = set(st.df.columns), st.types()
    updates = {}
    if body.valid_ranges is not None:
        rng = {}
        for c, v in body.valid_ranges.items():
            if c not in cols or types[c] != "numeric":
                raise HTTPException(422, f"'{c}' is not a numeric column.")
            lo, hi = v.get("min"), v.get("max")
            if lo is not None and hi is not None and lo > hi:
                raise HTTPException(422, f"Minimum is greater than maximum for '{c}'.")
            if lo is not None or hi is not None:
                rng[c] = {"min": lo, "max": hi}
        updates["valid_ranges"] = rng
    if body.units is not None:
        units = {}
        for c, v in body.units.items():
            if c not in cols or types[c] != "numeric":
                raise HTTPException(422, f"'{c}' is not a numeric column.")
            if str(v.get("unit", "")).strip():
                units[c] = {"unit": str(v["unit"]).strip()}
        updates["units"] = units
    if body.logic_rules is not None:
        rules = []
        for r in body.logic_rules:
            for k in ("if_col", "if_op", "if_value", "then_col", "then_op", "then_value"):
                if k not in r or r[k] in (None, ""):
                    raise HTTPException(422, f"Rule is missing '{k}'.")
            if r["if_col"] not in cols or r["then_col"] not in cols:
                raise HTTPException(422, "Rule refers to an unknown column.")
            if r["if_op"] not in ("=", "!=", ">", ">=", "<", "<=") or r["then_op"] not in ("=", "!=", ">", ">=", "<", "<="):
                raise HTTPException(422, "Unsupported operator.")
            rules.append({**{k: r[k] for k in ("if_col", "if_op", "if_value", "then_col", "then_op", "then_value")},
                          "id": r.get("id") or uuid.uuid4().hex[:8]})
        updates["logic_rules"] = rules
    ws.save_settings(project, **updates)
    ws.touch(project)
    db.commit()
    return {"ok": True, "config": {k: ws.settings(project).get(k) for k in ("valid_ranges", "units", "logic_rules")}}


@router.post("/formula/preview")
def formula_preview(body: FormulaIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    st, _ = ws.working_state(db, project)
    numeric = [c for c, t in st.types().items() if t == "numeric"]
    try:
        s = fx.evaluate(body.formula, st.typed(), numeric)
    except fx.FormulaError as exc:
        raise HTTPException(422, str(exc))
    return clean({"ok": True, "valid": int(s.notna().sum()), "total": int(len(s)),
                  "sample": [{"rid": int(r), "value": v} for r, v in s.head(5).items()]})


@router.post("/actions", status_code=201)
def add_action(body: ActionIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    st, _ = ws.working_state(db, project)
    created = []
    for atype, params in _expand(st, ws.settings(project), body.action_type, body.params):
        if atype == "rename_columns":
            _remap_settings(project, params.get("mapping", {}))
        created.append(_persist(db, project, st, atype, params))
    ws.touch(project)
    db.commit()
    return {"actions": [_action_json(a) for a in created]}


@router.post("/decisions", status_code=201)
def decide(body: DecisionIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    """Per-value (or bulk 'apply to all similar') decisions on flagged values."""
    st, _ = ws.working_state(db, project)
    settings = ws.settings(project)
    plan = []   # (action_type, params)
    kind = body.kind

    def flagged():
        if kind == "range":
            return {c: [i["rid"] for i in items] for c, items in cl.flag_ranges(st, settings).items()}
        if kind == "outlier":
            return {c: [i["rid"] for i in v["items"]] for c, v in cl.flag_outliers(st).items()}
        if kind == "unit":
            return cl.flag_units(st, settings)
        raise HTTPException(422, "Unsupported")

    if kind == "logic":
        rules = [r for r in cl.flag_logic(st, settings) if r["rule"]["id"] == body.rule_id]
        if not rules:
            raise HTTPException(404, "Rule not found.")
        rids = rules[0]["all_rids"] if body.row_ids == "all" else body.row_ids
        if body.decision == "keep":
            plan.append(("mark_reviewed", {"column": body.rule_id, "kind": "logic", "row_ids": rids}))
        elif body.decision == "exclude":
            plan.append(("exclude_rows", {"row_ids": rids, "reason": "logic"}))
        elif body.decision == "edit":
            col = rules[0]["rule"]["then_col"]
            plan.append(("edit_value", {"column": col, "edits": body.edits or [], "reason": "logic"}))
        else:
            raise HTTPException(422, "Invalid decision for a logic rule.")
    elif kind == "unit":
        if body.decision != "rescale":
            raise HTTPException(422, "Unit issues are resolved by rescaling.")
        flags = flagged()
        for col, v in flags.items():
            if body.column and col != body.column:
                continue
            by_factor = {}
            for it in v["items"]:
                if body.row_ids == "all" or it["rid"] in body.row_ids:
                    by_factor.setdefault(it["factor"], []).append(it["rid"])
            for factor, rids in by_factor.items():
                plan.append(("rescale", {"column": col, "row_ids": rids, "factor": factor}))
    else:
        flags = flagged()
        for col, rids in flags.items():
            if body.column and col != body.column:
                continue
            chosen = rids if body.row_ids == "all" else [r for r in rids if r in body.row_ids]
            if not chosen:
                continue
            if body.decision == "keep":
                plan.append(("mark_reviewed", {"column": col, "kind": kind, "row_ids": chosen}))
            elif body.decision == "exclude":
                plan.append(("exclude_rows", {"row_ids": chosen, "reason": kind}))
            elif body.decision == "edit":
                edits = [e for e in (body.edits or []) if int(e["rid"]) in chosen]
                if edits:
                    plan.append(("edit_value", {"column": col, "edits": edits, "reason": kind}))
    if not plan:
        raise HTTPException(422, "Nothing to apply for this decision.")
    created = []
    for atype, params in plan:
        created.append(_persist(db, project, st, atype, params))
    ws.touch(project)
    db.commit()
    return {"actions": [_action_json(a) for a in created]}


@router.delete("/actions/last")
def undo_last(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    acts = ws.actions(db, project)
    if not acts:
        raise HTTPException(409, "Nothing to undo.")
    db.delete(acts[-1])
    ws.touch(project)
    db.commit()
    return {"ok": True}


@router.delete("/actions")
def reset_all(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    """Revert the draft to the original upload (raw data is never modified)."""
    ws.require_raw(db, project)
    db.query(CleaningAction).filter(CleaningAction.project_id == project.id).delete()
    s = ws.settings(project)
    project.settings = {k: v for k, v in s.items() if k == "color_map"}
    ws.touch(project)
    db.commit()
    return {"ok": True}


@router.post("/finalize")
def finalize(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    ws.require_raw(db, project)
    ds = ws.finalize_cleaning(db, project)
    acts = ws.actions(db, project)
    db.commit()
    return {"ok": True, "n_rows": ds.n_rows, "n_cols": ds.n_cols, "summary": cl.summarise(acts),
            "data_version": project.data_version}
