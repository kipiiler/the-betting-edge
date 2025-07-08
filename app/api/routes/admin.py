from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select, func
from app.models.user import User
from app.models.submission import Submission
from app.models.job import Job
from app.middleware.auth import require_user
from app.service.db.postgres import engine

router = APIRouter(prefix="/admin", tags=["admin"])

def get_session():
    with Session(engine) as session:
        yield session

@router.get("/user-count")
def get_user_count(user: User = Depends(require_user), session: Session = Depends(get_session)):
    if not user.admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return {"user_count": session.exec(select(func.count()).select_from(User)).one()}

@router.get("/job-count")
def get_job_count(user: User = Depends(require_user), session: Session = Depends(get_session)):
    if not user.admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return {"job_count": session.exec(select(func.count()).select_from(Job)).one()}

@router.get("/submission-count")
def get_submission_count(user: User = Depends(require_user), session: Session = Depends(get_session)):
    if not user.admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return {"submission_count": session.exec(select(func.count()).select_from(Submission)).one()}