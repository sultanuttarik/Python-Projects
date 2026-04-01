#!/usr/bin/env python3

import sys
import shutil
import re
from pathlib import Path
from datetime import datetime
from typing import List
from dataclasses import dataclass

from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor


# ── STYLE ─────────────────────────────────────────────

DARK_STYLE = """
QWidget { background:#1a1a2e; color:#e0e0f0; font-family:'Segoe UI'; }
QPushButton { background:#2e2e5a; border:1px solid #4040a0; padding:6px 12px; border-radius:6px; }
QPushButton:hover { background:#3a3a80; }
QLineEdit { background:#12122a; border:1px solid #2e2e5a; padding:5px; border-radius:6px; }
QTableWidget { background:#12122a; border:1px solid #2e2e5a; }
QHeaderView::section { background:#1e1e44; color:#8080c0; }
QProgressBar { background:#12122a; border:1px solid #2e2e5a; }
QProgressBar::chunk { background:#3d5af1; }
"""


# ── DATA ─────────────────────────────────────────────

@dataclass
class RenameJob:
    src: Path
    dst: Path
    replace: bool


@dataclass
class UndoEntry:
    original: Path
    renamed: Path


# ── WORKER ───────────────────────────────────────────

class RenameWorker(QThread):
    progress = pyqtSignal(int)
    done = pyqtSignal(str, bool, str, str)
    finished_all = pyqtSignal()

    def __init__(self, jobs: List[RenameJob], overwrite: bool):
        super().__init__()
        self.jobs = jobs
        self.overwrite = overwrite
        self._cancel = False

    def run(self):
        total = len(self.jobs)

        for i, job in enumerate(self.jobs):
            if self._cancel:
                break

            self.progress.emit(int((i + 1) / total * 100))

            try:
                if job.dst.exists() and not self.overwrite:
                    self.done.emit(str(job.src), False, "Skipped (exists)", "")
                    continue

                if job.replace:
                    job.src.replace(job.dst)
                else:
                    shutil.copy2(job.src, job.dst)

                self.done.emit(str(job.src), True, "Done", str(job.dst))

            except Exception as e:
                self.done.emit(str(job.src), False, str(e), "")

        self.finished_all.emit()

    def cancel(self):
        self._cancel = True


# ── MAIN APP ─────────────────────────────────────────

class FileRenamer(QMainWindow):

    def __init__(self):
        super().__init__()

        self.files: List[Path] = []
        self.undo_stack: List[UndoEntry] = []

        self.setWindowTitle("File Renamer Pro")
        self.resize(900, 600)

        self._init_ui()

    # ── UI ───────────────────────────────────────────

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)

        self.template = QLineEdit("{file_type}-{timestamp}-{index}.{extension}")
        layout.addWidget(self.template)

        btn_row = QHBoxLayout()

        add_btn = QPushButton("Add Files")
        add_btn.clicked.connect(self.add_files)

        folder_btn = QPushButton("Add Folder")
        folder_btn.clicked.connect(self.add_folder)

        self.rename_btn = QPushButton("Rename")
        self.rename_btn.clicked.connect(self.start_rename)

        btn_row.addWidget(add_btn)
        btn_row.addWidget(folder_btn)
        btn_row.addWidget(self.rename_btn)

        layout.addLayout(btn_row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Original", "New", "Status"])
        layout.addWidget(self.table)

        self.progress = QProgressBar()
        layout.addWidget(self.progress)

    # ── CORE ─────────────────────────────────────────

    def compute_name(self, path: Path, timestamp: str, index: int):
        ext = path.suffix.lstrip('.').lower()

        data = {
            "file_type": ext,
            "timestamp": timestamp,
            "original_name": path.stem,
            "extension": ext,
            "index": index,
        }

        try:
            name = self.template.text().format_map(data)
        except KeyError as e:
            return f"Error: {e}"

        name = re.sub(r'[\\/:*?"<>|]', '_', name)
        return name

    def ensure_unique(self, path: Path, reserved: set[Path] | None = None):
        counter = 1
        new = path
        reserved = reserved or set()

        while new.exists() or new in reserved:
            new = path.with_name(f"{path.stem}_{counter}{path.suffix}")
            counter += 1

        return new

    # ── FILE ADD ─────────────────────────────────────

    def add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self)
        for f in files:
            self.add_file(Path(f))

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self)
        if folder:
            for f in Path(folder).glob("*"):
                if f.is_file():
                    self.add_file(f)

    def add_file(self, path: Path):
        if path in self.files:
            return

        self.files.append(path)

        row = self.table.rowCount()
        self.table.insertRow(row)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        index = row + 1

        self.table.setItem(row, 0, QTableWidgetItem(path.name))
        self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, str(path))
        self.table.setItem(row, 1, QTableWidgetItem(self.compute_name(path, timestamp, index)))
        self.table.setItem(row, 2, QTableWidgetItem("Ready"))

    # ── RENAME ───────────────────────────────────────

    def start_rename(self):
        if not self.files:
            return

        self.files.sort(key=lambda p: p.name.lower())

        batch_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        jobs = []
        reserved_destinations: set[Path] = set()

        for i, path in enumerate(self.files, start=1):
            new_name = self.compute_name(path, batch_timestamp, i)
            if new_name.startswith("Error:"):
                self.on_done(str(path), False, new_name, "")
                continue

            dst = path.parent / new_name
            dst = self.ensure_unique(dst, reserved_destinations)
            reserved_destinations.add(dst)

            jobs.append(RenameJob(path, dst, True))

        if not jobs:
            return

        self.worker = RenameWorker(jobs, overwrite=False)
        self.worker.progress.connect(self.progress.setValue)
        self.worker.done.connect(self.on_done)
        self.worker.start()

    def on_done(self, src, success, msg, new_path):
        for row in range(self.table.rowCount()):
            original_item = self.table.item(row, 0)
            if original_item and original_item.data(Qt.ItemDataRole.UserRole) == src:
                item = QTableWidgetItem(msg)
                item.setForeground(QColor("#40d080" if success else "#e05050"))
                self.table.setItem(row, 2, item)
                if success and new_path:
                    self.table.setItem(row, 1, QTableWidgetItem(Path(new_path).name))
                    self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, new_path)
                break

        if success and new_path:
            self.undo_stack.append(UndoEntry(Path(src), Path(new_path)))


# ── RUN ─────────────────────────────────────────────

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_STYLE)

    win = FileRenamer()
    win.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
