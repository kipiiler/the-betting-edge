from typing import Optional, TYPE_CHECKING
from pydantic import BaseModel
from sqlmodel import Field, SQLModel, Relationship
from datetime import datetime
import uuid

if TYPE_CHECKING:
    from app.models.user import User

class LeaderBoard(SQLModel, table=True):
    username: str = Field(foreign_key="user.username", nullable=False)
    score: int = Field(nullable=False)
    time_created: datetime = Field(default_factory=datetime.utcnow)
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True, unique=True, nullable=False)
    user: Optional["User"] = Relationship(back_populates="leaderboard_entries")

class LeaderBoardTopEntry(BaseModel):
    username: str
    score: int