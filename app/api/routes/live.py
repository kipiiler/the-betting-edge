from fastapi import APIRouter, status, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from typing import Any, Dict, List

from app.models.game import GameLog
from app.service.db.postgres import engine

router = APIRouter(prefix="/live", tags=["live"])

class GameDataResponse(BaseModel):
    """Response model for game data."""
    message: str
    game_id: str
    game_uuid: str
    job_id: str
    game_data: Dict[str, Any]

class GameSummaryResponse(BaseModel):
    """Response model for game summary with ID and players."""
    game_id: str
    game_uuid: str
    job_id: str
    players: List[str]

class AllGamesResponse(BaseModel):
    """Response model for all games summary."""
    message: str
    games: List[GameSummaryResponse]

class JobGameInfo(BaseModel):
    """Response model for individual game info within a job."""
    game_id: str
    game_uuid: str

class JobGamesResponse(BaseModel):
    """Response model for games related to a job."""
    message: str
    job_id: str
    games: List[JobGameInfo]

class AllJobIdsResponse(BaseModel):
    """Response model for all job IDs in game logs."""
    message: str
    job_ids: List[str]

class ErrorResponse(BaseModel):
    """Standard error response model."""
    error: str
    status_code: int = Field(status.HTTP_400_BAD_REQUEST, example=400)

# ──────────────────────────────────────────────────────────────────────────────
# Router
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/status")
async def live_status():
    return {"status": "live"}

@router.get(
    "/job-ids",
    summary="Retrieve all unique job IDs from game logs",
    response_model=AllJobIdsResponse,
    status_code=status.HTTP_200_OK,
    responses={500: {"model": ErrorResponse}},
)
def get_all_job_ids():
    """
    Fetches all unique job IDs from the game logs table.
    """
    with Session(engine) as session:
        try:
            # Get all game logs
            game_logs = session.exec(select(GameLog)).all()
            
            # Extract unique job IDs, filtering out None values
            job_ids = list(set(
                game_log.job_id for game_log in game_logs 
                if game_log.job_id is not None
            ))
            
            # Sort for consistent ordering
            job_ids.sort()
            
            return AllJobIdsResponse(
                message=f"Retrieved {len(job_ids)} unique job IDs successfully.",
                job_ids=job_ids
            )
            
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error retrieving job IDs: {str(e)}"
            )

@router.get(
    "/job/{job_id}/games",
    summary="Retrieve all game IDs related to a specific job",
    response_model=JobGamesResponse,
    status_code=status.HTTP_200_OK,
    responses={404: {"model": ErrorResponse}},
)
def get_job_games(job_id: str):
    """
    Fetches all game IDs that are related to a specific job.
    """
    with Session(engine) as session:
        # Find all game logs related to the job
        game_logs = session.exec(select(GameLog).where(GameLog.job_id == job_id)).all()
        
        if not game_logs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No games found for job ID '{job_id}'."
            )
        
        # Extract game info (id and game_uuid)
        games = [
            JobGameInfo(
                game_id=str(game_log.id),
                game_uuid=game_log.game_uuid or ""
            )
            for game_log in game_logs
        ]
        
        return JobGamesResponse(
            message=f"Found {len(games)} games for job {job_id}.",
            job_id=job_id,
            games=games
        )

@router.get(
    "/games",
    summary="Retrieve all game IDs and their players",
    response_model=AllGamesResponse,
    status_code=status.HTTP_200_OK,
    responses={500: {"model": ErrorResponse}},
)
def get_all_games():
    """
    Fetches all games from the database and returns their IDs and players.
    """
    with Session(engine) as session:
        try:
            # Get all game logs
            game_logs = session.exec(select(GameLog)).all()
            
            games_summary = []
            for game_log in game_logs:
                game_data = game_log.game_data
                
                # Extract players from game data
                players = []
                if "playerIdToUsername" in game_data:
                    # Get usernames from playerIdToUsername mapping
                    if isinstance(game_data["playerIdToUsername"], dict):
                        players = list(game_data["playerIdToUsername"].values())
                
                games_summary.append(GameSummaryResponse(
                    game_id=str(game_log.id),
                    game_uuid=game_log.game_uuid or "",
                    job_id=game_log.job_id or "",
                    players=players
                ))
            
            return AllGamesResponse(
                message=f"Retrieved {len(games_summary)} games successfully.",
                games=games_summary
            )
            
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error retrieving games: {str(e)}"
            )

@router.get(
    "/game/{game_id}",
    summary="Retrieve game data by game ID",
    response_model=GameDataResponse,
    status_code=status.HTTP_200_OK,
    responses={404: {"model": ErrorResponse}},
)
def get_game_data(game_id: str):
    """
    Fetches game data from the database using the game ID (UUID).
    """
    with Session(engine) as session:
        # Find by id (UUID) only
        game_log_record = session.exec(select(GameLog).where(GameLog.id == game_id)).first()

        if not game_log_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Game with ID '{game_id}' not found."
            )
        
        return GameDataResponse(
            message="Game data retrieved successfully.",
            game_id=str(game_log_record.id),
            game_uuid=game_log_record.game_uuid or "",
            job_id=game_log_record.job_id or "",
            game_data=game_log_record.game_data
        )