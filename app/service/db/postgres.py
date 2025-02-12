from sqlmodel import SQLModel, Field, create_engine
from typing import Optional

DATABASE_URL = "postgresql://user:password@db:5432/mydatabase"
engine = create_engine(DATABASE_URL, echo=True)

class Item(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    description: Optional[str] = None

def create_db_and_tables():
    # create the table if not exists
    SQLModel.metadata.create_all(engine)
    print("Database and tables created successfully.")

