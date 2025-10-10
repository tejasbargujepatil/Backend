# main.py
import logging
import concurrent.futures
from typing import List, Optional, Set, Dict

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Request
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
import threading
import queue
import json
import time
import asyncio
from datetime import datetime
import random
import asyncio
from typing import List, Dict, Optional, Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import logging
import json

# scanner functions (your existing scanner package)
from scanner.endpoint_crawler import crawl_endpoints
from scanner.subdomain_finder import query_crtsh, bruteforce, normalize_domain

# database and routers (adjust package paths if needed)
from app.database import Base, engine
from app.api import users, projects, targets, scans

# ---------- Config ----------
LOG = logging.getLogger("redteam_backend")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# Thread pool for blocking IO tasks (crawler, bruteforce, etc)
executor = concurrent.futures.ThreadPoolExecutor(max_workers=4)

# ---------- App ----------
app = FastAPI(title="RedTeam Backend (Scaffold)")

# CORS — adjust origins list for production
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# include routers from your app.api package
app.include_router(users.router)
app.include_router(projects.router)
app.include_router(targets.router)
app.include_router(scans.router)


# Create tables at startup (good for dev; use Alembic in prod)
@app.on_event("startup")
def on_startup():
    LOG.info("Creating database tables (if not exist).")
    Base.metadata.create_all(bind=engine)


# ----- Pydantic models for scan endpoints -----
class ScanRequest(BaseModel):
    target: str
    max_pages: int = 100
    max_depth: int = 2


# ---- Scanning endpoints ----
@app.post("/api/scan/endpoints")
async def scan_endpoints(req: ScanRequest):
    """Crawl endpoints on the target. Runs in a threadpool to avoid blocking the event loop."""
    target = req.target
    LOG.info("Endpoint scan request: target=%s pages=%d depth=%d", target, req.max_pages, req.max_depth)
    try:
        fut = executor.submit(crawl_endpoints, target, req.max_pages, req.max_depth)
        endpoints = fut.result(timeout=120)
        if endpoints is None:
            endpoints = []
        return {"target": target, "endpoints": endpoints}
    except concurrent.futures.TimeoutError:
        LOG.exception("Crawl timed out for %s", target)
        raise HTTPException(status_code=504, detail="Crawl timed out")
    except Exception as e:
        LOG.exception("Crawl failed for %s: %s", target, str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/scan/subdomains")
async def scan_subdomains(req: ScanRequest):
    """Combine crt.sh query + bruteforce subdomain discovery."""
    raw_target = req.target
    target = normalize_domain(raw_target)
    LOG.info("Subdomain scan request: target=%s", target)
    try:
        fut_crt = executor.submit(query_crtsh, target)
        fut_bf = executor.submit(bruteforce, target)

        crt = fut_crt.result(timeout=60) or []
        bf = fut_bf.result(timeout=60) or []

        combined = sorted(set(crt) | set(bf))
        return {
            "target": target,
            "subdomains": combined,
            "crt_count": len(crt),
            "bruteforce_count": len(bf),
        }
    except concurrent.futures.TimeoutError:
        LOG.exception("Subdomain discovery timed out for %s", target)
        raise HTTPException(status_code=504, detail="Subdomain discovery timed out")
    except Exception as e:
        LOG.exception("Subdomain discovery failed for %s: %s", target, str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/health")
async def health():
    return {"status": "ok"}


# ---- SSE streaming endpoint for real-time crawl progress ----
@app.get("/api/stream-crawl")
async def stream_crawl(target: str, max_pages: int = 100, max_depth: int = 2, timeout: float = 6.0):
    LOG.info("SSE connection requested for target=%s max_pages=%d max_depth=%d", target, max_pages, max_depth)

    q: "queue.Queue[Optional[dict]]" = queue.Queue()
    last_payload = {"progress": 0, "endpoints": []}

    def progress_callback(current_endpoints):
        nonlocal last_payload
        payload = {
            "progress": min(100, int((len(current_endpoints) / max(1, max_pages)) * 100)),
            "endpoints": current_endpoints,
        }
        last_payload = payload
        q.put(payload)

    def run_crawl():
        try:
            crawl_endpoints(target, max_pages=max_pages, max_depth=max_depth, timeout=timeout, progress_callback=progress_callback)
        except Exception as e:
            LOG.exception("crawl failed during SSE for %s: %s", target, e)
            q.put({"error": str(e), "progress": 0, "endpoints": []})
        finally:
            q.put(None)

    thread = threading.Thread(target=run_crawl, daemon=True)
    thread.start()

    def event_generator():
        yield f"data: {json.dumps({'progress': 0, 'endpoints': []})}\n\n"
        while True:
            item = q.get()
            if item is None:
                final = {"progress": 100, "endpoints": last_payload.get("endpoints", [])}
                yield f"data: {json.dumps(final)}\n\n"
                break

            if isinstance(item, dict) and item.get("error"):
                err_payload = {
                    "progress": item.get("progress", 0),
                    "endpoints": item.get("endpoints", []),
                    "error": item.get("error"),
                }
                yield f"data: {json.dumps(err_payload)}\n\n"
                break

            if "endpoints" not in item:
                item["endpoints"] = []
            if "progress" not in item:
                item["progress"] = min(100, int((len(item.get("endpoints", [])) / max(1, max_pages)) * 100))

            last_payload = item
            yield f"data: {json.dumps(item)}\n\n"
            time.sleep(0.01)

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=headers)


# ===============================================================
# 🔥 NEW SECTION: WebSocket endpoint for live log streaming
# ===============================================================

connected_clients: Set[WebSocket] = set()
# connected_clients: List[WebSocket] = []
clients_lock = asyncio.Lock()

@app.websocket("/ws/logs")
async def websocket_logs_endpoint(websocket: WebSocket):
    await websocket.accept()
    client_info = websocket.client
    LOG.info("WebSocket client connected: %s", client_info)

    # register
    async with clients_lock:
        connected_clients.append(websocket)

    try:
        # keep the connection alive and send periodic simulated logs
        while True:
            log_entry = {
                "module": random.choice(["Crawler", "VulnerabilityScanner"]),
                "status": random.choice(["success", "failed", "error"]),
                "endpoint": f"https://target-{random.randint(1,100)}.com/api",
                "payload": "' OR '1'='1",
                "message": random.choice([
                    "SQLi payload detected",
                    "Scan completed successfully",
                    "Request timeout",
                    "Payload blocked by WAF",
                ]),
                "latency": random.randint(50, 900),
                "timestamp": datetime.utcnow().isoformat(),
            }
            # send one message to this websocket (keeps it active)
            try:
                await websocket.send_text(json.dumps(log_entry))
            except Exception as e:
                LOG.warning("Failed to send to websocket %s: %s", client_info, e)
                break
            await asyncio.sleep(2)
    except WebSocketDisconnect:
        LOG.info("WebSocket disconnected (exception): %s", client_info)
    finally:
        # deregister and log closure
        async with clients_lock:
            if websocket in connected_clients:
                connected_clients.remove(websocket)
        LOG.info("WebSocket connection closed: %s", client_info)


# Broadcast helper (use this in Crawler/VulnerabilityScanner)
async def send_log_to_clients(log_data: Dict):
    """Send a real-time log message to all connected WebSocket clients."""
    text = json.dumps(log_data, default=str)
    remove_these = []
    async with clients_lock:
        for client in list(connected_clients):
            try:
                await client.send_text(text)
            except Exception as e:
                LOG.warning("Removing dead websocket client due to send error: %s", e)
                remove_these.append(client)
        for c in remove_these:
            if c in connected_clients:
                connected_clients.remove(c)



# -----------------------------------------------------------------
# POST endpoint for modules to push logs into websocket broadcast
# -----------------------------------------------------------------
@app.post("/api/logs")
async def receive_log(request: Request):
    """
    Receive a JSON log from internal modules (crawler / scanner) and broadcast
    to all websocket clients. Returns immediately (broadcast runs in background).
    """
    try:
        payload = await request.json()
    except Exception:
        return {"ok": False, "error": "invalid-json"}

    # Ensure some base fields
    payload.setdefault("timestamp", datetime.utcnow().isoformat())
    payload.setdefault("module", "unknown")
    payload.setdefault("status", "success")

    # schedule broadcast but don't await here (non-blocking)
    try:
        asyncio.create_task(send_log_to_clients(payload))
    except Exception as e:
        LOG.error("Failed to schedule broadcast task: %s", e)

    return {"ok": True}


# ===============================================================






@app.get("/api/logs")
async def get_logs():
    return {"logs": "Your logs here"}



@app.get("/")
def root():
    return {"ok": True, "msg": "redteam-backend scaffold. Ensure run_scan_on_target is only executed in authorized environments."}


# Optional: uvicorn entrypoint if you run `python main.py`
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
