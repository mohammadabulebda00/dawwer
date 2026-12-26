"""Dawwer as an MCP server: let AI agents search and read your local documents.

    dawwer mcp                         serve over stdio (Claude Code, Codex, Cursor, Claude Desktop...)
    dawwer mcp --folder "D:/Contracts"  also allow this folder

Agents get four tools: search_files, read_file, index_folders and index_status.
Everything stays on this computer. Nothing is written, moved or deleted, except Dawwer's own index.

Which files an agent may read: files inside the folders the Dawwer app indexes, folders passed with
--folder, and folders the agent itself asked to index with index_folders (your MCP client asks you
before that tool runs).
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import asdict
from typing import Any, Literal, Optional

from . import __version__
from .extract import KIND_OF, Skip, extract
from .index import Index, Progress

Kind = Literal["pdf", "word", "excel", "slides", "text", "image"]

INSTRUCTIONS = """\
Dawwer searches inside the user's local documents: PDF, Word, Excel, PowerPoint, OpenDocument, text files,
and scanned pages and images (read with the offline OCR built into Windows, Arabic and English).
Use search_files to find which files mention something, then read_file to read the relevant page.
Search understands Arabic spelling variants (أحمد = احمد, شهادة = شهاده) and ignores diacritics.
If search returns nothing because the index is empty, ask the user which folder to index, then call index_folders.
"""


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path)).rstrip("\\/")


class Service:
    """The state behind the tools. Kept apart from MCP so it can be tested directly."""

    def __init__(self, db: str | None = None, folders: list[str] | None = None, use_settings: bool = True):
        self.index = Index(db)
        self.folders: list[str] = []
        # Folders the agent indexes are saved with the app's own list, so the person can see and remove them.
        self.shared = use_settings and db is None
        if use_settings:
            from .settings import Settings

            self.folders += Settings.load().folders
        for folder in folders or []:
            self._allow(folder)
        self.progress: Progress | None = None
        self.indexing: list[str] = []
        self.thread: threading.Thread | None = None
        self.stop = threading.Event()

    def _allow(self, folder: str) -> str:
        folder = os.path.abspath(os.path.expanduser(folder))
        if _norm(folder) not in {_norm(f) for f in self.folders}:
            self.folders.append(folder)
        return folder

    def allowed(self, path: str) -> bool:
        # Resolve links first, so a shortcut inside an allowed folder can't reach outside it.
        target = _norm(os.path.realpath(path))
        for folder in self.folders:
            root = _norm(os.path.realpath(folder))
            if target == root or target.startswith(root + os.sep):
                return True
        return False

    # ---------------------------------------------------------------- tools
    def search(self, query: str, kinds: list[str] | None = None, limit: int = 10) -> dict[str, Any]:
        limit = max(1, min(int(limit), 50))
        hits = self.index.search(query, set(kinds) if kinds else None, limit, folders=self.folders)
        results = [{
            "path": h.path,
            "name": h.name,
            "kind": h.kind,
            "place": h.place or None,
            "all_places": h.places if len(h.places) > 1 else None,
            "snippet": "".join(s for s, _ in h.snippet),
            "modified": time.strftime("%Y-%m-%d", time.localtime(h.mtime)),
            "size_kb": round(h.size / 1024, 1),
        } for h in hits]
        out: dict[str, Any] = {"query": query, "results": results}
        if not results:
            stats = self.index.stats()
            if stats["seen"] == 0:
                out["note"] = ("The index is empty. Ask the user which folder holds their documents, "
                               "then call index_folders with it.")
            elif self.thread and self.thread.is_alive():
                out["note"] = "Indexing is still running; results may appear soon. Check index_status."
            else:
                out["note"] = "No matches. Try fewer or different words, or the other language."
        return out

    def read(self, path: str, place: str | None = None, offset: int = 0, max_chars: int = 20000) -> dict[str, Any]:
        path = os.path.abspath(os.path.expanduser(path))
        if not self.allowed(path):
            raise ValueError("This file is outside the folders Dawwer may read. Folders allowed: "
                             + (", ".join(self.folders) or "none yet; call index_folders first."))
        if not os.path.isfile(path):
            raise ValueError(f"No such file: {path}")
        if os.path.splitext(path)[1].lower() not in KIND_OF:
            raise ValueError("Dawwer can't read this type of file.")
        parts = self._cached(path)
        if parts is None:
            try:
                parts = extract(path, use_ocr=True)
            except Skip as reason:
                return {"path": path, "text": "", "note": f"No text found ({reason})."}
        places = [p for p, _ in parts if p]
        if place:
            wanted = place.strip().lower()
            if wanted.isdigit():
                wanted = f"page {wanted}"
            chosen = [(p, t) for p, t in parts if p.lower() == wanted]
            if not chosen:
                raise ValueError(f"No '{place}' in this file. It has: {', '.join(places[:60]) or 'one part'}")
            parts = chosen
        text = "\n\n".join(f"--- {p} ---\n{t}" if p else t for p, t in parts)
        max_chars = max(500, min(int(max_chars), 100_000))
        offset = max(0, int(offset))
        piece = text[offset: offset + max_chars]
        out: dict[str, Any] = {"path": path, "text": piece, "total_chars": len(text)}
        if places and not place:
            out["places"] = places if len(places) <= 60 else places[:60] + [f"... {len(places) - 60} more"]
        if offset + max_chars < len(text):
            out["next_offset"] = offset + max_chars
        return out

    def _cached(self, path: str) -> list[tuple[str, str]] | None:
        """Text already in the index, if the file hasn't changed since and OCR has run on it."""
        try:
            info = os.stat(path)
        except OSError:
            return None
        with self.index.lock:
            row = self.index.conn.execute(
                "SELECT id, size, mtime, status, ocr FROM files WHERE path=?", (path,)).fetchone()
            if not row or row[3] != "ok" or not row[4] or row[1] != info.st_size or abs(row[2] - info.st_mtime) >= 1:
                return None
            rows = self.index.conn.execute(
                "SELECT place, body FROM chunks WHERE file_id=? AND body != '' ORDER BY id", (row[0],)).fetchall()
        return rows or None

    def start_index(self, folders: list[str], ocr: bool = True) -> dict[str, Any]:
        missing = [f for f in folders if not os.path.isdir(os.path.expanduser(f))]
        if missing:
            raise ValueError(f"Not a folder: {', '.join(missing)}")
        if self.thread and self.thread.is_alive():
            return {"started": False, "note": "Indexing is already running.", **self.status()}
        chosen = [self._allow(f) for f in folders]
        if self.shared:
            from .settings import Settings

            settings = Settings.load()
            if settings.add_folders(chosen):
                settings.save()
        self.indexing = chosen
        self.progress = Progress()
        self.stop.clear()

        def run() -> None:
            # Every allowed folder is passed, so files in folders indexed earlier are not dropped.
            self.index.update(self.folders, use_ocr=ocr, progress=self._report, stop=self.stop)

        self.thread = threading.Thread(target=run, name="dawwer-index", daemon=True)
        self.thread.start()
        return {"started": True, "folders": chosen,
                "note": "Text files become searchable within minutes; scanned pages and images follow. "
                        "Call index_status to follow progress."}

    def _report(self, state: Progress) -> None:
        self.progress = state

    def status(self) -> dict[str, Any]:
        stats = self.index.stats()
        out: dict[str, Any] = {"version": __version__, "folders": self.folders,
                               "files_searchable": stats["files"], "files_seen": stats["seen"],
                               "running": bool(self.thread and self.thread.is_alive())}
        if self.progress:
            p = asdict(self.progress)
            out["progress"] = {k: p[k] for k in ("phase", "found", "done", "added", "unchanged", "removed",
                                                 "skipped", "failed", "ocr_total", "ocr_done", "finished")}
            out["progress"]["seconds"] = round(time.time() - self.progress.started)
        return out


def build_server(service: Service):
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations

    server = MCPServer("dawwer", title="Dawwer", version=__version__, instructions=INSTRUCTIONS,
                       website_url="https://github.com/mohammadabulebda00/dawwer")
    read_only = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                                open_world_hint=False)

    @server.tool(annotations=read_only)
    def search_files(query: str, kinds: Optional[list[Kind]] = None, limit: int = 10) -> dict[str, Any]:
        """Find local documents that contain words or a phrase. Full-text search over PDF, Word, Excel,
        PowerPoint, text files, emails, ebooks and OCR'd scans/images, in any language (Arabic-aware). Returns
        each matching file with the page/sheet/slide and a snippet, plus every place that matches.
        Use "quotes" for an exact phrase and -word to leave out files that contain a word.

        Args:
            query: words to find, e.g. 'invoice 2024' or '"termination clause"'
            kinds: only these file kinds: pdf, word, excel, slides, text, image
            limit: how many files to return (1-50)
        """
        return service.search(query, list(kinds) if kinds else None, limit)

    @server.tool(annotations=read_only)
    def read_file(path: str, place: Optional[str] = None, offset: int = 0, max_chars: int = 20000) -> dict[str, Any]:
        """Read the text of a local document: PDF (including scanned pages, through OCR), Word, Excel,
        PowerPoint, OpenDocument, images (OCR) and text files. Long documents come in pieces: pass
        next_offset back as offset. Pass place to read just one part.

        Args:
            path: full path, as search_files returned it
            place: one part only, e.g. 'page 3' (or just '3'), 'sheet Sales', 'slide 2'
            offset: character to start from, for the next piece
            max_chars: size of the piece (500-100000)
        """
        try:
            return service.read(path, place, offset, max_chars)
        except ValueError as error:
            raise ToolError(str(error)) from None

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False,
                                             idempotent_hint=True, open_world_hint=False))
    def index_folders(folders: list[str], ocr: bool = True) -> dict[str, Any]:
        """Add folders to the search index, in the background, and allow read_file inside them. Only reads
        the files: Dawwer never changes, moves or deletes them. Later runs only read new and changed files.

        Args:
            folders: full folder paths, e.g. ['C:/Users/me/Documents']
            ocr: also read images and scanned PDF pages (slower, Windows only)
        """
        try:
            return service.start_index(folders, ocr)
        except ValueError as error:
            raise ToolError(str(error)) from None

    @server.tool(annotations=read_only)
    def index_status() -> dict[str, Any]:
        """Which folders are indexed, how many files are searchable, and how far indexing has got."""
        return service.status()

    return server


def main(db: str | None = None, folders: list[str] | None = None) -> int:
    try:
        import mcp  # noqa: F401
    except ImportError:
        import sys

        print("The MCP server needs the 'mcp' package: pip install \"mcp>=2\"", file=sys.stderr)
        return 2
    service = Service(db, folders)
    build_server(service).run("stdio")
    return 0
