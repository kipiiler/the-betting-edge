from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select
from app.models.leaderboard import LeaderBoard, LeaderBoardTopEntry
from app.service.db.postgres import engine
from app.middleware.auth import require_user
from typing import List

router = APIRouter(prefix="/leaderboard", tags=["leaderboard"])

@router.post("/add")
def add_leaderboard_entry(score: int, user = Depends(require_user)):
    with Session(engine) as session:
        new_entry = LeaderBoard(user_id=user.username, score=score)
        session.add(new_entry)
        session.commit()
        session.refresh(new_entry)
        return {"message": "Leaderboard entry added", "entry": new_entry}
    

@router.delete("/remove/{entry_id}")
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
    
@router.get("/top/{n}", response_model=List[LeaderBoardTopEntry])
def get_top_n(n: int):
    with Session(engine) as session:
        query = select(LeaderBoard)
        all_entries = session.exec(query).all()
        
        user_scores = {}
        for entry in all_entries:
            if entry.user_id not in user_scores or entry.score > user_scores[entry.user_id].score:
                user_scores[entry.user_id] = entry
        top_entries = [LeaderBoardTopEntry(entry.user_id, entry.score) for entry in user_scores.values()]
        top_entries.sort(key=lambda x: x.score, reverse=True)
        return top_entries[:n]