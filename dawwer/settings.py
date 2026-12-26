"""Settings kept next to the index, in the user's local app data."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field

from .index import default_db


def settings_path() -> str:
    return os.path.join(os.path.dirname(default_db()), "settings.json")


@dataclass
class Settings:
    folders: list = field(default_factory=list)
    ocr: bool = True
    language: str = ""
    recent: list = field(default_factory=list)  # the last searches, kept on this computer only

    @classmethod
    def load(cls) -> "Settings":
        try:
            with open(settings_path(), encoding="utf-8") as f:
                data = json.load(f)
            return cls(folders=[p for p in data.get("folders", []) if isinstance(p, str)],
                       ocr=bool(data.get("ocr", True)), language=str(data.get("language", "")),
                       recent=[q for q in data.get("recent", []) if isinstance(q, str)][:20])
        except (OSError, ValueError):
            return cls()

    def add_folders(self, folders: list) -> bool:
        """Add folders that aren't listed yet. True when something was added."""
        known = {os.path.normcase(os.path.abspath(p)) for p in self.folders}
        added = False
        for folder in folders:
            folder = os.path.abspath(os.path.expanduser(folder))
            if os.path.isdir(folder) and os.path.normcase(folder) not in known:
                known.add(os.path.normcase(folder))
                self.folders.append(folder)
                added = True
        return added

    def remember(self, query: str) -> None:
        query = query.strip()
        if len(query) > 1:
            self.recent = [query] + [q for q in self.recent if q != query and not query.startswith(q)][:19]

    def save(self) -> None:
        path = settings_path()
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def suggested_folders() -> list[tuple[str, str]]:
    """(label key, path) for common folders that exist on this computer."""
    home = os.path.expanduser("~")
    out = []
    onedrive = [os.environ.get(k) for k in ("OneDriveCommercial", "OneDriveConsumer", "OneDrive")]
    for key, path in (("suggest_documents", os.path.join(home, "Documents")),
                      ("suggest_desktop", os.path.join(home, "Desktop")),
                      ("suggest_downloads", os.path.join(home, "Downloads"))):
        if os.path.isdir(path):
            out.append((key, path))
    for path in dict.fromkeys(p for p in onedrive if p):
        if os.path.isdir(path):
            out.append(("suggest_onedrive", path))
    return out
