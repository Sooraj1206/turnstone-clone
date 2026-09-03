"""
FastAPI app: serves the JSON API under /api/* and the static frontend
at /. The watcher starts on app startup and stops cleanly on shutdown.

Run with: uvicorn api.main:app --reload
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agents.orchestrator import run_agent
from agents.roles import list_roles
from core import db, file_indexer
from core.memory import build_memory
from core.watcher import WatchManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

watch_manager = WatchManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    watch_manager.start()
    logger.info("Turnstone-clone backend ready")
    yield
    watch_manager.stop()


app = FastAPI(title="Turnstone Clone", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="web"), name="static")


@app.get("/")
def index():
    return FileResponse("web/index.html")


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---- roles ----

@app.get("/api/roles")
def roles():
    return list_roles()


# ---- chat ----

class ChatRequest(BaseModel):
    role_id: str
    message: str


@app.post("/api/chat")
def chat(request: ChatRequest):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="message must not be empty")

    history_rows = db.get_chat_history(request.role_id, limit=10)
    history = [(row["speaker"], row["content"]) for row in history_rows]

    try:
        answer = run_agent(request.role_id, request.message, history)
    except KeyError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("Agent run failed for role=%s", request.role_id)
        raise HTTPException(status_code=500, detail="Agent failed to produce a response")

    db.add_chat_message(request.role_id, "user", request.message)
    db.add_chat_message(request.role_id, "assistant", answer)
    return {"answer": answer}


@app.get("/api/chat/{role_id}/history")
def chat_history(role_id: str):
    rows = db.get_chat_history(role_id, limit=50)
    return [{"speaker": r["speaker"], "content": r["content"]} for r in rows]


# ---- watch folders ----

class FolderRequest(BaseModel):
    path: str


@app.get("/api/folders")
def folders():
    return db.list_watch_folders()


@app.post("/api/folders")
def add_folder(request: FolderRequest):
    import os
    if not os.path.isdir(request.path):
        raise HTTPException(status_code=400, detail=f"Not a directory: {request.path}")
    db.add_watch_folder(request.path)
    watch_manager.add_folder(request.path)
    return {"status": "watching", "path": request.path}


@app.delete("/api/folders")
def remove_folder(request: FolderRequest):
    db.remove_watch_folder(request.path)
    watch_manager.remove_folder(request.path)
    return {"status": "removed", "path": request.path}


# ---- indexing ----

@app.get("/api/files")
def files():
    rows = db.list_indexed_files()
    return [
        {"path": r["path"], "chunk_count": r["chunk_count"], "last_indexed": r["last_indexed"]}
        for r in rows
    ]


@app.post("/api/reindex")
def reindex():
    result = file_indexer.full_reindex()
    return result


# ---- memory ----

@app.get("/api/memories")
def memories():
    rows = db.list_memories()
    return [
        {"category": r["category"], "content": r["content"], "created_at": r["created_at"]}
        for r in rows
    ]


@app.post("/api/memories/build")
def build_memories():
    count = build_memory()
    return {"facts_added": count}
