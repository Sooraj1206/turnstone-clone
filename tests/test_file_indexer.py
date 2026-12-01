from core import db, file_indexer


def test_full_reindex_counts_loader_errors_as_failed(tmp_path, monkeypatch):
    (tmp_path / "broken.txt").write_text("content", encoding="utf-8")
    monkeypatch.setattr(db, "list_watch_folders", lambda: [str(tmp_path)])
    monkeypatch.setattr(db, "get_indexed_file", lambda path: None)

    def fail_load(path):
        raise OSError("file cannot be read")

    monkeypatch.setattr(file_indexer, "_load", fail_load)

    assert file_indexer.full_reindex() == {"indexed": 0, "skipped": 0, "failed": 1}


def test_full_reindex_continues_after_mtime_error(tmp_path, monkeypatch):
    (tmp_path / "racing.txt").write_text("content", encoding="utf-8")
    monkeypatch.setattr(db, "list_watch_folders", lambda: [str(tmp_path)])
    monkeypatch.setattr(db, "get_indexed_file", lambda path: None)

    def fail_stat(path):
        raise OSError("file disappeared during scan")

    monkeypatch.setattr(file_indexer.os.path, "getmtime", fail_stat)

    assert file_indexer.full_reindex() == {"indexed": 0, "skipped": 0, "failed": 1}