from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlmodel import Session, select
from app.models.user import User, AccessToken
from app.service.db.postgres import engine
import jwt
from app.config import SECRET_KEY, ALGORITHM

security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> User:
    token = credentials.credentials
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    username =  payload.get("sub")  # Extract username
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
