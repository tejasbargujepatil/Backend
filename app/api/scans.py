from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import crud
from app.schemas import ScanCreate, ScanOut
from app.tasks.worker import schedule_scan_task

router = APIRouter(prefix="/api/scans", tags=["scans"])

@router.post("/", response_model=ScanOut)
def schedule_scan(scan_in: ScanCreate, db: Session = Depends(get_db)):
    # create DB job record
    job = crud.create_scan_job(db, project_id=1, target_id=scan_in.target_id, type_=scan_in.type)
    # enqueue Celery task; worker will pick it up
    schedule_scan_task.delay(job.id)
    return job
