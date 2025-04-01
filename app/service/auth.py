from datetime import datetime, timedelta, timezone
from sqlmodel import Session, select
import jwt
from app.models.user import User, AccessToken
from app.service.db.postgres import engine
from app.config.setting import settings

ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 7


def create_access_token(username: str) -> AccessToken:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": username, "exp": expire}
    encoded_jwt = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    with Session(engine) as db:
        access_token = AccessToken(id=encoded_jwt, exp=expire, username=username)
        db.add(access_token)
        db.commit()
        db.refresh(access_token)

    return access_token