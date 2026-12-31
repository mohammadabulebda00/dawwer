"""Exercise the packaged application using disposable fixtures only."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import traceback


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_package(root, gui):
    import os
    os.environ["LOCALAPPDATA"] = str(root)
    from dawwer.app import QApplication, Window
    from python_calamine import CalamineWorkbook
    import pypdfium2
    app = QApplication.instance() or QApplication([])
    window = Window("ar", str(root / "index.db"))
    try:
        source = root / "fixtures"
        source.mkdir()
        file = source / "notes.txt"
        file.write_text("اجتماع مع أحمد", encoding="utf-8")
        window.index.update([str(source)], use_ocr=False)
        hits = window.index.search("احمد")
        require(len(hits) == 1 and hits[0].name == file.name, "Arabic search failed")
        require(window.index.preview(str(file)), "Preview failed")
        window.settings.folders = [str(source)]
        window.search.setText("احمد")
        window.run_search()
        app.processEvents()
        require(window.list.count() == 1, "Results UI failed")
    finally:
        window.close()
        require(not window.timer.isActive() and not window.auto.isActive(), "Timer active after close")


def run(gui=None):
    try:
        from dawwer import __version__
        if len(sys.argv) == 3:
            require("v" + __version__ == sys.argv[2], "Version does not match the release tag")
        with TemporaryDirectory() as directory:
            check_package(Path(directory).resolve(), gui)
    except Exception:
        if sys.stderr is not None:
            traceback.print_exc()
        return 1
    return 0
