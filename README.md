# Turnstone Clone — local-first second brain (MVP)

An original implementation inspired by Turnstone's product concept
(local-first AI workspace, shared context across multiple agent roles),
built from scratch — **not** a copy of their code, which is closed-source.
This is a local-files-only MVP: continuously indexes a folder you choose,
builds a "memory" of durable facts about you, and lets multiple agent
roles answer questions grounded in that shared context — all running
free, fully local, via Ollama.

## What it actually does

1. You point it at a folder (e.g. `~/Notes`, `~/Documents`).
2. A background watcher indexes every `.txt`/`.md`/`.pdf`/`.docx` file
   in it, and re-indexes automatically whenever a file changes.
3. On demand, it distills durable facts from what's indexed — preferences,
   writing style, recurring topics — into a separate "memory" store.
4. You chat with one of several agent roles (Chief of Staff, Researcher).
   Every role can search both the raw file index and the memory store —
   that's the "shared context" idea: no re-explaining yourself per agent.

## Architecture

```mermaid
graph TD
    W[Watched Folder] -->|watchdog events| WM[WatchManager]
    WM --> FI[file_indexer]
    FI --> VS1[(Chroma: file_chunks)]
    FI --> DB[(SQLite: metadata)]

    VS1 --> MEM[memory.build_memory]
    MEM --> VS2[(Chroma: memories)]
    MEM --> DB

    UI[Browser UI] -->|/api/chat| API[FastAPI]
    API --> ORCH[LangGraph agent]
    ORCH -->|search_context| VS1
    ORCH -->|search_memory| VS2
    ORCH --> LLM[(Ollama, local)]
```

## Project layout

```
config.py                  # settings
core/
  db.py                     # SQLite: watch folders, indexed files, memories, chat history
  vector_store.py           # Chroma wrapper, two collections
  file_indexer.py           # load/chunk/embed a file, incremental full reindex
  watcher.py                # watchdog-based folder monitor, debounced
  memory.py                 # LLM extraction of durable facts
agents/
  roles.py                  # role registry (system prompts)
  tools.py                  # search_context, search_memory — shared by all roles
  orchestrator.py           # LangGraph tool-calling loop, cached per role
api/main.py                 # FastAPI app + lifespan-managed watcher
web/                        # plain HTML/CSS/JS frontend, no build step
scripts/init_db.py          # optional manual DB init
tests/                      # fully mocked, run offline
```

## Setup

1. **Install Ollama** ([ollama.com](https://ollama.com)) and pull a model:
   ```bash
   ollama pull llama3.2
   ```
2. **Install dependencies:**
   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. **Configure:**
   ```bash
   cp .env.example .env   # defaults already point at local Ollama, no key needed
   ```
4. **Run:**
   ```bash
   uvicorn api.main:app --reload
   ```
5. Open **http://localhost:8000** — add a folder to watch in the sidebar,
   click "Reindex now" the first time, then chat with either role.
6. Click "Build memory from indexed files" once you have a few files
   indexed to populate the memory panel.
7. **Test** (no live services needed):
   ```bash
   pytest -v
   ```
8. **Run browser end-to-end tests:** install the Playwright browser once, then run:
  ```bash
  python -m playwright install chromium
  pytest -v tests/playwright_e2e.py
  ```
  The E2E test starts an isolated local server and mocks AI-dependent API
  responses, so it does not require Ollama or modify the normal app database.

## Design decisions

- **Two Chroma collections, not one.** Raw file content and distilled
  "memory" facts answer different kinds of questions — conflating them
  in one index would blur "what did I write" with "what do you know
  about me."
- **Debounced, incremental watcher.** Editors fire multiple write events
  per save; naive re-indexing on every event would hammer the embedding
  model. `full_reindex` also skips unchanged files via mtime comparison,
  so re-running it on a large corpus is cheap.
- **Hand-rolled ReAct loop (bind_tools + ToolNode) instead of a prebuilt
  agent helper.** Makes the control flow explicit and version-stable
  rather than depending on a higher-level API that's changed shape
  across LangGraph releases.
- **Memory extraction is manually triggered, not automatic per file
  change.** Running an LLM extraction on every save would be slow and
  noisy; batching it into an explicit "build memory" action keeps it
  predictable and demoable.
- **role-agnostic tool layer.** Every role gets the exact same two
  tools; personality/behavior differences come entirely from the system
  prompt. Adding a new role (once there's an integration to back it) is
  a one-line addition to `roles.py`, not new plumbing.

## Honest scope notes

This is a working local-files MVP of the *idea*, not a reproduction of
Turnstone's actual product or code (which is closed-source and has real
integrations — Gmail, Calendar, Slack, Drive — via Composio, plus a
native Mac app, encrypted BYOM key storage, and presumably a lot of
polish this doesn't have).

## Natural next steps

- A real integration (start with local `.ics` calendar files or a
  read-only Gmail connector) to justify an Inbox Manager/GTM role
- Encrypted BYOM key storage + a cloud-model option (OpenAI/Anthropic)
  alongside Ollama, gated behind a settings screen
- Streaming responses instead of waiting for the full agent turn