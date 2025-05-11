from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select
from typing import List, Optional

from app.models.user import User, UserMetadata
from app.models.submission import Submission
from app.models.leaderboard import LeaderBoard
from app.middleware.auth import require_user
from app.service.db.postgres import engine

router = APIRouter(prefix="/profile", tags=["profile"])

def get_session():
    with Session(engine) as session:
        yield session

@router.get("/{username}", response_model=UserMetadata)
def get_public_profile(username: str, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.username == username)).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserMetadata(
        username=user.username,
        name=user.name,
        github=user.github,
        discord_username=user.discord_username,
        about=user.about,
        admin=user.admin
    )


@router.get("/", response_model=dict)
def get_own_profile(user: User = Depends(require_user), session: Session = Depends(get_session)):
    # user and user submmission history (own profile)
    submissions = session.exec(select(Submission).where(Submission.username == user.username)).all()

    return {
        "profile": {
            "username": user.username,
            "email": user.email,
            "name": user.name,
            "github": user.github,
            "discord_username": user.discord_username,
            "about": user.about,
            "admin": user.admin
        },
        "submissions": submissions
    }