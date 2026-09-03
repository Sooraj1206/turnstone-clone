"""
Watches all folders currently in the watch_folders table and keeps the
index in sync automatically — this is what makes it "continuously
updates," not just a one-time ingestion script.

Debounced per-path: editors often fire several modify events for one
save, so each event resets a short timer rather than indexing on every
single event.
"""
import logging
import threading

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from config import get_settings
from core import db, file_indexer

logger = logging.getLogger(__name__)


class _DebouncedHandler(FileSystemEventHandler):
    def __init__(self):
        self._timers: dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    def _schedule(self, path: str, fn) -> None:
        settings = get_settings()
        with self._lock:
            existing = self._timers.get(path)
            if existing:
                existing.cancel()
            timer = threading.Timer(settings.watch_debounce_seconds, fn, args=(path,))
            timer.daemon = True
            self._timers[path] = timer
            timer.start()

    def on_created(self, event):
        if not event.is_directory:
            self._schedule(event.src_path, self._index)

    def on_modified(self, event):
        if not event.is_directory:
            self._schedule(event.src_path, self._index)

    def on_deleted(self, event):
        if not event.is_directory:
            self._schedule(event.src_path, self._remove)

    def on_moved(self, event):
        if not event.is_directory:
            self._schedule(event.src_path, self._remove)
            self._schedule(event.dest_path, self._index)

    @staticmethod
    def _index(path: str) -> None:
        try:
            file_indexer.index_file(path)
        except Exception:
            logger.exception("Watcher-triggered index failed for %s", path)

    @staticmethod
    def _remove(path: str) -> None:
        try:
            file_indexer.remove_file(path)
        except Exception:
            logger.exception("Watcher-triggered removal failed for %s", path)


class WatchManager:
    """Wraps a single watchdog Observer and lets folders be added/removed
    at runtime as the user edits their watch list from the UI, without
    restarting the app."""

    def __init__(self):
        self._observer = Observer()
        self._handler = _DebouncedHandler()
        self._watches: dict[str, object] = {}  # folder path -> observer watch handle
        self._started = False

    def start(self) -> None:
        for folder in db.list_watch_folders():
            self.add_folder(folder)
        self._observer.start()
        self._started = True
        logger.info("File watcher started for %d folder(s)", len(self._watches))

    def stop(self) -> None:
        if self._started:
            self._observer.stop()
            self._observer.join(timeout=5)

    def add_folder(self, path: str) -> None:
        if path in self._watches:
            return
        watch = self._observer.schedule(self._handler, path, recursive=True)
        self._watches[path] = watch
        logger.info("Now watching: %s", path)

    def remove_folder(self, path: str) -> None:
        watch = self._watches.pop(path, None)
        if watch:
            self._observer.unschedule(watch)
            logger.info("Stopped watching: %s", path)
