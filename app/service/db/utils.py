from sqlmodel import Session, select
from app.models.user import User
from app.service.db.postgres import engine

def delete_username(username: str):
    """Delete a user by username from the database."""
    with Session(engine) as db:
        user = db.exec(select(User).where(User.username == username)).first()
        if user:
            db.delete(user)
            db.commit()
