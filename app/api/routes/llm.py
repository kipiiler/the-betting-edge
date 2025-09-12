import datetime
from itertools import combinations
import io
import os
from types import SimpleNamespace
import json
from typing import List
import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlmodel import Session

from app.api.routes.admin import get_session
from app.middleware.auth import require_admin
from app.models.batch_llm import BatchLLMQueue, BatchLLMMetadata
from app.models.game import GameLog
from app.models.job import Job, JobStatus, JobType
from app.models.submission import Submission
from app.models.leaderboard import LeaderBoard
from app.models.user import User
from app.service.cache.redis import RedisService
from app.service.db.postgres import engine
from app.service.db.supabase import SupabaseBucketService
from app.config.setting import settings
from app.utils.file import create_tar_from_files

# Get supabase bucket
SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET")
bucket_service = SupabaseBucketService(SUPABASE_BUCKET)  # Your Supabase bucket name

router = APIRouter(prefix="/llm", tags=["llm"])

def _get_batch_game_count(session: Session, batch_id: str) -> int:
    """Calculate total number of games played in a batch"""
    return session.exec(
        select(func.count(GameLog.id))
        .join(Job, GameLog.job_id == Job.id)
        .join(BatchLLMQueue, Job.id == BatchLLMQueue.job_id)
        .where(BatchLLMQueue.batch_id == batch_id)
    ).scalar() or 0

@router.post("/batch-run")
async def batch_run(
    user_ids: List[str],
    admin_user: User = Depends(require_admin),
    session: Session = Depends(get_session)
):
    # if there is less than 6 users, return an error
    if len(user_ids) < 6:
        raise HTTPException(status_code=400, detail="There must be at least 6 users to run a batch")
    
    print(f"DEBUG - Batch run requested for users: {user_ids}")

    # check if users are valid and have final submissions
    for user_id in user_ids:
        temp_user = session.exec(select(User).where(User.username == user_id)).first()
        if not temp_user:
            raise HTTPException(status_code=404, detail=f"User with id {user_id} not found")
        
        # Check if user has a final submission (same validation as async_run_user_simulation)
        temp_sub = session.exec(select(Submission).where(Submission.username == user_id, Submission.final == True)).first()
        if not temp_sub:
            raise HTTPException(status_code=404, detail=f"Final submission for user {user_id} not found")

    # Generate all possible combinations of 6 users from the provided user_ids
    user_combinations = list(combinations(user_ids, 6))
    
    # save each user's final submission as cache in redis
    users_file = {} # store users -> tarstream
    for username in user_ids:
        #  Get file path
        python_file_path = session.exec(select(Submission.player_file).
                        where(Submission.username == username, Submission.final == True)).first()
        packages_file_path = session.exec(select(Submission.package_file).
            where(Submission.username == username, Submission.final == True)).first()
        
        if not python_file_path or not packages_file_path:
            raise HTTPException(status_code=404, detail=f"Final submission for user {username} not found")

        try:
            python_file_bytes = bucket_service.download_file(python_file_path[0])
            packages_file_bytes = bucket_service.download_file(packages_file_path[0])
        except Exception as e:
            print(f"DEBUG - Download failed for user {username}: {e}")
            raise HTTPException(status_code=500, detail=f"Download failed for user {username}: {e}") from e
        
        # Create in-memory files using BytesIO
        python_file_io = io.BytesIO(python_file_bytes)
        packages_file_io = io.BytesIO(packages_file_bytes)
        
        # Create tarstream using in-memory files
        tarstream = create_tar_from_files({
            "player.py": SimpleNamespace(file=python_file_io),
            "requirements.txt": SimpleNamespace(file=packages_file_io)
        })

        # store user -> tarstream bytes in the dict
        users_file[username] = tarstream.getvalue()

    # save each user's final submission as cache in redis
    redis_service = RedisService()
    redis_service.flush_all_tarstreams()
    for username, tarstream_bytes in users_file.items():
        redis_service.store_tarstream(username, tarstream_bytes)


    # create a batch job
    batch_id = str(uuid.uuid4())
    for user_combination in user_combinations:
        # create according job to store in the database
        job = Job(
            status=JobStatus.PENDING,
            tag=JobType.LLM_BATCH_RUN,
            id=str(uuid.uuid4()),
            username=admin_user.username,
            error_message=None,
            result_data=None,
        )
        session.add(job)

        # create a batch job
        batch_job = BatchLLMQueue(
            users_to_run=user_combination,
            batch_id=batch_id,
            worker_id=None,
            last_updated=None,
            job_id=job.id,
            job=job
        )
        session.add(batch_job)

    try:
        session.commit()
    except Exception as e:
        session.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create batch jobs: {e}") from e

    return {"message": f"Batch job created with {len(user_combinations)} combinations"}

@router.delete("/batch/{batch_id}")
async def delete_batch(
    batch_id: str,
    admin_user: User = Depends(require_admin),
    session: Session = Depends(get_session)
):
    """
    Delete a batch and all related jobs and game logs.
    
    Args:
        batch_id: The batch_id to delete
    
    Returns:
        Summary of deleted items
    """
    print(f"DEBUG - Attempting to delete batch: {batch_id}")
    
    try:
        # Find all BatchLLMQueue entries with this batch_id
        batch_entries = session.exec(
            select(BatchLLMQueue).where(BatchLLMQueue.batch_id == batch_id)
        ).scalars().all()
        
        print(f"DEBUG - Found {len(batch_entries)} batch entries")
        
        if not batch_entries:
            raise HTTPException(status_code=404, detail=f"Batch with id {batch_id} not found")
        
        deleted_jobs = []
        deleted_game_logs = []
        deleted_batch_entries : List[BatchLLMQueue] = []
        
        # For each batch entry, delete related data in proper order
        for batch_entry in batch_entries:
            print(f"DEBUG - batch_entry: {batch_entry}")
            print(f"DEBUG - Processing batch entry: {batch_entry.id}, job_id: {batch_entry.job_id}")
            
            if batch_entry.job_id:
                try:
                    # Find all game logs for this job
                    game_logs = session.exec(
                        select(GameLog).where(GameLog.job_id == batch_entry.job_id)
                    ).all()
                    
                    print(f"DEBUG - Found {len(game_logs)} game logs for job {batch_entry.job_id}")
                    
                    # Delete game logs first (they reference jobs)
                    for game_log_container in game_logs:
                        game_log = game_log_container[0]
                        print(f"DEBUG - Deleting game log: {game_log.id}")
                        deleted_game_logs.append(str(game_log.id))
                        session.delete(game_log)
                    
                    # Then delete the job
                    job_container = session.exec(select(Job).where(Job.id == batch_entry.job_id)).first()
                    if job_container:
                        job = job_container[0]
                        print(f"DEBUG - Deleting job: {job.id}")
                        deleted_jobs.append(job.id)
                        session.delete(job)
                    else:
                        print(f"DEBUG - Job {batch_entry.job_id} not found")
                        
                except Exception as job_error:
                    print(f"DEBUG - Error processing job {batch_entry.job_id}: {job_error}")
                    raise
            
            # Finally delete the batch entry
            print(f"DEBUG - Deleting batch entry: {batch_entry.id}")
            deleted_batch_entries.append(batch_entry.id)
            session.delete(batch_entry)
        
        # Commit all deletions
        print(f"DEBUG - Committing deletions...")
        session.commit()
        print(f"DEBUG - Successfully committed deletions")
        
        return {
            "message": f"Successfully deleted batch {batch_id}",
            "deleted_batch_entries": len(deleted_batch_entries),
            "deleted_jobs": len(deleted_jobs),
            "deleted_game_logs": len(deleted_game_logs),
            "batch_entry_ids": deleted_batch_entries,
            "job_ids": deleted_jobs,
            "game_log_ids": deleted_game_logs
        }
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        print(f"DEBUG - HTTPException occurred")
        raise
    except Exception as e:
        print(f"DEBUG - Exception occurred: {e}")
        print(f"DEBUG - Exception type: {type(e)}")
        import traceback
        print(f"DEBUG - Traceback: {traceback.format_exc()}")
        session.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete batch: {str(e)}") from e

@router.get("/batches")
async def list_batches(
    admin_user: User = Depends(require_admin),
    session: Session = Depends(get_session)
):
    """
    List all batch jobs with their status and related information.
    
    Returns:
        List of all batches with job counts and status
    """
    try:
        # Get all batch entries with job information
        batch_entries = session.exec(
            select(BatchLLMQueue, Job)
            .join(Job, BatchLLMQueue.job_id == Job.id, isouter=True)
        ).all()
        
        # Group by batch_id
        batches = {}
        for batch_entry, job in batch_entries:
            batch_id = batch_entry.batch_id
            if batch_id not in batches:
                batches[batch_id] = {
                    "batch_id": batch_id,
                    "created_at": batch_entry.created_at.isoformat() if batch_entry.created_at else None,
                    "jobs": [],
                    "total_jobs": 0,
                    "job_statuses": {"PENDING": 0, "RUNNING": 0, "FINISHED": 0, "FAILED": 0}
                }
            
            if job:
                batches[batch_id]["jobs"].append({
                    "job_id": job.id,
                    "status": job.status,
                    "username": job.username,
                    "users_to_run": batch_entry.users_to_run
                })
                batches[batch_id]["total_jobs"] += 1
                batches[batch_id]["job_statuses"][job.status.upper()] = batches[batch_id]["job_statuses"].get(job.status.upper(), 0) + 1
        
        return {
            "message": f"Found {len(batches)} batches",
            "batches": list(batches.values())
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list batches: {e}") from e


@router.get("/batch/{batch_id}/arena-status")
async def get_batch_arena_status(
    batch_id: str,
    admin_user: User = Depends(require_admin),
    session: Session = Depends(get_session)
):
    """
    Get whether all batch entries in the given batch are marked as added to the LLM arena,
    and the per-entry status list.
    """
    batch_entries = session.exec(
        select(BatchLLMQueue).where(BatchLLMQueue.batch_id == batch_id)
    ).scalars().all()

    if not batch_entries:
        raise HTTPException(status_code=404, detail=f"Batch with id {batch_id} not found")

    all_added = all(be.is_llm_arena_added for be in batch_entries)
    any_added = any(be.is_llm_arena_added for be in batch_entries)

    return {
        "batch_id": batch_id,
        "all_added": all_added,
        "any_added": any_added,
        "entries": [
            {
                "batch_entry_id": be.id,
                "job_id": be.job_id,
                "is_llm_arena_added": be.is_llm_arena_added,
            }
            for be in batch_entries
        ],
    }

@router.get("/game-log/{game_log_id}/batch-order")
async def get_batch_order_for_game_log(
    game_log_id: str,
    # admin_user: User = Depends(require_admin),
    session: Session = Depends(get_session)
):
    """
    Given a game log id, if it's part of a batch, return the batch order where
    batches are ordered by their earliest creation time (oldest = 1).
    """
    # Find the game log
    game_log = session.exec(select(GameLog).where(GameLog.id == game_log_id)).scalars().first()
    if not game_log:
        raise HTTPException(status_code=404, detail=f"Game log '{game_log_id}' not found")

    if not game_log.job_id:
        raise HTTPException(status_code=404, detail="Game log is not associated with any job/batch")

    # Find the batch item for this job
    batch_entry = session.exec(
        select(BatchLLMQueue).where(BatchLLMQueue.job_id == game_log.job_id)
    ).scalars().first()

    if not batch_entry or not batch_entry.batch_id:
        raise HTTPException(status_code=404, detail="Game log does not belong to any batch")

    batch_id = batch_entry.batch_id

    # Compute batch order by earliest created_at of each batch_id
    rows = session.exec(
        select(
            BatchLLMQueue.batch_id,
            func.min(BatchLLMQueue.created_at).label("first_created")
        )
        .where(BatchLLMQueue.batch_id != None)
        .group_by(BatchLLMQueue.batch_id)
        .order_by(func.min(BatchLLMQueue.created_at).asc())
    ).all()

    # Extract ordered batch_ids
    ordered_batch_ids = [row[0] for row in rows]

    try:
        order_index = ordered_batch_ids.index(batch_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Batch not found in ordering set")

    return {
        "game_log_id": game_log_id,
        "batch_id": batch_id,
        "batch_order": order_index + 1,
        "total_batches": len(ordered_batch_ids),
    }

@router.post("/process-batch/{batch_id}")
async def process_batch_to_leaderboard(
    batch_id: str,
    admin_user: User = Depends(require_admin),
    session: Session = Depends(get_session)
):
    """
    Aggregate all finished LLM batch jobs in the given batch and add results to the leaderboard
    using the tag "LLM". Mirrors the tournament processing logic.

    Notes:
    - This operation is additive; calling it multiple times will continue to add scores.
    - Only users that exist in the system are considered; unknown users are skipped.
    - Jobs without result_data are skipped.
    """
    # Fetch all batch entries for the given batch_id
    batch_entries = session.exec(
        select(BatchLLMQueue).where(BatchLLMQueue.batch_id == batch_id)
    ).scalars().all()

    if not batch_entries:
        raise HTTPException(status_code=404, detail=f"Batch with id {batch_id} not found")

    # Calculate total number of games played in this batch
    total_games = _get_batch_game_count(session, batch_id)
    if total_games == 0:
        raise HTTPException(status_code=400, detail=f"No games found for batch {batch_id}. Cannot process leaderboard scores.")

    # Aggregate scores across all jobs in the batch
    aggregated_scores = {}
    jobs_processed = []
    jobs_skipped = []

    for batch_entry in batch_entries:
        print(f"DEBUG - batch_entry: {batch_entry}")

        if not batch_entry.job_id:
            jobs_skipped.append({"job_id": None, "reason": "Missing job_id on batch entry"})
            continue

        job = session.exec(select(Job).where(Job.id == batch_entry.job_id)).scalars().first()
        if not job:
            jobs_skipped.append({"job_id": batch_entry.job_id, "reason": "Job not found"})
            continue

        
        print(f"DEBUG - job: {job}")
        if job.tag != JobType.LLM_BATCH_RUN:
            jobs_skipped.append({"job_id": job.id, "reason": "Job is not LLM_BATCH_RUN"})
            continue

        if not job.result_data:
            jobs_skipped.append({"job_id": job.id, "reason": "Job result_data is empty"})
            continue

        # Parse result_data which should be a JSON mapping of {username: score}
        try:
            result = json.loads(job.result_data) if isinstance(job.result_data, str) else job.result_data
            if not isinstance(result, dict):
                jobs_skipped.append({"job_id": job.id, "reason": "Invalid result_data format (not a dict)"})
                continue
        except Exception as e:
            jobs_skipped.append({"job_id": job.id, "reason": f"Invalid result_data JSON: {e}"})
            continue

        for username, score in result.items():
            try:
                numeric_score = int(score)
            except Exception:
                # Try to coerce to float then int if possible
                try:
                    numeric_score = int(float(score))
                except Exception:
                    continue

            aggregated_scores[username] = aggregated_scores.get(username, 0) + numeric_score

        jobs_processed.append(job.id)

    # Apply aggregated scores to leaderboard with tag "LLM_AREAN_TAG"
    updated = []
    created = []
    skipped_users = []

    for username, total_score in aggregated_scores.items():
        # Ensure user exists
        user_obj = session.exec(select(User).where(User.username == username)).first()
        if not user_obj:
            skipped_users.append(username)
            continue

        entry = session.exec(
            select(LeaderBoard).where(
                (LeaderBoard.username == username) & (LeaderBoard.tag == settings.LLM_AREAN_TAG)
            )
        ).scalars().first()

        if entry:
            entry.score += (total_score / total_games)
            session.add(entry)
            updated.append(username)
        else:
            new_entry = LeaderBoard(
                username=username,
                score=(total_score / total_games),
                tag=settings.LLM_AREAN_TAG,
            )
            session.add(new_entry)
            created.append(username)

    # Mark all batch entries as added
    for batch_entry in batch_entries:
        batch_entry.is_llm_arena_added = True
        session.add(batch_entry)
    session.commit()

    return {
        "message": f"Processed LLM leaderboard for batch. Total games: {total_games}",
        "batch_id": batch_id,
        "total_games": total_games,
        "jobs_processed": jobs_processed,
        "jobs_skipped": jobs_skipped,
        "updated": updated,
        "created": created,
        "skipped_users": skipped_users,
    }


@router.post("/delete-batch-leaderboard/{batch_id}")
async def delete_batch_from_leaderboard(
    batch_id: str,
    admin_user: User = Depends(require_admin),
    session: Session = Depends(get_session)
):
    """
    Remove scores contributed by all finished LLM batch jobs in the given batch from the leaderboard
    for the tag "LLM_AREAN_TAG".
    """
    # Fetch all batch entries for the given batch_id
    batch_entries = session.exec(
        select(BatchLLMQueue).where(BatchLLMQueue.batch_id == batch_id)
    ).scalars().all()

    if not batch_entries:
        raise HTTPException(status_code=404, detail=f"Batch with id {batch_id} not found")

    # Calculate total number of games played in this batch
    total_games = _get_batch_game_count(session, batch_id)
    if total_games == 0:
        raise HTTPException(status_code=400, detail=f"No games found for batch {batch_id}. Cannot process leaderboard scores.")

    # Aggregate scores across all jobs in the batch
    aggregated_scores = {}
    jobs_processed = []
    jobs_skipped = []

    for batch_entry in batch_entries:

        if not batch_entry.job_id:
            jobs_skipped.append({"job_id": None, "reason": "Missing job_id on batch entry"})
            continue

        job = session.exec(select(Job).where(Job.id == batch_entry.job_id)).scalars().first()
        if not job:
            jobs_skipped.append({"job_id": batch_entry.job_id, "reason": "Job not found"})
            continue

 
        if job.tag != JobType.LLM_BATCH_RUN:
            jobs_skipped.append({"job_id": job.id, "reason": "Job is not LLM_BATCH_RUN"})
            continue

        if not job.result_data:
            jobs_skipped.append({"job_id": job.id, "reason": "Job result_data is empty"})
            continue

        # Parse result_data which should be a JSON mapping of {username: score}
        try:
            result = json.loads(job.result_data) if isinstance(job.result_data, str) else job.result_data
            if not isinstance(result, dict):
                jobs_skipped.append({"job_id": job.id, "reason": "Invalid result_data format (not a dict)"})
                continue
        except Exception as e:
            jobs_skipped.append({"job_id": job.id, "reason": f"Invalid result_data JSON: {e}"})
            continue

        for username, score in result.items():
            try:
                numeric_score = int(score)
            except Exception:
                try:
                    numeric_score = int(float(score))
                except Exception:
                    continue

            aggregated_scores[username] = aggregated_scores.get(username, 0) + numeric_score

        jobs_processed.append(job.id)

    # Apply aggregated scores to leaderboard with tag "LLM_AREAN_TAG" by subtracting
    updated = []
    skipped_users = []

    for username, total_score in aggregated_scores.items():
        entry = session.exec(
            select(LeaderBoard).where(
                (LeaderBoard.username == username) & (LeaderBoard.tag == settings.LLM_AREAN_TAG)
            )
        ).scalars().first()

        if entry:
            entry.score -= (total_score / total_games)
            session.add(entry)
            updated.append(username)
        else:
            skipped_users.append(username)

    # Mark all batch entries as not added
    for batch_entry in batch_entries:
        batch_entry.is_llm_arena_added = False
        session.add(batch_entry)
    session.commit()

    return {
        "message": f"Deleted LLM leaderboard scores for batch. Total games: {total_games}",
        "batch_id": batch_id,
        "total_games": total_games,
        "jobs_processed": jobs_processed,
        "jobs_skipped": jobs_skipped,
        "updated": updated,
        "skipped_users": skipped_users,
    }

@router.post("/batch/{batch_id}/metadata")
async def update_batch_metadata(
    batch_id: str,
    metadata: dict,
    admin_user: User = Depends(require_admin),
    session: Session = Depends(get_session)
):
    """
    Update or create metadata for a batch.
    
    Args:
        batch_id: The batch_id to update metadata for
        metadata: JSON object containing the metadata to store
    
    Returns:
        Information about the metadata update/creation
    """
    print(f"DEBUG - Updating metadata for batch: {batch_id}")
    
    try:
        # First, check if any BatchLLMQueue records exist with this batch_id
        batch_entries = session.exec(
            select(BatchLLMQueue).where(BatchLLMQueue.batch_id == batch_id)
        ).scalars().all()
        
        if not batch_entries:
            raise HTTPException(status_code=404, detail=f"Batch with id {batch_id} not found")
        
        print(f"DEBUG - Found {len(batch_entries)} batch entries for batch_id: {batch_id}")
        
        # Check if metadata record already exists for this batch_id
        existing_metadata = session.exec(
            select(BatchLLMMetadata).where(BatchLLMMetadata.batch_id == batch_id)
        ).scalars().first()
        
        if existing_metadata:
            # Update existing metadata
            print(f"DEBUG - Updating existing metadata record: {existing_metadata.id}")
            existing_metadata.batch_metadata = metadata
            session.add(existing_metadata)
            metadata_id = existing_metadata.id
            action = "updated"
        else:
            # Create new metadata record
            print(f"DEBUG - Creating new metadata record for batch_id: {batch_id}")
            new_metadata = BatchLLMMetadata(
                batch_id=batch_id,
                batch_metadata=metadata
            )
            session.add(new_metadata)
            session.flush()  # Flush to get the ID
            metadata_id = new_metadata.id
            action = "created"
        
        # Update all batch entries to reference the metadata record
        updated_entries = 0
        for batch_entry in batch_entries:
            if batch_entry.metadata_id != metadata_id:
                batch_entry.metadata_id = metadata_id
                session.add(batch_entry)
                updated_entries += 1
        
        print(f"DEBUG - Updated {updated_entries} batch entries to reference metadata")
        
        # Commit all changes
        session.commit()
        print(f"DEBUG - Successfully committed metadata changes")
        
        return {
            "message": f"Successfully {action} metadata for batch {batch_id}",
            "batch_id": batch_id,
            "metadata_id": metadata_id,
            "action": action,
            "batch_entries_updated": updated_entries,
            "total_batch_entries": len(batch_entries),
            "metadata": metadata
        }
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        print(f"DEBUG - HTTPException occurred")
        raise
    except Exception as e:
        print(f"DEBUG - Exception occurred: {e}")
        print(f"DEBUG - Exception type: {type(e)}")
        import traceback
        print(f"DEBUG - Traceback: {traceback.format_exc()}")
        session.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update batch metadata: {str(e)}") from e

@router.get("/batch/{batch_id}/metadata")
async def get_batch_metadata(
    batch_id: str,
    session: Session = Depends(get_session)
):
    """
    Get metadata for a batch.
    
    Args:
        batch_id: The batch_id to get metadata for
    
    Returns:
        The metadata for the batch, or 404 if not found
    """
    print(f"DEBUG - Getting metadata for batch: {batch_id}")
    
    try:
        # Check if metadata record exists for this batch_id
        metadata_record = session.exec(
            select(BatchLLMMetadata).where(BatchLLMMetadata.batch_id == batch_id)
        ).scalars().first()
        
        if not metadata_record:
            raise HTTPException(status_code=404, detail=f"Metadata for batch {batch_id} not found")
        
        # Get batch entries count for context
        batch_entries_count = session.exec(
            select(func.count(BatchLLMQueue.id)).where(BatchLLMQueue.batch_id == batch_id)
        ).scalar()
        
        return {
            "batch_id": batch_id,
            "metadata_id": metadata_record.id,
            "batch_metadata": metadata_record.batch_metadata,
            "batch_entries_count": batch_entries_count,
            "created_at": metadata_record.id  # Using ID as created timestamp proxy
        }
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        print(f"DEBUG - HTTPException occurred")
        raise
    except Exception as e:
        print(f"DEBUG - Exception occurred: {e}")
        print(f"DEBUG - Exception type: {type(e)}")
        import traceback
        print(f"DEBUG - Traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to get batch metadata: {str(e)}") from e