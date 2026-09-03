"""
Tools shared by every agent role — this is the "shared context" in
practice: every role calls into the same two stores, so what one agent
indexed or learned is immediately visible to every other role.
"""
from langchain_core.tools import tool

from core.vector_store import search_files, search_memories


@tool
def search_context(query: str) -> str:
    """Search the user's indexed local documents for content relevant to the query.
    Use this for questions about what's actually written in their files."""
    docs = search_files(query)
    if not docs:
        return "No relevant content found in indexed documents."
    return "\n\n".join(
        f"[{doc.metadata.get('source', 'unknown')}] {doc.page_content}" for doc in docs
    )


@tool
def search_memory(query: str) -> str:
    """Search durable facts remembered about the user (preferences, writing style,
    work history). Use this to personalize responses or recall stated preferences."""
    docs = search_memories(query)
    if not docs:
        return "No relevant memory found."
    return "\n".join(
        f"[{doc.metadata.get('category', 'fact')}] {doc.page_content}" for doc in docs
    )


TOOLS = [search_context, search_memory]
