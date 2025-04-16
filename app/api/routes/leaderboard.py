from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select
from passlib.hash import bcrypt
from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel
from app.models.leaderboard import LeaderBoard
from app.models.user import User, UserLogin, UserSignup, UserMetadata
from app.models.user import AccessToken
from app.service.db.postgres import engine

router = APIRouter(prefix="/leaderboard", tags=["leaderboard"])

@router.post("/add")