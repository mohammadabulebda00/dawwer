"""The Dawwer window."""

from __future__ import annotations

import html
import os
import subprocess
import sys
import threading
from datetime import datetime

from PySide6.QtCore import QFileSystemWatcher, QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QFont, QGuiApplication, QIcon, QImage, QKeySequence, QPixmap, QTextDocument
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QCompleter, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QProgressBar, QPlainTextEdit, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout,
                               QWidget)

from . import __version__, ocr
from .i18n import Text
from .icon import make_icon
from .index import Index, Progress
from .settings import Settings, suggested_folders

INK = "#1F2A44"
BG = "#F6F5F1"
CARD = "#FFFFFF"
LINE = "#E4E1D8"
MUTED = "#6B7280"
MARK = "#FFE7A3"
KIND_COLORS = {
    "pdf": ("#FDE2E2", "#B42318"), "word": ("#E0ECFF", "#1D4ED8"), "excel": ("#DCF5EA", "#0E7C5A"),
    "slides": ("#FFF1D6", "#92400E"), "image": ("#EDE7FB", "#6D28D9"), "text": ("#ECEAE3", "#374151"),
}
FILTERS = ["all", "pdf", "word", "excel", "slides", "text", "image"]

STYLE = f"""
* {{ font-family: 'Segoe UI'; color: {INK}; }}
QMainWindow, QDialog, #page {{ background: {BG}; }}
QLabel#title {{ font-size: 22px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLineEdit#search {{ font-size: 17px; padding: 12px 16px; border: 1.5px solid {LINE}; border-radius: 12px;
                   background: {CARD}; selection-background-color: {MARK}; selection-color: {INK}; }}
QLineEdit#search:focus {{ border-color: {INK}; }}
QPushButton {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 8px; padding: 6px 14px; }}
QPushButton:hover {{ background: #ECEAE3; }}
QPushButton#primary {{ background: {INK}; color: white; border: none; padding: 10px 26px; font-weight: 600; }}
QPushButton#primary:hover {{ background: #2C3A5E; }}
QPushButton#chip {{ border-radius: 11px; padding: 4px 14px; color: {MUTED}; }}
QPushButton#chip:checked {{ background: {INK}; color: white; border-color: {INK}; }}
QPushButton#link {{ background: transparent; border: none; padding: 2px 6px; color: #1D4ED8; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#ghost {{ background: transparent; border: none; color: {MUTED}; }}
QPushButton#ghost:hover {{ color: {INK}; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border: none; padding: 0; margin: 0 0 8px 0; }}
QListWidget::item:selected {{ background: transparent; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; }}
QFrame#card[current="true"] {{ border: 1.5px solid {INK}; }}
QProgressBar {{ background: {LINE}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: #34D399; border-radius: 2px; }}
QCheckBox {{ spacing: 8px; }}
QScrollBar:vertical {{ width: 10px; background: transparent; }}
QScrollBar::handle:vertical {{ background: #D6D3CA; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


def pixmap(size: int) -> QPixmap:
    image = make_icon(size * 2).convert("RGBA")
    qimage = QImage(image.tobytes("raw", "RGBA"), image.width, image.height, QImage.Format_RGBA8888)
    pm = QPixmap.fromImage(qimage.copy())
    pm.setDevicePixelRatio(2)
    return pm


def is_arabic(text: str) -> bool:
    return any("\u0600" <= c <= "\u06ff" for c in text)


def open_path(path: str) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 - opening the user's own file is the point
    else:
        subprocess.Popen(["xdg-open", path])


def show_in_folder(path: str) -> None:
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])


# ---------------------------------------------------------------- background indexing
class Indexer(QObject):
    progress = Signal(object)
    finished = Signal(object)

    def __init__(self, db: str, folders: list, use_ocr: bool, prune: bool):
        super().__init__()
        self.db, self.folders, self.use_ocr, self.prune = db, folders, use_ocr, prune
        self.stop = threading.Event()
        self._last = 0.0

    def run(self) -> None:
        import time

        def report(state: Progress) -> None:
            now = time.time()
            if now - self._last > 0.15 or state.finished:
                self._last = now
                self.progress.emit(Progress(**state.__dict__))

        state = Progress()
        try:
            index = Index(self.db)
            try:
                state = index.update(self.folders, self.use_ocr, report, self.stop, self.prune)
            finally:
                index.close()
        finally:
            self.finished.emit(state)  # even after a failure, so the window can start again


# ---------------------------------------------------------------- result card
class Card(QFrame):
    def __init__(self, hit, t: Text, query: str, on_copy, on_open):
        super().__init__()
        self.setObjectName("card")
        self.path = hit.path
        self.snippet = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 10)
        layout.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(8)
        fill, ink = KIND_COLORS.get(hit.kind, KIND_COLORS["text"])
        badge = QLabel(t(hit.kind))
        badge.setStyleSheet(f"background:{fill}; color:{ink}; border-radius:6px; padding:1px 8px; font-size:11px; font-weight:600;")
        top.addWidget(badge)
        name = QLabel(html.escape(hit.name))
        name.setStyleSheet("font-size:15px; font-weight:600;")
        name.setTextFormat(Qt.RichText)
        # The left-to-right mark keeps «عقد.txt» from being drawn as «txt.عقد».
        name.setText("\u200e" + self._mark(hit.name, query, bold=True) + "\u200e")
        name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        top.addWidget(name, 1)
        place = t.place(hit.place)
        others = [p for p in hit.places if p != hit.place]
        # Isolate the date so a right-to-left line doesn't reorder its digits.
        date = "\u2066" + datetime.fromtimestamp(hit.mtime).strftime("%Y-%m-%d") + "\u2069"
        meta = " · ".join(x for x in (place, date) if x)
        meta_label = QLabel(meta)
        meta_label.setObjectName("muted")
        top.addWidget(meta_label)
        layout.addLayout(top)

        if hit.snippet:
            body = "".join(f"<span style='background:{MARK}; font-weight:600;'>{html.escape(s)}</span>" if h
                           else html.escape(s) for s, h in hit.snippet)
            text = "".join(s for s, _ in hit.snippet)
            snippet = QLabel(body)
            self.snippet = snippet
            self.snippet_html = body
            snippet.setTextFormat(Qt.RichText)
            snippet.setWordWrap(True)
            snippet.setStyleSheet("font-size:13px;")
            snippet.setLayoutDirection(Qt.RightToLeft if is_arabic(text) else Qt.LeftToRight)
            snippet.setAlignment((Qt.AlignRight if is_arabic(text) else Qt.AlignLeft) | Qt.AlignTop)
            layout.addWidget(snippet)

        if others:
            shown = "، ".join if t.rtl else ", ".join
            extra = shown(t.place(p) for p in others[:8]) + (" …" if len(others) > 8 else "")
            also = QLabel(t("also_on", places=extra))
            also.setObjectName("muted")
            also.setStyleSheet("font-size:11px;")
            also.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            layout.addWidget(also)

        bottom = QHBoxLayout()
        bottom.setSpacing(2)
        folder = QLabel(os.path.dirname(hit.path))
        folder.setObjectName("muted")
        folder.setStyleSheet("font-size:11px;")
        folder.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        folder.setToolTip(hit.path)
        bottom.addWidget(folder, 1)
        actions = ((t("open"), lambda: on_open(self.path)),
                   (t("show"), lambda: show_in_folder(self.path)),
                   (t("copy"), lambda: on_copy(self.path)))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self._menu(actions, pos))
        for label, action in actions:
            button = QPushButton(label)
            button.setObjectName("link")
            button.setMinimumHeight(button.fontMetrics().height() + 10)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(action)
            bottom.addWidget(button)
        layout.addLayout(bottom)

    def _menu(self, actions, pos) -> None:
        menu = QMenu(self)
        for label, action in actions:
            menu.addAction(label, action)
        menu.exec(self.mapToGlobal(pos))

    @staticmethod
    def _mark(text: str, query: str, bold: bool = False) -> str:
        from .text import snippet

        pieces = snippet(text, query, width=max(len(text), 1) + 10)
        return "".join(f"<span style='background:{MARK};'>{html.escape(s)}</span>" if h else html.escape(s)
                       for s, h in pieces if s != "…")

    def set_current(self, current: bool) -> None:
        self.setProperty("current", "true" if current else "false")
        self.style().unpolish(self)
        self.style().polish(self)


# ---------------------------------------------------------------- folders dialog
class FoldersDialog(QDialog):
    def __init__(self, parent, t: Text, settings: Settings, db_path: str):
        super().__init__(parent)
        self.t, self.settings = t, settings
        self.cleared = False
        self.setWindowTitle(t("folders_title"))
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)
        title = QLabel(t("folders_title"))
        title.setObjectName("title")
        title.setStyleSheet("font-size:18px;")
        layout.addWidget(title)

        self.list = QListWidget()
        self.list.setStyleSheet(f"QListWidget {{ background:{CARD}; border:1px solid {LINE}; border-radius:10px; padding:6px; }}"
                                "QListWidget::item { padding:6px; margin:0; }"
                                f"QListWidget::item:selected {{ background:#ECEAE3; color:{INK}; }}")
        self.list.setMinimumHeight(160)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        add = QPushButton(t("add"))
        add.clicked.connect(self.add)
        remove = QPushButton(t("remove"))
        remove.clicked.connect(self.remove)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        layout.addLayout(row)

        self.suggest = QHBoxLayout()
        layout.addLayout(self.suggest)

        self.ocr = QCheckBox(t("ocr"))
        self.ocr.setChecked(settings.ocr)
        layout.addWidget(self.ocr)
        if not ocr.available():
            self.ocr.setChecked(False)
            self.ocr.setEnabled(False)
            note = QLabel(t("ocr_missing"))
            note.setObjectName("muted")
            layout.addWidget(note)

        where = QLabel(t("index_at", path=db_path))
        where.setObjectName("muted")
        where.setStyleSheet("font-size:11px;")
        where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        where.setWordWrap(True)
        layout.addWidget(where)

        end = QHBoxLayout()
        clear = QPushButton(t("clear_index"))
        clear.setObjectName("ghost")
        clear.clicked.connect(self.clear)
        end.addWidget(clear)
        end.addStretch()
        done = QPushButton(t("done"))
        done.setObjectName("primary")
        done.clicked.connect(self.accept)
        end.addWidget(done)
        layout.addLayout(end)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        for path in self.settings.folders:
            self.list.addItem(path)
        while self.suggest.count():
            item = self.suggest.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        chosen = {os.path.normcase(p) for p in self.settings.folders}
        for key, path in suggested_folders():
            if os.path.normcase(path) in chosen:
                continue
            button = QPushButton("+ " + self.t(key))
            button.setObjectName("chip")
            button.setToolTip(path)
            button.clicked.connect(lambda _=False, p=path: self._add(p))
            self.suggest.addWidget(button)
        self.suggest.addStretch()

    def _add(self, path: str) -> None:
        path = os.path.normpath(path)
        if path and os.path.normcase(path) not in {os.path.normcase(p) for p in self.settings.folders}:
            self.settings.folders.append(path)
        self.refresh()

    def add(self) -> None:
        path = QFileDialog.getExistingDirectory(self, self.t("add"))
        if path:
            self._add(path)

    def remove(self) -> None:
        for item in self.list.selectedItems():
            self.settings.folders = [p for p in self.settings.folders if p != item.text()]
        self.refresh()

    def clear(self) -> None:
        if QMessageBox.question(self, self.t("app"), self.t("clear_confirm")) == QMessageBox.Yes:
            self.cleared = True
            self.accept()

    def accept(self) -> None:
        self.settings.ocr = self.ocr.isChecked()
        super().accept()


# ---------------------------------------------------------------- main window
class Window(QMainWindow):
    def __init__(self, language: str | None = None, db: str | None = None):
        super().__init__()
        self.settings = Settings.load()
        self.t = Text(language or self.settings.language or None)
        self.index = Index(db)
        self.own_index = db is None  # the app's own index, shared with `dawwer index` and the MCP server
        self.newest = False
        self.thread = None
        self.worker = None
        self.pending_update = False
        self.state = None
        self.filter = "all"
        self.cards: list[Card] = []
        self.timer = QTimer(self, singleShot=True, interval=180)
        self.timer.timeout.connect(self.run_search)
        self.setWindowIcon(QIcon(pixmap(64)))
        self.resize(980, 720)
        self.setMinimumSize(640, 480)
        self.setAcceptDrops(True)
        self.build()
        self.add_shortcuts()
        if self.settings.folders:
            QTimer.singleShot(300, self.start_update)
        # New and changed files show up without restarting.
        self.auto = QTimer(self, interval=10 * 60 * 1000)
        self.auto.timeout.connect(self.refresh_index)
        self.auto.start()
        self.changes = QTimer(self, singleShot=True, interval=2500)
        self.changes.timeout.connect(self.refresh_index)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(lambda _: self.changes.start())
        self.watch_folders()

    def watch_folders(self):
        old = set(self.watcher.directories())
        current = {path for path in self.settings.folders if os.path.isdir(path)}
        if old - current:
            self.watcher.removePaths(sorted(old - current))
        if current - old:
            self.watcher.addPaths(sorted(current - old))

    def add_shortcuts(self) -> None:
        def on(keys, what):
            action = QAction(self)
            action.setShortcut(QKeySequence(keys))
            action.triggered.connect(what)
            self.addAction(action)

        on("Ctrl+F", lambda: (self.search.setFocus(), self.search.selectAll()))
        on("Esc", lambda: (self.search.clear(), self.search.setFocus()))
        on("F5", self.refresh_index)
        on("Ctrl+P", self.preview_current)
        on("Ctrl+Return", lambda: self.current_path() and show_in_folder(self.current_path()))
        on("Ctrl+Shift+C", lambda: self.current_path() and self.copy_path(self.current_path()))

    def preview_current(self):
        path = self.current_path()
        if not path:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(os.path.basename(path))
        dialog.resize(680, 520)
        text = QPlainTextEdit(dialog)
        text.setReadOnly(True)
        content = "\n\n".join(f"{self.t.place(place)}\n{body}" for place, body in self.index.preview(path))
        text.setPlainText(content or ("لا يوجد نص مفهرس" if self.t.rtl else "No indexed text"))
        QVBoxLayout(dialog).addWidget(text)
        dialog.exec()

    def current_path(self) -> str | None:
        item = self.list.currentItem()
        if item is None or self.pages.currentWidget() is not self.list:
            return None
        return item.data(Qt.UserRole)

    def refresh_index(self) -> None:
        if self.thread is None and self.settings.folders:
            self.start_update()

    def open_result(self, path: str) -> None:
        self.remember()
        try:
            open_path(path)
        except OSError:
            self.status.setText(self.t("open_failed"))

    def remember(self) -> None:
        self.settings.remember(self.search.text())
        self.reload_folders()
        self.settings.save()
        self.completer.model().setStringList(self.settings.recent)

    def reload_folders(self) -> None:
        """`dawwer index` or an AI agent may have added folders since this window opened."""
        if self.own_index:
            saved = Settings.load().folders
            if saved:
                self.settings.folders = saved

    def dragEnterEvent(self, event) -> None:
        if any(os.path.isdir(u.toLocalFile()) for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.reload_folders()
        if self.settings.add_folders([u.toLocalFile() for u in event.mimeData().urls()]):
            self.settings.save()
            self.status.setText(self.t("drop_added"))
            self.show_state()
            self.start_update()

    # ------------------------------------------------------------ layout
    def build(self) -> None:
        t = self.t
        QApplication.instance().setLayoutDirection(Qt.RightToLeft if t.rtl else Qt.LeftToRight)
        self.setWindowTitle(f"{t('app')} · Dawwer" if t.rtl else "Dawwer")
        page = QWidget()
        page.setObjectName("page")
        root = QVBoxLayout(page)
        root.setContentsMargins(28, 22, 28, 14)
        root.setSpacing(12)

        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(pixmap(44))
        head.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel(t("app"))
        title.setObjectName("title")
        tagline = QLabel(t("tagline"))
        tagline.setObjectName("muted")
        titles.addWidget(title)
        titles.addWidget(tagline)
        head.addSpacing(8)
        head.addLayout(titles, 1)
        lang = QPushButton(t("language"))
        lang.setObjectName("ghost")
        lang.setCursor(Qt.PointingHandCursor)
        lang.clicked.connect(self.switch_language)
        head.addWidget(lang)
        refresh = QPushButton(t("refresh"))
        refresh.setObjectName("ghost")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.setToolTip("F5")
        refresh.clicked.connect(self.refresh_index)
        head.addWidget(refresh)
        folders = QPushButton(t("folders"))
        folders.setCursor(Qt.PointingHandCursor)
        folders.clicked.connect(self.edit_folders)
        head.addWidget(folders)
        root.addLayout(head)

        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(t("placeholder"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.returnPressed.connect(self.open_current)
        self.completer = QCompleter(self.settings.recent, self.search)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.search.setCompleter(self.completer)
        self.search.installEventFilter(self)
        root.addWidget(self.search)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.group = QButtonGroup(self)
        for key in FILTERS:
            chip = QPushButton(t(key))
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setChecked(key == self.filter)
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _=False, k=key: self.set_filter(k))
            self.group.addButton(chip)
            chips.addWidget(chip)
        chips.addStretch()
        newest = QPushButton(t("newest"))
        newest.setObjectName("chip")
        newest.setCheckable(True)
        newest.setChecked(self.newest)
        newest.setCursor(Qt.PointingHandCursor)
        newest.toggled.connect(self.set_newest)
        chips.addWidget(newest)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        chips.addWidget(self.count)
        root.addLayout(chips)

        self.pages = QStackedWidget()
        self.list = QListWidget()
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.setSelectionMode(QListWidget.SingleSelection)
        self.list.itemDoubleClicked.connect(lambda item: self.open_result(item.data(Qt.UserRole)))
        self.list.currentRowChanged.connect(self.mark_current)
        self.pages.addWidget(self.list)
        self.message = self.message_page()
        self.pages.addWidget(self.message)
        self.welcome = self.welcome_page()
        self.pages.addWidget(self.welcome)
        root.addWidget(self.pages, 1)

        status = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setStyleSheet("font-size:12px;")
        status.addWidget(self.status, 1)
        version = QLabel(f"v{__version__}")
        version.setObjectName("muted")
        version.setStyleSheet("font-size:11px;")
        status.addWidget(version)
        root.addLayout(status)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setVisible(False)
        root.addWidget(self.bar)

        self.setCentralWidget(page)
        self.show_state()
        self.update_status()
        self.search.setFocus()

    def message_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch()
        self.message_title = QLabel()
        self.message_title.setAlignment(Qt.AlignCenter)
        self.message_title.setStyleSheet("font-size:17px; font-weight:600;")
        self.message_body = QLabel()
        self.message_body.setAlignment(Qt.AlignCenter)
        self.message_body.setWordWrap(True)
        self.message_body.setObjectName("muted")
        self.message_body.setStyleSheet("font-size:13px;")
        layout.addWidget(self.message_title)
        layout.addSpacing(6)
        layout.addWidget(self.message_body)
        layout.addStretch(2)
        return page

    def welcome_page(self) -> QWidget:
        t = self.t
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.addStretch()
        box = QFrame()
        box.setObjectName("card")
        box.setMaximumWidth(620)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        title = QLabel(t("start_title"))
        title.setStyleSheet("font-size:19px; font-weight:600;")
        title.setWordWrap(True)
        body = QLabel(t("start_body"))
        body.setWordWrap(True)
        body.setObjectName("muted")
        body.setStyleSheet("font-size:13px;")
        layout.addWidget(title)
        layout.addWidget(body)
        self.welcome_checks = []
        for key, path in suggested_folders():
            check = QCheckBox(f"{t(key)}   —   {path}")
            check.setChecked(key in ("suggest_documents", "suggest_desktop"))
            check.setProperty("path", path)
            layout.addWidget(check)
            self.welcome_checks.append(check)
        other = QPushButton(t("add"))
        other.setObjectName("link")
        other.clicked.connect(self.welcome_add)
        layout.addWidget(other, 0, Qt.AlignLeading)
        self.welcome_ocr = QCheckBox(t("start_ocr"))
        self.welcome_ocr.setChecked(bool(ocr.available()))
        self.welcome_ocr.setEnabled(bool(ocr.available()))
        layout.addWidget(self.welcome_ocr)
        start = QPushButton(t("start_button"))
        start.setObjectName("primary")
        start.setCursor(Qt.PointingHandCursor)
        start.clicked.connect(self.welcome_start)
        layout.addSpacing(4)
        layout.addWidget(start, 0, Qt.AlignLeading)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(box, 10)
        row.addStretch()
        outer.addLayout(row)
        outer.addStretch(2)
        return page

    def welcome_add(self) -> None:
        path = QFileDialog.getExistingDirectory(self, self.t("add"))
        if path:
            check = QCheckBox(os.path.normpath(path))
            check.setChecked(True)
            check.setProperty("path", os.path.normpath(path))
            layout = self.welcome_checks[0].parentWidget().layout() if self.welcome_checks else None
            if layout is not None:
                layout.insertWidget(layout.indexOf(self.welcome_checks[-1]) + 1, check)
                self.welcome_checks.append(check)
            else:
                self.settings.folders.append(os.path.normpath(path))
                self.welcome_start()

    def welcome_start(self) -> None:
        chosen = [c.property("path") for c in self.welcome_checks if c.isChecked()]
        self.settings.folders = list(dict.fromkeys(self.settings.folders + chosen))
        if not self.settings.folders:
            return
        self.settings.ocr = self.welcome_ocr.isChecked()
        self.settings.save()
        self.show_state()
        self.start_update()

    # ------------------------------------------------------------ search
    def eventFilter(self, obj, event) -> bool:
        if obj is self.search and event.type() == event.Type.KeyPress and self.list.count():
            if event.key() == Qt.Key_Down:
                self.list.setCurrentRow(min(self.list.currentRow() + 1, self.list.count() - 1))
                self.list.scrollToItem(self.list.currentItem())
                return True
            if event.key() == Qt.Key_Up:
                self.list.setCurrentRow(max(self.list.currentRow() - 1, 0))
                self.list.scrollToItem(self.list.currentItem())
                return True
        return super().eventFilter(obj, event)

    def set_filter(self, key: str) -> None:
        self.filter = key
        self.run_search()

    def set_newest(self, newest: bool) -> None:
        self.newest = newest
        self.run_search()

    def run_search(self) -> None:
        query = self.search.text().strip()
        if not self.settings.folders:
            return self.show_state()
        if not query:
            self.list.clear()
            self.cards = []
            self.count.setText("")
            return self.show_message(self.t("empty_title"), self.t("empty_body"))
        kinds = None if self.filter == "all" else {self.filter}
        limit = 100
        try:
            hits = self.index.search(query, kinds, limit=limit, newest=self.newest)
        except RuntimeError as error:
            self.count.clear()
            return self.show_message("تعذر البحث" if self.t.rtl else "Search failed", str(error))
        self.list.setUpdatesEnabled(False)
        self.list.clear()
        self.cards = []
        for hit in hits:
            card = Card(hit, self.t, query, self.copy_path, self.open_result)
            item = QListWidgetItem()
            item.setData(Qt.UserRole, hit.path)
            item.setSizeHint(QSize(100, card.sizeHint().height()))
            self.list.addItem(item)
            self.list.setItemWidget(item, card)
            self.cards.append(card)
        self.list.setUpdatesEnabled(True)
        if hits:
            self.list.setCurrentRow(0)
            self.pages.setCurrentWidget(self.list)
            self.count.setText(self.t("results_more" if len(hits) >= limit else "results", count=len(hits)))
            QTimer.singleShot(0, self.fit_cards)
        else:
            self.count.setText("")
            self.show_message(self.t("no_results", query=query), self.t("no_results_body"))

    def fit_cards(self) -> None:
        width = self.list.viewport().width() - 4
        for i, card in enumerate(self.cards):
            card.setFixedWidth(width)
            if card.snippet is not None:
                # QLabel underestimates wrapped rich text inside list items, so measure it directly.
                doc = QTextDocument()
                doc.setDocumentMargin(0)
                doc.setDefaultFont(card.snippet.font())
                doc.setHtml(card.snippet_html)
                doc.setTextWidth(width - 2 * 16 - 4)
                card.snippet.setFixedHeight(int(doc.size().height()) + 2)
            layout = card.layout()
            layout.activate()
            height = layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else card.sizeHint().height()
            self.list.item(i).setSizeHint(QSize(width, height + 2))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.cards:
            QTimer.singleShot(0, self.fit_cards)

    def mark_current(self, row: int) -> None:
        for i, card in enumerate(self.cards):
            card.set_current(i == row)

    def open_current(self) -> None:
        if self.current_path():
            self.open_result(self.current_path())

    def copy_path(self, path: str) -> None:
        QGuiApplication.clipboard().setText(path)
        self.status.setText(self.t("copied"))
        QTimer.singleShot(1500, self.update_status)

    def show_message(self, title: str, body: str) -> None:
        self.message_title.setText(title)
        self.message_body.setText(body)
        self.pages.setCurrentWidget(self.message)

    def show_state(self) -> None:
        if not self.settings.folders:
            self.pages.setCurrentWidget(self.welcome)
        else:
            self.run_search()

    # ------------------------------------------------------------ indexing
    def start_update(self) -> None:
        if self.thread is not None:
            self.pending_update = True
            if self.worker:
                self.worker.stop.set()
            return
        self.reload_folders()
        self.watch_folders()
        self.worker = Indexer(self.index.path, list(self.settings.folders),
                              self.settings.ocr and bool(ocr.available()), prune=self.own_index)
        self.thread = QThread(self)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_finished)
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.thread.start()

    def on_progress(self, state: Progress) -> None:
        first_ocr = state.phase == "ocr" and (self.state is None or self.state.phase != "ocr")
        self.state = state
        if state.phase == "ocr":
            self.bar.setRange(0, max(state.ocr_total, 1))
            self.bar.setValue(state.ocr_done)
        else:
            # Discovery and indexing stream together, so the final total is unknown.
            self.bar.setRange(0, 0)
        self.update_status()
        # Text documents are searchable now. Refresh results so they appear without waiting for OCR.
        if first_ocr and self.search.text().strip():
            self.run_search()

    def on_finished(self, state: Progress) -> None:
        self.state = state
        self.thread.quit()
        self.thread.wait()
        self.thread = self.worker = None
        self.bar.setVisible(False)
        self.update_status()
        if self.search.text().strip():
            self.run_search()
        if self.pending_update:
            self.pending_update = False
            self.start_update()

    def update_status(self) -> None:
        t, s = self.t, self.state
        files = f"{self.index.stats()['files']:,}"
        if s is not None and not s.finished and s.phase == "ocr":
            text = t("ocr_progress", done=f"{s.ocr_done:,}", total=f"{s.ocr_total:,}", files=files)
        elif s is not None and not s.finished:
            text = t("finding", found=f"{s.found:,}")
            if s.current:
                text += "   ·   " + os.path.basename(s.current)
        elif s is not None:
            text = t("updated", files=files)
        else:
            text = t("ready", files=files) if self.settings.folders else ""
        self.status.setText(text)

    # ------------------------------------------------------------ settings
    def stop_indexing(self) -> None:
        """Stop the background run and wait for it, so nothing else is writing to the index."""
        self.pending_update = False
        if self.worker:
            self.worker.stop.set()
        if self.thread:
            self.thread.quit()
            self.thread.wait()
            self.thread = self.worker = None
            self.state = None
            self.bar.setVisible(False)

    def edit_folders(self) -> None:
        self.reload_folders()
        before = (list(self.settings.folders), self.settings.ocr)
        dialog = FoldersDialog(self, self.t, self.settings, self.index.path)
        dialog.exec()
        if dialog.cleared:
            self.stop_indexing()
            self.index.clear()
        self.settings.save()
        self.show_state()
        if dialog.cleared or before != (self.settings.folders, self.settings.ocr):
            if self.settings.folders:
                self.start_update()
            else:  # the last folder was removed: its files must leave the index too
                self.stop_indexing()
                if self.own_index:
                    self.index.clear()
        self.update_status()

    def switch_language(self) -> None:
        self.t = Text("en" if self.t.language == "ar" else "ar")
        self.settings.language = self.t.language
        self.reload_folders()
        self.settings.save()
        query = self.search.text()
        self.build()
        self.search.setText(query)

    def closeEvent(self, event) -> None:
        self.hide()
        self.timer.stop()
        self.auto.stop()
        self.changes.stop()
        self.stop_indexing()  # waits for the file being read, so the thread is never destroyed mid-write
        self.index.close()
        ocr.release_engines()
        super().closeEvent(event)


def main(language: str | None = None, db: str | None = None) -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Dawwer.Search")
        except (AttributeError, OSError):
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Dawwer")
    app.setStyleSheet(STYLE)
    app.setFont(QFont("Segoe UI", 10))
    name = f"Dawwer-{os.environ.get('USERNAME', '')}"
    if db is None:  # a second double-click shows the window that is already open
        probe = QLocalSocket()
        probe.connectToServer(name)
        if probe.waitForConnected(300):
            probe.disconnectFromServer()
            return 0
    window = Window(language, db)
    if db is None:
        QLocalServer.removeServer(name)
        server = QLocalServer(window)
        server.newConnection.connect(lambda: (server.nextPendingConnection(), window.showNormal(),
                                              window.raise_(), window.activateWindow()))
        server.listen(name)
    window.show()
    return app.exec()
