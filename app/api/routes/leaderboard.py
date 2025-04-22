from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlmodel import Session, select
from app.models.leaderboard import LeaderBoard, LeaderBoardTopEntry
from app.models.user import User
from app.service.db.postgres import engine
from app.middleware.auth import require_user, require_admin
from typing import List

class AddEntryResponse(BaseModel):
    message: str
    entry: LeaderBoard
    status_code: int
    username: str

class RemoveEntryResponse(BaseModel):
    message: str
    status_code: int

class TopNResponse(BaseModel):
    message: str
    top_entries: List[LeaderBoardTopEntry]
    status_code: int

router = APIRouter(prefix="/leaderboard", tags=["leaderboard"])

@router.post("/add", response_model=AddEntryResponse, status_code=status.HTTP_200_OK)
def add_leaderboard_entry(score: int, 
                          _ = Depends(require_admin)):
    
    # check if the username is valid
    with Session(engine) as session:
        query = select(User).where(User.username == user.username)
        user = session.exec(query).first()

        if not user:
            raise HTTPException(status_code=400, detail="Invalid username")

    with Session(engine) as session:
        new_entry = LeaderBoard(username=user.username, score=score)
        session.add(new_entry)
        session.commit()
        session.refresh(new_entry)
        return {"message": "Leaderboard entry added", "entry": new_entry, "status_code": status.HTTP_200_OK}

@router.delete("/remove/{entry_id}", response_model=RemoveEntryResponse, status_code=status.HTTP_200_OK)
def remove_leaderboard_entry(entry_id: str, user = Depends(require_user)):
    with Session(engine) as session:
        entry = session.get(LeaderBoard, entry_id)
        if not entry:
            raise HTTPException(status_code=404, detail="Leaderboard entry not found")
        if entry.username != user.username:
            raise HTTPException(status_code=403, detail="You can only remove your own entries")
        
        session.delete(entry)
        session.commit()
        return {"message": f"Leaderboard entry {entry_id} removed", "status_code": status.HTTP_200_OK}
    
@router.get("/top/{n}", response_model=TopNResponse, status_code=status.HTTP_200_OK)
def get_top_n(n: int):
    with Session(engine) as session:
        query = select(LeaderBoard).order_by(LeaderBoard.score.desc()).limit(n)
        top_n_entries = session.exec(query).all()
        
        return {"message": f"Top {n} leaderboard entries retrieved successfully", 
                "top_entries": top_n_entries[:n], 
                "status_code": status.HTTP_200_OK}