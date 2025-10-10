from sqlalchemy.orm import Session
from . import models, auth

def create_user(db: Session, email: str, password: str):
    hashed = auth.get_password_hash(password)
    user = models.User(email=email, hashed_password=hashed)
    db.add(user); db.commit(); db.refresh(user)
    return user

def get_user_by_email(db: Session, email: str):
    return db.query(models.User).filter(models.User.email==email).first()

def create_project(db: Session, owner_id: int, name: str, metadata: dict = None):
    p = models.Project(name=name, owner_id=owner_id, metadata=metadata or {})
    db.add(p); db.commit(); db.refresh(p); return p

def create_target(db: Session, project_id: int, hostname: str, notes: str = None):
    t = models.Target(project_id=project_id, hostname=hostname, notes=notes)
    db.add(t); db.commit(); db.refresh(t); return t

def create_scan_job(db: Session, project_id: int, target_id: int, type_: str, meta: dict = None):
    job = models.ScanJob(project_id=project_id, target_id=target_id, type=type_, meta=meta or {})
    db.add(job); db.commit(); db.refresh(job); return job

def update_scan_status(db: Session, scan_id: int, status: str):
    job = db.query(models.ScanJob).get(scan_id)
    job.status = status
    db.commit(); db.refresh(job)
    return job

def store_scan_result(db: Session, scan_id: int, vuln_type: str, endpoint: str, confidence: int, evidence: dict, raw: dict = None):
    r = models.ScanResult(scan_id=scan_id, vuln_type=vuln_type, endpoint=endpoint, confidence=confidence, evidence=evidence or {}, raw=raw or {})
    db.add(r); db.commit(); db.refresh(r)
    return r
