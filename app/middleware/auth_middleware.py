from datetime import datetime
from email.header import Header

from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlmodel import Session, select
from app.models.user import User, AccessToken
from app.service.db.postgres import engine
import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError
from app.config.setting import settings

security = HTTPBearer()

async def get_current_user(authorization: str = Header(None)) -> User:
    print(f"Received Authorization Header: {authorization}")
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing authorization header")
    print(authorization + " x")

    try:
        scheme, token = authorization.split()
        if scheme.lower() != "bearer":
            raise ValueError
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid authorization header format")

    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=settings.ALGORITHM)
    except ExpiredSignatureError:
        with Session(engine) as db:
            expired_token = db.exec(select(AccessToken).where(AccessToken.id == token)).first()
            if token:
                db.delete(expired_token)
                db.commit()
        raise HTTPException(status_code=401, detail="Token has expired")
    except InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    with Session(engine) as db:
        if not db.exec(select(AccessToken).where(AccessToken.id == token)).first():
            raise HTTPException(status_code=401, detail="Invalid token")
        user = db.exec(select(User).where(User.username == username)).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user


async def is_admin(current_user: User = Depends(get_current_user)) -> bool:
    if not current_user.admin:
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return current_user.admin
