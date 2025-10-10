from celery import Celery
from app.config import settings
from app.database import SessionLocal
from app import crud
from datetime import datetime

celery_app = Celery("tasks", broker=settings.REDIS_URL, backend=settings.REDIS_URL)

@celery_app.task(bind=True)
def schedule_scan_task(self, scan_id: int):
    db = SessionLocal()
    try:
        job = db.query.__class__  # placeholder to ensure SQLAlchemy session loaded
        # update status
        crud.update_scan_status(db, scan_id, "running")
        # record start time (if you want)
        # call a safe adapter that orchestrates external scanners (pluggable)
        # IMPORTANT: The function run_scan_on_target must ONLY be implemented by you for authorized testbeds.
        from app.tasks.runner_adapters import run_scan_on_target
        results = run_scan_on_target(scan_id=scan_id, db=db)
        # results is expected to be a list of result dicts with sanitized fields
        for r in results:
            crud.store_scan_result(db, scan_id, r.get("vuln_type"), r.get("endpoint"), r.get("confidence", 0), r.get("evidence", {}), raw=r.get("raw"))
        crud.update_scan_status(db, scan_id, "completed")
    except Exception as e:
        crud.update_scan_status(db, scan_id, "failed")
        raise
    finally:
        db.close()
