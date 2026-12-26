"""Open the window, or index and search from the command line.

    dawwer                               open the window
    dawwer index "D:/Documents" --no-ocr  add folders to the index
    dawwer search "مسك الدفاتر" --json     search the index
    dawwer mcp                           let AI agents search and read your documents (MCP over stdio)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dawwer", description="Search inside your files.")
    parser.add_argument("--db", help="index file (default: the one the app uses)")
    parser.add_argument("--lang", choices=["en", "ar"], help="window language")
    parser.add_argument("--version", action="store_true")
    sub = parser.add_subparsers(dest="command")
    p_index = sub.add_parser("index", help="index folders (new and changed files only)")
    p_index.add_argument("folders", nargs="+")
    p_index.add_argument("--no-ocr", action="store_true", help="skip images and scanned PDF pages")
    sub.add_parser("status", help="how many files are indexed, and from which folders")
    p_search = sub.add_parser("search", help="search the index")
    p_search.add_argument("query")
    p_search.add_argument("--newest", action="store_true", help="newest files first, not best match first")
    p_search.add_argument("--kind", choices=["pdf", "word", "excel", "slides", "text", "image"], action="append")
    p_search.add_argument("--limit", type=int, default=20)
    p_search.add_argument("--json", action="store_true")
    p_mcp = sub.add_parser("mcp", help="run as an MCP server for AI agents (stdio)")
    p_mcp.add_argument("--folder", action="append", default=[],
                       help="also let agents read and index this folder (repeatable)")
    args = parser.parse_args(argv)

    if args.version:
        from . import __version__

        print(__version__)
        return 0
    if args.command is None:
        try:
            from .app import main as app_main
        except ImportError as error:
            print(f"The window needs PySide6 ({error}). Install it with: pip install \"dawwer[app]\"",
                  file=sys.stderr)
            return 2
        return app_main(args.lang, args.db)
    if args.command == "mcp":
        from .mcp_server import main as mcp_main

        return mcp_main(args.db, args.folder)

    for stream in (sys.stdout, sys.stderr):
        if stream is not None and not stream.isatty() and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    from .index import Index
    from .settings import Settings

    index = Index(args.db)
    try:
        if args.command == "index":
            def report(state):
                if state.finished or state.done % 100 == 0:
                    print(f"\r{state.done}/{state.found} files", end="", file=sys.stderr, flush=True)

            missing = [f for f in args.folders if not os.path.isdir(f)]
            if missing:
                print(f"Not a folder: {', '.join(missing)}", file=sys.stderr)
                return 2
            if not args.db:  # the app uses the same index, so it has to know about these folders
                settings = Settings.load()
                if settings.add_folders(args.folders):
                    settings.save()
            state = index.update(args.folders, use_ocr=not args.no_ocr, progress=report)
            print(file=sys.stderr)
            print(json.dumps({k: v for k, v in asdict(state).items() if k not in ("current", "finished", "started")}))
            return 0
        if args.command == "status":
            folders = [] if args.db else Settings.load().folders
            print(json.dumps(dict(index.stats(), folders=folders, index=index.path), ensure_ascii=False, indent=2))
            return 0
        hits = index.search(args.query, set(args.kind) if args.kind else None, args.limit, newest=args.newest)
        if args.json:
            print(json.dumps([dict(asdict(h), snippet="".join(s for s, _ in h.snippet)) for h in hits],
                             ensure_ascii=False, indent=2))
        else:
            for h in hits:
                where = f"  ({h.place})" if h.place else ""
                print(f"{h.path}{where}\n    {''.join(s for s, _ in h.snippet)}")
        return 0 if hits else 1
    finally:
        index.close()


if __name__ == "__main__":
    sys.exit(main())
