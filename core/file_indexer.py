"""
Loads a single file (by extension), splits it into chunks, embeds them,
and records it in SQLite. This is the unit the watcher calls on every
create/modify event, and what a full reindex calls per file.
"""
import logging
import os
import time
from pathlib import Path

from langchain_community.document_loaders import Docx2txtLoader, PyPDFLoader, TextLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import get_settings
from core import db
from core.vector_store import add_file_chunks, delete_file_chunks

logger = logging.getLogger(__name__)

_LOADERS = {
    ".txt": lambda p: TextLoader(p, encoding="utf-8"),
    ".md": lambda p: TextLoader(p, encoding="utf-8"),
    ".pdf": PyPDFLoader,
    ".docx": Docx2txtLoader,
}


def is_supported(path: str) -> bool:
    settings = get_settings()
    return Path(path).suffix.lower() in settings.supported_extensions


def _load(path: str) -> list[Document]:
    ext = Path(path).suffix.lower()
    loader_factory = _LOADERS.get(ext)
    if loader_factory is None:
        raise ValueError(f"Unsupported file type: {ext}")
    return loader_factory(path).load()


def index_file(path: str) -> int:
    """(Re)index a single file: remove any old chunks, load + chunk +
    embed the current content, record it. Returns the chunk count.
    Safe to call repeatedly — always fully replaces prior chunks for
    this path rather than appending, so it can't duplicate."""
    settings = get_settings()

    if not os.path.exists(path):
        logger.warning("index_file called on missing path, treating as delete: %s", path)
        remove_file(path)
        return 0

    if not is_supported(path):
        return 0

    try:
        docs = _load(path)
    except Exception:
        logger.exception("Failed to load %s — skipping", path)
        return 0

    for doc in docs:
        doc.metadata["source"] = path
        doc.metadata["indexed_at"] = time.time()

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    chunks = splitter.split_documents(docs)

    delete_file_chunks(path)
    add_file_chunks(chunks)
    db.upsert_indexed_file(path, os.path.getmtime(path), len(chunks))

    logger.info("Indexed %s -> %d chunks", path, len(chunks))
    return len(chunks)


def remove_file(path: str) -> None:
    delete_file_chunks(path)
    db.remove_indexed_file(path)
    logger.info("Removed %s from index", path)


def full_reindex() -> dict:
    """Walk every watched folder and (re)index every supported file.
    Skips files whose mtime hasn't changed since last index — makes
    re-running this cheap on an already-indexed corpus."""
    folders = db.list_watch_folders()
    indexed, skipped, failed = 0, 0, 0

    for folder in folders:
        if not os.path.isdir(folder):
            logger.warning("Watched folder no longer exists: %s", folder)
            continue

        for root, _, filenames in os.walk(folder):
            for filename in filenames:
                path = os.path.join(root, filename)
                if not is_supported(path):
                    continue

                existing = db.get_indexed_file(path)
                mtime = os.path.getmtime(path)
                if existing and existing["last_modified"] >= mtime:
                    skipped += 1
                    continue

                try:
                    index_file(path)
                    indexed += 1
                except Exception:
                    logger.exception("Failed during full reindex: %s", path)
                    failed += 1

    return {"indexed": indexed, "skipped": skipped, "failed": failed}