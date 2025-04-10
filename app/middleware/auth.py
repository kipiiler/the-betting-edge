# app/deps/auth_dep.py

from fastapi import Request, HTTPException, status, Depends
from sqlmodel import Session, select
from datetime import datetime

from app.service.db.postgres import engine
from app.models.user import User
from app.models.user import AccessToken

def get_token_from_header(request: Request) -> str:
    auth = request.headers.get("Authorization")
    if not auth or not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    return auth.split(" ")[1]


def get_current_user(request: Request) -> User:
    token_id = get_token_from_header(request)
    with Session(engine) as db:
        token = db.get(AccessToken, token_id)
        if not token:
            raise HTTPException(status_code=401, detail="Invalid or missing access token")
        if token.exp < datetime.now():
            db.delete(token)
            db.commit()
            raise HTTPException(status_code=401, detail="Access token expired")

        user = db.exec(select(User).where(User.username == token.username)).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user


def require_user(user: User = Depends(get_current_user)) -> User:
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user
