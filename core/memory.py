"""
Builds the "memory" layer — durable facts about the user distilled from
their indexed files, distinct from raw chunk search. This is what makes
agents feel like they "already know you" rather than just being able to
grep your files: preferences, writing style, recurring work topics.

Triggered manually via POST /api/memories/build for now (simplest to
reason about and to demo) rather than running automatically after every
file change, which would re-run an LLM call on every keystroke-adjacent
save and get expensive/noisy fast.
"""
import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from config import get_settings
from core import db
from core.vector_store import add_memory_embedding, sample_recent_file_chunks

logger = logging.getLogger(__name__)


class MemoryFact(BaseModel):
    category: str = Field(description="One of: preference, writing_style, work_history, fact")
    content: str = Field(description="A single, self-contained fact stated concisely")


class MemoryExtraction(BaseModel):
    facts: list[MemoryFact] = Field(default_factory=list)


def _llm() -> ChatOllama:
    settings = get_settings()
    return ChatOllama(
        model=settings.chat_model,
        base_url=settings.ollama_base_url,
        temperature=0,
        keep_alive="30m",
    )


def build_memory(sample_size: int = 40) -> int:
    """Sample indexed content, extract durable facts, store them in both
    SQLite (for listing/browsing in the UI) and the memory vector store
    (for semantic search by agents). Returns the number of facts added."""
    chunks = sample_recent_file_chunks(limit=sample_size)
    if not chunks:
        logger.info("No indexed content yet — nothing to extract memory from")
        return 0

    combined_text = "\n---\n".join(c.page_content for c in chunks)[:8000]

    structured_llm = _llm().with_structured_output(MemoryExtraction)
    try:
        extraction = structured_llm.invoke([
            SystemMessage(content=(
                "You are building a profile of a person from their personal documents. "
                "Extract durable facts worth remembering long-term: stated preferences, "
                "recognizable writing style traits, and recurring work topics/history. "
                "Do not extract one-off details that only matter in context. "
                "Only extract what's actually supported by the text — do not infer or guess."
            )),
            HumanMessage(content=combined_text),
        ])
    except Exception:
        logger.exception("Memory extraction failed")
        return 0

    for fact in extraction.facts:
        db.add_memory(category=fact.category, content=fact.content, source="auto-extracted")
        add_memory_embedding(fact.content, fact.category)

    logger.info("Extracted %d memory facts", len(extraction.facts))
    return len(extraction.facts)
