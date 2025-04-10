from fastapi import APIRouter, Depends

from app.middleware.auth import require_admin, require_user

router =  APIRouter(prefix="/user", tags=["user"])

@router.get("/me")
def get_my_info(user = Depends(require_user)):
    return {
        "username": user.username,
        "admin": user.admin
    }

@router.get("/admin-only")
def dangerous_action(user = Depends(require_admin)):
    return {"message": f"Admin action allowed for {user.username}"}