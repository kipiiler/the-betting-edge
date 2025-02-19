from fastapi import APIRouter, Depends, HTTPException

from sqlmodel import Session, select
from app.models.user import User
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
async def login():
    raise HTTPException(status_code=501, detail="Not implemented")


@router.post("/logout")
async def logout():
    raise HTTPException(status_code=501, detail="Not implemented")
