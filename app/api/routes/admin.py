from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select, func
from app.models.user import User
from app.models.submission import Submission
from app.models.job import Job, JobType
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

@router.post("/toggle-admin/{target_username}")
def toggle_admin(target_username: str, user: User = Depends(require_admin), session: Session = Depends(get_session)):
    if target_username == user.username:
        raise HTTPException(status_code=400, detail="You cannot change your own admin status.")

    target_user = session.exec(select(User).where(User.username == target_username)).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    target_user.admin = not target_user.admin
    session.add(target_user)
    session.commit()
    session.refresh(target_user)
    return {"username": target_user.username, "admin": target_user.admin}

@router.get("/scaling-jobs")
def get_scaling_jobs(user: User = Depends(require_admin), session: Session = Depends(get_session)):
    res = session.exec(
        select(Job).where(Job.tag == JobType.SCALING)
    ).all()
    
    return res if res else []

@router.get("/sim-admin-jobs")
def get_sim_admin_jobs(user: User = Depends(require_admin), session: Session = Depends(get_session)):
    res = session.exec(
        select(Job).where(
            (Job.tag == JobType.SIM_ADMIN) | (Job.tag == None)
        )
    ).all()
    
    return res if res else [] 