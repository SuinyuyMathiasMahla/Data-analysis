from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import COOKIE_NAME
from .db import get_db
from .models import Project, User
from .security import decode_token


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:]
    uid = decode_token(token) if token else None
    user = db.get(User, uid) if uid else None
    if not user:
        raise HTTPException(401, "Not authenticated")
    return user


def owned_project(project_id: int, user: User = Depends(current_user),
                  db: Session = Depends(get_db)) -> Project:
    """Resolve a project ONLY through its owner. Foreign projects look like 404s."""
    project = (db.query(Project)
               .filter(Project.id == project_id, Project.user_id == user.id)
               .first())
    if not project:
        raise HTTPException(404, "Project not found")
    return project
