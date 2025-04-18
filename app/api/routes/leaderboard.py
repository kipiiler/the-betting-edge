from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session
from app.models.leaderboard import LeaderBoard
from app.service.db.postgres import engine
from app.middleware.auth import require_user

router = APIRouter(prefix="/leaderboard", tags=["leaderboard"])

@router.post("/add")
def add_leaderboard_entry(score: int, user = Depends(require_user)):
    with Session(engine) as session:
        new_entry = LeaderBoard(user_id=user.username, score=score)
        session.add(new_entry)
        session.commit()
        session.refresh(new_entry)
        return {"message": "Leaderboard entry added", "entry": new_entry}
    

@router.get("/remove/{entry_id}")
def remove_leaderboard_entry(entry_id: str, user = Depends(require_user)):
    with Session(engine) as session:
        entry = session.get(LeaderBoard, entry_id)
        if not entry:
            raise HTTPException(status_code=404, detail="Leaderboard entry not found")
        if entry.user_id != user.username:
            raise HTTPException(status_code=403, detail="You can only remove your own entries")
        
        session.delete(entry)
        session.commit()
        return {"message": f"Leaderboard entry {entry_id} removed"}
    