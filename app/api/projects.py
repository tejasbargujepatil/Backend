from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app import crud, schemas

router = APIRouter(prefix="/api/projects", tags=["projects"])

@router.post("/", response_model=schemas.ProjectOut)
def create_project(project_in: schemas.ProjectCreate, db: Session = Depends(get_db), current_user=Depends(lambda: None)):
    # TODO: replace with real auth dependency
    owner_id = 1
    project = crud.create_project(db, owner_id=owner_id, name=project_in.name, metadata=project_in.metadata)
    return project
