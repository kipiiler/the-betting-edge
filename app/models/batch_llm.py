import enum
import uuid
from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import Column, DateTime, Boolean, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func
from datetime import datetime
from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.job import Job

class BatchLLMQueue(SQLModel, table=True):
    __tablename__ = "batch_llm_queue"
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    )
    job_id: Optional[str] = Field(default=None, foreign_key="job.id", index=True)
    job: Optional["Job"] = Relationship(back_populates="batch_llm_queue")
    users_to_run: Optional[List[str]] = Field(
        default=None, 
        sa_column=Column(JSONB, nullable=True)
    )
    batch_id: Optional[str] = Field(default=None, nullable=True, index=True)
    worker_id: Optional[str] = Field(default=None, nullable=True)
    last_updated: Optional[datetime] = Field(
        default=None, 
        sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    is_llm_arena_added: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default=false())
    )
    
    # FK to metadata (now points to an explicitly-named table)
    metadata_id: Optional[str] = Field(
        default=None,
        foreign_key="batch_llm_metadata.id",
        nullable=True,
        index=True,
    )

    # Many-to-one back to metadata
    batch_metadata: Optional["BatchLLMMetadata"] = Relationship(
        back_populates="batch_queues"
    )

class BatchLLMMetadata(SQLModel, table=True):
    __tablename__ = "batch_llm_metadata"
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True, unique=True, nullable=False)
    batch_id: str = Field(unique=True, nullable=False, index=True)  # Unique batch identifier
    batch_metadata: Optional[dict] = Field(default=None, sa_column=Column(JSONB, nullable=True))
    
    # Add relationship to multiple queue records
    batch_queues: List["BatchLLMQueue"] = Relationship(
        back_populates="batch_metadata",
        sa_relationship_kwargs={
            "foreign_keys": "[BatchLLMQueue.metadata_id]",
            # optional: "cascade": "all, delete-orphan"
        },
    )