"""
Tests run offline — no Ollama, no real filesystem watching needed.
DB tests use a temp sqlite file per test via monkeypatching get_settings.
"""
import time
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agents.orchestrator import _should_continue
from agents.roles import get_role, list_roles


class TestRoles:
    def test_known_roles_resolve(self):
        assert get_role("chief_of_staff")["name"] == "Chief of Staff"
        assert get_role("researcher")["name"] == "Researcher"

    def test_unknown_role_raises(self):
        with pytest.raises(KeyError):
            get_role("gtm_assistant")  # not implemented yet — no CRM integration to back it

    def test_list_roles_shape(self):
        roles = list_roles()
        assert all({"id", "name"} <= set(r.keys()) for r in roles)


class TestShouldContinue:
    def test_no_tool_calls_ends(self):
        state = {"messages": [HumanMessage(content="hi"), AIMessage(content="hello")]}
        assert _should_continue(state) == "end"

    def test_tool_calls_present_routes_to_tools(self):
        ai_msg = AIMessage(content="", tool_calls=[
            {"name": "search_context", "args": {"query": "x"}, "id": "1"}
        ])
        state = {"messages": [HumanMessage(content="hi"), ai_msg]}
        assert _should_continue(state) == "tools"


class TestDb:
    @pytest.fixture(autouse=True)
    def temp_db(self, tmp_path, monkeypatch):
        from config import get_settings
        get_settings.cache_clear()
        monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
        yield
        get_settings.cache_clear()

    def test_watch_folder_roundtrip(self):
        from core import db
        db.init_db()
        db.add_watch_folder("/tmp/notes")
        assert "/tmp/notes" in db.list_watch_folders()
        db.remove_watch_folder("/tmp/notes")
        assert "/tmp/notes" not in db.list_watch_folders()

    def test_indexed_file_upsert_is_idempotent(self):
        from core import db
        db.init_db()
        db.upsert_indexed_file("/tmp/a.txt", last_modified=100.0, chunk_count=3)
        db.upsert_indexed_file("/tmp/a.txt", last_modified=200.0, chunk_count=5)
        files = db.list_indexed_files()
        assert len(files) == 1
        assert files[0]["chunk_count"] == 5

    def test_memory_and_chat_history(self):
        from core import db
        db.init_db()
        db.add_memory("preference", "Prefers concise answers")
        assert len(db.list_memories()) == 1

        db.add_chat_message("researcher", "user", "hello")
        db.add_chat_message("researcher", "assistant", "hi there")
        history = db.get_chat_history("researcher")
        assert [h["speaker"] for h in history] == ["user", "assistant"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
