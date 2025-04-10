from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select
from passlib.hash import bcrypt
from datetime import datetime, timedelta
from typing import Optional

from app.models.user import User, UserLogin, UserSignup, UserMetadata
from app.models.user import AccessToken
from app.service.db.postgres import engine

import uuid

router = APIRouter(prefix="/auth", tags=["auth"])


def create_access_token(username: str) -> AccessToken:
    return AccessToken(
        id=str(uuid.uuid4()),
        exp=datetime.now() + timedelta(days=1),
        username=username
    )


def get_token_from_header(request: Request) -> str:
    auth = request.headers.get("Authorization")
    if not auth or not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    return auth.split(" ")[1]


@router.post("/register")
async def register(creds: UserSignup):
    with Session(engine) as db:
        user_exists = db.exec(select(User).where(User.username == creds.username)).first()
        if user_exists:
            raise HTTPException(status_code=400, detail="Username already exists")

        user = User(
            username=creds.username,
            password=bcrypt.hash(creds.password),
            email=creds.email,
            admin=False,
            name=creds.name,
            github=creds.github,
            discord_id=creds.discord_id,
            about=creds.about,
        )
        db.add(user)

        token = create_access_token(user.username)
        db.add(token)
        db.commit()
        return {"access_token": token.id}


@router.post("/login")
async def login(creds: UserLogin):
    with Session(engine) as db:
        user = db.exec(select(User).where(User.username == creds.username)).first()
        if not user or not bcrypt.verify(creds.password, user.password):
            raise HTTPException(status_code=401, detail="Invalid credentials")

        token = create_access_token(user.username)
        db.add(token)
        db.commit()
        return {"access_token": token.id}


@router.get("/whoami")
async def whoami(request: Request):
    token_id = get_token_from_header(request)
    with Session(engine) as db:
        token = db.get(AccessToken, token_id)
        if not token:
            raise HTTPException(status_code=401, detail="Invalid token")

        if token.exp < datetime.now():
            db.delete(token)
            db.commit()
            raise HTTPException(status_code=401, detail="Token expired")

        user = db.exec(select(User).where(User.username == token.username)).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        return UserMetadata(
            username=user.username,
            name=user.name,
            github=user.github,
            discord_id=user.discord_id,
            about=user.about,
            admin=user.admin
        )


@router.post("/logout")
async def logout(request: Request):
    token_id = get_token_from_header(request)
    with Session(engine) as db:
        token = db.get(AccessToken, token_id)
        if token:
            db.delete(token)
            db.commit()
    return {"message": "Logged out successfully"}
