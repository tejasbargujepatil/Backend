from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import crud, schemas

router = APIRouter(prefix="/api/targets", tags=["targets"])

@router.post("/", response_model=schemas.TargetCreate)
def add_target(target_in: schemas.TargetCreate, project_id: int, db: Session = Depends(get_db)):
    t = crud.create_target(db, project_id=project_id, hostname=target_in.hostname, notes=target_in.notes)
    return {"hostname": t.hostname, "notes": t.notes}
