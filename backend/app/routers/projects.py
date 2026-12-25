import shutil

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, owned_project
from ..models import Project, User
from ..schemas import FinalizeIn, ProjectIn, ProjectPatch
from ..services import datasets as ds
from ..services import workspace as ws
from fastapi import HTTPException

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("")
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Project).filter(Project.user_id == user.id).order_by(Project.updated_at.desc()).all()
    return [ws.project_json(db, p) for p in rows]


@router.post("", status_code=201)
def create_project(body: ProjectIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = Project(user_id=user.id, name=body.name, description=body.description.strip(),
                research_question=body.research_question, hypothesis=body.hypothesis, settings={})
    db.add(p)
    db.commit()
    return ws.project_json(db, p)


@router.get("/{project_id}")
def get_project(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    return ws.project_json(db, project)


@router.patch("/{project_id}")
def update_project(body: ProjectPatch, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(project, k, v.strip())
    ws.touch(project)
    db.commit()
    return ws.project_json(db, project)


@router.delete("/{project_id}", status_code=204)
def delete_project(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    pid = project.id
    db.delete(project)
    db.commit()
    shutil.rmtree(ds.project_dir(pid), ignore_errors=True)


@router.post("/{project_id}/finalize")
def finalize_project(body: FinalizeIn, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    if body.finalized and not project.cleaning_finalized_at:
        raise HTTPException(409, "Finalize data cleaning first.")
    project.finalized = body.finalized
    ws.touch(project)
    db.commit()
    return ws.project_json(db, project)
