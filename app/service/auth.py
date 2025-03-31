from datetime import datetime, timedelta, timezone
from sqlmodel import Session, select
import jwt
from fastapi import Depends, HTTPException, status
from app.models.user import User, AccessToken
from app.service.db.postgres import engine

SECRET_KEY = "your_secret_key"
REFRESH_SECRET_KEY = "refresh_secret_key"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 7


def create_access_token(username: str) -> AccessToken:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": username, "exp": expire}
    encoded_jwt = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

    with Session(engine) as db:
        access_token = AccessToken(id=encoded_jwt, exp=expire, username=username)
        db.add(access_token)
        db.commit()

    return access_token


def create_refresh_token(username: str):
    expire = datetime.now(timezone.utc) + timedelta(days=7)
    payload = {"sub": username, "exp": expire}
    return jwt.encode(payload, REFRESH_SECRET_KEY, algorithm=ALGORITHM)


def create_access_token_from_refresh(refresh_token: str):
    payload = jwt.decode(refresh_token, REFRESH_SECRET_KEY, algorithms=[ALGORITHM])
    username = payload.get("sub")
    if not username:
        return None
    return create_access_token(username)
