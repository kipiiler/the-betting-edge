from fastapi import APIRouter, Depends
from sqlmodel import Session, select, func
from app.models.user import User
from app.models.submission import Submission
from app.models.job import Job
from app.middleware.auth import require_admin
from app.service.db.postgres import engine

router = APIRouter(prefix="/admin", tags=["admin"])

def get_session():
    with Session(engine) as session:
        yield session

@router.get("/user-count")
def get_user_count(user: User = Depends(require_admin), session: Session = Depends(get_session)):
    return {"user_count": session.exec(select(func.count()).select_from(User)).one()}

@router.get("/job-count")
def get_job_count(user: User = Depends(require_admin), session: Session = Depends(get_session)):
    return {"job_count": session.exec(select(func.count()).select_from(Job)).one()}

@router.get("/submission-count")
def get_submission_count(user: User = Depends(require_admin), session: Session = Depends(get_session)):
    return {"submission_count": session.exec(select(func.count()).select_from(Submission)).one()}

@router.get("/users")
def get_users(user: User = Depends(require_admin), session: Session = Depends(get_session)):
    return session.exec(select(User)).all()

@router.get("/jobs")
def get_jobs(user: User = Depends(require_admin), session: Session = Depends(get_session)):
    return session.exec(select(Job)).all()