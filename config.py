"""
Central config. Everything environment-dependent lives here.
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM (Ollama — free, local, no API key)
    ollama_base_url: str = "http://localhost:11434"
    chat_model: str = "llama3.2"  # smaller/faster than llama3.1; swap to qwen2.5 if tool-calling is flaky
    llm_temperature: float = 0.0

    # Embeddings (local HuggingFace model — free, no API key)
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Storage
    db_path: str = "./data/turnstone.db"
    chroma_persist_dir: str = "./data/chroma"

    # Indexing
    chunk_size: int = 800
    chunk_overlap: int = 120
    watch_debounce_seconds: float = 2.0
    supported_extensions: tuple[str, ...] = (".txt", ".md", ".pdf", ".docx")

    # Agent
    max_agent_iterations: int = 6
    retriever_k: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
