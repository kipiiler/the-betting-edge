from fastapi import APIRouter, Depends, HTTPException

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register")
async def register():
    raise HTTPException(status_code=501, detail="Not implemented")

@router.post("/login")
async def login():
    raise HTTPException(status_code=501, detail="Not implemented")

@router.post("/logout")
async def logout():
    raise HTTPException(status_code=501, detail="Not implemented")