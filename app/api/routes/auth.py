from fastapi import APIRouter, Depends, HTTPException

from sqlmodel import Session, select
from app.models.user import User
from app.service.db.postgres import engine

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register")
async def register(new_user: User):
    # return {"message": "endpoint exists"}
    with Session(engine) as db:
        user_exists = db.exec(select(User).where(User.username == new_user.username)).first()
        if user_exists:
            raise HTTPException(status_code=400, detail="Username already exists")

        new_user = User(username=new_user.username, password=new_user.password)
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return {"message": "User created successfully"}


@router.post("/login")
async def login():
    raise HTTPException(status_code=501, detail="Not implemented")


@router.post("/logout")
async def logout():
    raise HTTPException(status_code=501, detail="Not implemented")
