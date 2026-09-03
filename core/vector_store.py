"""
Two Chroma collections:
  - "file_chunks": semantic search over indexed local documents
  - "memories":    semantic search over extracted durable facts
    (preferences, writing style, work history — see core/memory.py)

Kept as two collections rather than one so agents can search "what did
I write" separately from "what do you know about me" when that
distinction matters for the answer.
"""
import logging

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings

from config import get_settings

logger = logging.getLogger(__name__)

_embeddings_singleton: HuggingFaceEmbeddings | None = None


def _embeddings() -> HuggingFaceEmbeddings:
    """Loading the embedding model is somewhat expensive — reuse one
    instance for the life of the process instead of reloading per call."""
    global _embeddings_singleton
    if _embeddings_singleton is None:
        settings = get_settings()
        _embeddings_singleton = HuggingFaceEmbeddings(model_name=settings.embedding_model)
    return _embeddings_singleton


def get_file_store() -> Chroma:
    settings = get_settings()
    return Chroma(
        collection_name="file_chunks",
        embedding_function=_embeddings(),
        persist_directory=settings.chroma_persist_dir,
    )


def get_memory_store() -> Chroma:
    settings = get_settings()
    return Chroma(
        collection_name="memories",
        embedding_function=_embeddings(),
        persist_directory=settings.chroma_persist_dir,
    )


def add_file_chunks(chunks: list[Document]) -> None:
    if not chunks:
        return
    store = get_file_store()
    ids = [f"{c.metadata['source']}::{i}" for i, c in enumerate(chunks)]
    store.add_documents(chunks, ids=ids)


def delete_file_chunks(source_path: str) -> None:
    """Remove all chunks belonging to a file — called before re-indexing
    a changed file, and when a file is deleted, so stale chunks don't
    linger and pollute future search results."""
    store = get_file_store()
    try:
        store._collection.delete(where={"source": source_path})
    except Exception:
        logger.exception("Failed to delete existing chunks for %s (may not have existed)", source_path)


def search_files(query: str, k: int | None = None) -> list[Document]:
    settings = get_settings()
    store = get_file_store()
    return store.similarity_search(query, k=k or settings.retriever_k)


def add_memory_embedding(content: str, category: str) -> None:
    store = get_memory_store()
    store.add_documents([Document(page_content=content, metadata={"category": category})])


def search_memories(query: str, k: int | None = None) -> list[Document]:
    settings = get_settings()
    store = get_memory_store()
    return store.similarity_search(query, k=k or settings.retriever_k)


def sample_recent_file_chunks(limit: int = 50) -> list[Document]:
    """Grabs a sample of indexed chunks for memory extraction. Uses the
    Chroma collection's raw .get() rather than similarity search, since
    there's no query at this point — we want a general sample, not
    results ranked against anything."""
    store = get_file_store()
    raw = store._collection.get(limit=limit, include=["documents", "metadatas"])
    docs = raw.get("documents") or []
    metas = raw.get("metadatas") or []
    return [Document(page_content=d, metadata=m or {}) for d, m in zip(docs, metas)]
