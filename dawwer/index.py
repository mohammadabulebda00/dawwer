"""A local search index in one SQLite file."""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable

from . import text as T
from .extract import KIND_OF, Skip, Stopped, extract

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY,
    path TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    mtime_ns INTEGER,
    status TEXT NOT NULL,
    ocr INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    place TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_file ON chunks(file_id);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(
    name, body, tokenize = 'unicode61 remove_diacritics 2'
);
"""

SKIP_DIRS = {"node_modules", ".git", ".svn", ".hg", "__pycache__", ".venv", "venv", "site-packages",
             "$recycle.bin", "system volume information", "appdata", ".cache", ".idea", ".vs", "windows",
             "program files", "program files (x86)", "programdata"}

# Windows attributes for files that live only in the cloud (OneDrive "online-only").
_RECALL = 0x00400000 | 0x00040000 | 0x00001000
_SYSTEM, _REPARSE = 0x4, 0x400


def default_db() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    folder = os.path.join(base, "Dawwer")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "index.db")


@dataclass
class Progress:
    found: int = 0
    done: int = 0
    added: int = 0
    unchanged: int = 0
    removed: int = 0
    skipped: int = 0
    failed: int = 0
    current: str = ""
    phase: str = "files"
    ocr_total: int = 0
    ocr_done: int = 0
    finished: bool = False
    started: float = field(default_factory=time.time)


@dataclass
class Hit:
    path: str
    name: str
    kind: str
    place: str
    snippet: list
    size: int
    mtime: float
    places: list = field(default_factory=list)  # every page / sheet / slide that matches


def under(path: str, roots: list[str]) -> bool:
    """True when path is one of the folders or inside one."""
    path = os.path.normcase(path)
    return any(path == root or path.startswith(root + os.sep) for root in roots)


def folder_keys(folders: Iterable[str]) -> list[str]:
    return [os.path.normcase(os.path.abspath(f)).rstrip("\\/") for f in folders]


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
    conn.executescript(SCHEMA)
    def has_timestamp():
        return any(row[1] == "mtime_ns" for row in conn.execute("PRAGMA table_info(files)"))

    if not has_timestamp():
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if not has_timestamp():
                conn.execute("ALTER TABLE files ADD COLUMN mtime_ns INTEGER")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=NORMAL")  # safe with WAL, and much faster while indexing
    return conn


def online_only(entry: os.DirEntry) -> bool:
    try:
        attrs = entry.stat(follow_symlinks=False).st_file_attributes
    except (AttributeError, OSError):
        return False
    return bool(attrs & _RECALL)


def walk(folders: Iterable[str]) -> Iterable[os.DirEntry]:
    """Every supported file under the folders. Links, junctions and cloud-only files are skipped."""
    stack = [os.path.abspath(f) for f in folders if os.path.isdir(f)]
    seen = set()
    while stack:
        folder = stack.pop()
        key = os.path.normcase(folder)
        if key in seen:
            continue
        seen.add(key)
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_symlink() or (hasattr(entry, "is_junction") and entry.is_junction()):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    name = entry.name.lower()
                    if name in SKIP_DIRS or name.startswith("."):
                        continue
                    attrs = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
                    if attrs & (_SYSTEM | _REPARSE):
                        continue
                    stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    if entry.name.startswith("~$") or os.path.splitext(entry.name)[1].lower() not in KIND_OF:
                        continue
                    if online_only(entry):
                        continue
                    yield entry
            except OSError:
                continue


class Index:
    def __init__(self, path: str | None = None):
        self.path = path or default_db()
        self.conn = connect(self.path)
        self.lock = threading.Lock()

    # ---------------------------------------------------------------- building
    def update(self, folders: list[str], use_ocr: bool = True,
               progress: Callable[[Progress], None] | None = None,
               stop: threading.Event | None = None, prune: bool = False) -> Progress:
        """Bring the index up to date for these folders. Safe to run while searching.

        Files indexed from other folders stay, unless prune is set: then `folders` is the
        complete list and everything outside it is dropped.

        Pass 1 reads new and changed files without OCR, so text documents are
        searchable within minutes. Pass 2 runs OCR on images and scanned PDF
        pages, which is slow, in the background.
        """
        conn = connect(self.path)
        state = Progress()
        stopped = lambda: bool(stop and stop.is_set())
        tick = [time.time()]

        def report(force: bool = False) -> None:
            if progress and (force or time.time() - tick[0] > 0.1):
                tick[0] = time.time()
                progress(state)

        def commit() -> None:
            if time.time() - tick_commit[0] > 2:
                conn.commit()
                tick_commit[0] = time.time()
        tick_commit = [time.time()]

        roots = folder_keys(folders)
        known = {row[0]: row[1:] for row in conn.execute("SELECT path, id, size, mtime_ns, status FROM files")
                 if prune or under(row[0], roots)}
        present = set()
        for entry in walk(folders):
            if stopped():
                break
            state.found += 1
            path = entry.path
            present.add(path)
            state.current = path
            try:
                info = entry.stat()
            except OSError:
                state.failed += 1
                state.done += 1
                continue
            old = known.get(path)
            if old and old[1] == info.st_size and old[2] == info.st_mtime_ns and not old[3].startswith("error:"):
                state.unchanged += 1
            else:
                self._read(conn, path, entry.name, info, False, old[0] if old else None, state)
                commit()
            state.done += 1
            report()

        if not stopped():
            # A drive that is unplugged or a network share that is offline keeps its files.
            online = folder_keys(f for f in folders if os.path.isdir(f))
            for path, (file_id, *_rest) in known.items():
                if path in present:
                    continue
                gone = under(path, online) and not os.path.exists(path)
                if gone or (prune and not under(path, roots)):
                    with self.lock:
                        self._delete(conn, file_id)
                    state.removed += 1
        conn.commit()

        if use_ocr and not stopped():
            conn.execute("CREATE TEMP TABLE pending AS SELECT id, path FROM files "
                         "WHERE ocr=0 ORDER BY kind='image', size")

            def scoped_rows():
                cursor = conn.execute("SELECT id, path FROM pending ORDER BY rowid")
                while batch := cursor.fetchmany(128):
                    for row in batch:
                        if row[1] in present:
                            yield row

            state.phase, state.ocr_total, state.ocr_done = "ocr", sum(1 for _ in scoped_rows()), 0
            report(True)
            for file_id, path in scoped_rows():
                if stopped():
                    break
                state.current = path
                try:
                    info = os.stat(path)
                except OSError:
                    state.ocr_done += 1
                    continue
                try:
                    self._read(conn, path, os.path.basename(path), info, True, file_id, state, stopped)
                except Stopped:
                    break  # stays marked as not read, so the next run does it
                state.ocr_done += 1
                commit()
                report()

        conn.commit()
        if state.added > 200 or state.removed > 200:
            conn.execute("INSERT INTO search(search) VALUES ('optimize')")
            conn.commit()
        conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
        conn.close()
        state.finished = not stopped()
        state.current = ""
        report(True)
        return state

    def _read(self, conn, path, name, info, use_ocr, old_id, state, stop=None) -> None:
        flags: dict = {}
        try:
            parts = extract(path, use_ocr, flags, stop)
            status = "ok"
        except Stopped:
            raise
        except Skip as reason:
            parts, status = [], f"skip:{reason}"
        except Exception as error:  # A broken file must never stop the index.
            parts, status = [], f"error:{type(error).__name__}"
        done_ocr = use_ocr or not flags.get("needs_ocr")
        with self.lock:
            self._store(conn, path, name, info, parts, status, done_ocr, old_id)
        if not use_ocr:
            if status == "ok":
                state.added += 1
            elif status.startswith("skip"):
                state.skipped += 1
            else:
                state.failed += 1

    def _delete(self, conn, file_id: int) -> None:
        conn.execute("DELETE FROM search WHERE rowid IN (SELECT id FROM chunks WHERE file_id=?)", (file_id,))
        conn.execute("DELETE FROM chunks WHERE file_id=?", (file_id,))
        conn.execute("DELETE FROM files WHERE id=?", (file_id,))

    def _store(self, conn, path, name, info, parts, status, done_ocr, old_id) -> None:
        if old_id is not None:
            self._delete(conn, old_id)
        kind = KIND_OF.get(os.path.splitext(name)[1].lower(), "text")
        cur = conn.execute("INSERT INTO files(path, name, kind, size, mtime, mtime_ns, status, ocr) VALUES (?,?,?,?,?,?,?,?)",
                           (path, name, kind, info.st_size, info.st_mtime, info.st_mtime_ns, status, int(done_ocr)))
        file_id = cur.lastrowid
        name_index = T.index_text(os.path.splitext(name)[0].replace("_", " ").replace("-", " "))
        # Every file gets a name-only row, so a file is found by its name even when its text is empty.
        rows = [("", "")] + parts
        for place, body in rows:
            cur = conn.execute("INSERT INTO chunks(file_id, place, body) VALUES (?,?,?)", (file_id, place, body))
            conn.execute("INSERT INTO search(rowid, name, body) VALUES (?,?,?)",
                         (cur.lastrowid, name_index, T.index_text(body)))

    # ---------------------------------------------------------------- reading
    def search(self, query: str, kinds: set[str] | None = None, limit: int = 100,
               folders: list[str] | None = None, newest: bool = False) -> list[Hit]:
        match = T.fts_query(query)
        if not match:
            return []
        sql = """
            SELECT f.path, f.name, f.kind, c.place, c.body, f.size, f.mtime, bm25(search, 8.0, 1.0) AS rank
            FROM search JOIN chunks c ON c.id = search.rowid JOIN files f ON f.id = c.file_id
            WHERE search MATCH ? {kinds}
            ORDER BY {order}
        """
        args: list = [match]
        clause = ""
        if kinds:
            clause = "AND f.kind IN (%s)" % ",".join("?" * len(kinds))
            args += sorted(kinds)
        order = "f.mtime DESC, rank" if newest else "rank"
        roots = None if folders is None else folder_keys(folders)
        hits: dict[str, Hit] = {}
        bodies: dict[str, str] = {}
        extra = 0
        without = T.excluded_query(query)
        with self.lock:
            try:
                banned = set()
                if without:  # a word on any page leaves the whole file out
                    banned = {row[0] for row in self.conn.execute(
                        "SELECT DISTINCT f.path FROM search JOIN chunks c ON c.id = search.rowid "
                        "JOIN files f ON f.id = c.file_id WHERE search MATCH ?", (without,))}
                rows = self.conn.execute(sql.format(kinds=clause, order=order), args)
                for path, name, kind, place, body, size, mtime, _rank in rows:
                    if path in banned:
                        continue
                    hit = hits.get(path)
                    if hit is None:
                        if len(hits) >= limit:
                            extra += 1
                            if extra > 500:  # enough spare rows to complete the places of the files shown
                                break
                            continue
                        if roots is not None and not under(path, roots):
                            continue
                        hit = hits[path] = Hit(path, name, kind, "", [], size, mtime)
                    if body and path not in bodies:  # prefer a row with text over the name-only row
                        hit.place, bodies[path] = place, body
                    if place and place not in hit.places and len(hit.places) < 30:
                        hit.places.append(place)
            except sqlite3.OperationalError as error:
                raise RuntimeError(f"Search failed: {error}") from error
        for path, body in bodies.items():
            hits[path].snippet = T.snippet(body, query)
        for hit in hits.values():
            hit.places.sort(key=lambda p: [(0, int(x)) if x.isdecimal() else (1, x.casefold()) for x in p.split()])
        return list(hits.values())

    def preview(self, path: str) -> list[tuple[str, str]]:
        with self.lock:
            return self.conn.execute(
                "SELECT place, substr(body, 1, 3000) FROM chunks JOIN files ON files.id=chunks.file_id "
                "WHERE files.path=? AND body<>'' ORDER BY chunks.id LIMIT 10", (path,)).fetchall()

    def stats(self) -> dict:
        with self.lock:
            files = self.conn.execute("SELECT COUNT(*) FROM files WHERE status='ok'").fetchone()[0]
            total = self.conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        return {"files": files, "seen": total}

    def clear(self) -> None:
        with self.lock:
            self.conn.executescript("DELETE FROM search; DELETE FROM chunks; DELETE FROM files;")
            self.conn.commit()
            self.conn.execute("VACUUM")

    def close(self) -> None:
        self.conn.close()
