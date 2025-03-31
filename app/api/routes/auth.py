import jwt
from fastapi import APIRouter, Depends, HTTPException

from sqlmodel import Session, select

from app.middleware.auth_middleware import get_current_user
from app.models.user import User, AccessToken
from app.service.auth import create_access_token, create_refresh_token, create_access_token_from_refresh
from app.service.db.postgres import engine
from passlib.hash import bcrypt

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register")
async def register(new_user: User):
    with Session(engine) as db:
        user_exists = db.exec(select(User).where(User.username == new_user.username)).first()
        if user_exists:
            raise HTTPException(status_code=400, detail="Username already exists")

    try:
        new_user = User(username=new_user.username, password=bcrypt.hash(new_user.password))
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return {"message": "User created successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal Error: {e}")


@router.post("/login")
async def login(username: str, password: str):
    with Session(engine) as db:
        user = db.exec(select(User).where(User.username == username)).first()
    if not user or not user.verify_password(password):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token(username)
    refresh_token = create_refresh_token(username)
    return {"access_token": token.id, "refresh_token": refresh_token.id}


@router.post("/refresh")
async def refresh_token(refresh_token: str):
    try:
        new_token = create_access_token_from_refresh(refresh_token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Refresh token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    return {"access_token": new_token.id}


@router.post("/logout")
async def logout(user: dict = Depends(get_current_user)):
    with Session(engine) as db:
        tokens = db.exec(select(AccessToken).where(AccessToken.username == user.username))
        if tokens:
            for token in tokens:  # Mark token as revoked
                db.delete(token)
            db.commit()
            return {"message": "Logged out successfully"}
        raise HTTPException(status_code=404, detail="Token not found")
