#!/usr/bin/env python3
"""
PDF Merger Tool – Advanced
Features:
- PyQt6 GUI, professional layout (split panels, tabs)
- Drag-and-drop and up/down reordering
- Threaded info/merge workers (no freezing)
- Per-file metadata, validation, log
- Merge summary tab
- Output controls: bookmarks, optimize, open folder
- Status bar, progress bar
- No blank pages ever inserted
- Robust error handling and clean shutdown
"""

import sys
import os
import logging
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass
from datetime import datetime

# PyQt6
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFileDialog, QTextEdit, QProgressBar,
    QListWidget, QGroupBox, QCheckBox, QMessageBox, QSplitter,
    QTabWidget, QStatusBar, QLineEdit, QListWidgetItem, QAbstractItemView
)
from PyQt6.QtCore import QThread, pyqtSignal, Qt
from PyQt6.QtGui import QFont

# PDF lib
import fitz  # PyMuPDF

# ---------------------------
# Models
# ---------------------------
@dataclass
class PDFDocument:
    path: Path
    page_count: int
    title: str
    file_size: int
    is_valid: bool
    error_message: Optional[str] = None

@dataclass
class MergeJob:
    pdf_files: List[Path]
    output_path: Path
    add_bookmarks: bool = True
    optimize_output: bool = True

# ---------------------------
# PDF processor
# ---------------------------
class PDFProcessor:
    """Handles PDF operations including reading metadata and merging."""

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def get_pdf_info(self, pdf_path: Path) -> PDFDocument:
        """Extract PDF metadata and validate the file."""
        try:
            doc = fitz.open(str(pdf_path))
            metadata = doc.metadata
            pdf_doc = PDFDocument(
                path=pdf_path,
                page_count=len(doc),
                title=metadata.get('title', '') or pdf_path.stem,
                file_size=pdf_path.stat().st_size,
                is_valid=True
            )
            doc.close()
            return pdf_doc
        except Exception as e:
            self.logger.error(f"Failed to read PDF {pdf_path}: {e}")
            return PDFDocument(
                path=pdf_path,
                page_count=0,
                title=pdf_path.name,
                file_size=pdf_path.stat().st_size if pdf_path.exists() else 0,
                is_valid=False,
                error_message=str(e)
            )

    def merge_pdfs(self, job: MergeJob, progress_callback=None, cancel_check=None) -> tuple[bool, str]:
        """Merge multiple PDF files into a single output file, preserving order and NEVER adding blank pages."""
        try:
            if not job.pdf_files:
                return False, "No PDF files to merge"

            output_doc = fitz.open()
            total_files = len(job.pdf_files)
            current_page = 0
            toc_entries = []

            for i, pdf_path in enumerate(job.pdf_files):
                if cancel_check and cancel_check():
                    output_doc.close()
                    return False, "Merge cancelled"
                try:
                    src_doc = fitz.open(str(pdf_path))
                    page_count = len(src_doc)
                    if job.add_bookmarks and page_count > 0:
                        bookmark_title = pdf_path.stem
                        toc_entries.append([1, bookmark_title, current_page + 1])
                    # Insert all pages from source, exactly as is
                    output_doc.insert_pdf(src_doc, from_page=0, to_page=page_count-1)
                    current_page += page_count
                    src_doc.close()
                    if progress_callback:
                        progress = int(((i + 1) / total_files) * 90)
                        progress_callback(progress, f"Merged {pdf_path.name}")
                    self.logger.info(f"Merged {pdf_path.name} ({page_count} pages)")
                except Exception as e:
                    self.logger.error(f"Failed to merge {pdf_path}: {e}")
                    output_doc.close()
                    return False, f"Failed to merge {pdf_path.name}: {e}"

            if job.add_bookmarks and toc_entries:
                output_doc.set_toc(toc_entries)

            if progress_callback:
                progress_callback(95, "Saving merged PDF...")

            job.output_path.parent.mkdir(parents=True, exist_ok=True)
            save_options = {}
            if job.optimize_output:
                save_options = {
                    "garbage": 4,
                    "deflate": True,
                    "clean": True
                }
            output_doc.save(str(job.output_path), **save_options)
            output_doc.close()

            if progress_callback:
                progress_callback(100, "Merge completed")

            total_pages = current_page
            output_size = job.output_path.stat().st_size
            size_mb = output_size / (1024 * 1024)

            return True, f"Successfully merged {total_files} files into {total_pages} pages ({size_mb:.2f} MB)"
        except Exception as e:
            self.logger.error(f"Merge failed: {e}")
            return False, f"Merge operation failed: {e}"

# ---------------------------
# Worker threads
# ---------------------------
class InfoWorker(QThread):
    info_fetched = pyqtSignal(int, object)
    error_occurred = pyqtSignal(str)

    def __init__(self, pdf_path: Path, order_index: int):
        super().__init__()
        self.pdf_path = pdf_path
        self.order_index = order_index
        self.processor = PDFProcessor()
        self._is_cancelled = False

    def run(self):
        if not self._is_cancelled:
            try:
                info = self.processor.get_pdf_info(self.pdf_path)
                self.info_fetched.emit(self.order_index, info)
            except Exception as e:
                self.error_occurred.emit(f"Error reading PDF: {e}")

    def cancel(self):
        self._is_cancelled = True

class MergeWorker(QThread):
    progress_updated = pyqtSignal(int, str)
    merge_completed = pyqtSignal(bool, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, job: MergeJob):
        super().__init__()
        self.job = job
        self.processor = PDFProcessor()
        self._is_cancelled = False

    def run(self):
        if self._is_cancelled:
            return
        try:
            success, message = self.processor.merge_pdfs(
                self.job,
                progress_callback=self._progress_callback,
                cancel_check=lambda: self._is_cancelled,
            )
            if not self._is_cancelled:
                self.merge_completed.emit(success, message)
        except Exception as e:
            if not self._is_cancelled:
                self.error_occurred.emit(f"Merge error: {e}")

    def _progress_callback(self, progress: int, message: str):
        if not self._is_cancelled:
            self.progress_updated.emit(progress, message)

    def cancel(self):
        self._is_cancelled = True

# ---------------------------
# Custom list widget with drag-drop
# ---------------------------
class PDFListWidget(QListWidget):
    """Custom list widget supporting drag-and-drop reordering."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAcceptDrops(True)

# ---------------------------
# Main GUI
# ---------------------------
class PDFMergerGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setup_logging()
        self.pdf_documents: List[PDFDocument] = []
        self.output_path: Optional[Path] = None
        self.info_workers: List[InfoWorker] = []
        self.merge_worker: Optional[MergeWorker] = None
        self._pending_pdf_docs: dict[int, PDFDocument] = {}
        self._next_order_index = 0
        self._next_display_index = 0

        self.init_ui()

    def setup_logging(self):
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s - %(levelname)s - %(message)s"
        )
        self.logger = logging.getLogger(__name__)

    def init_ui(self):
        self.setWindowTitle("PDF Merger Tool – Advanced")
        self.resize(1100, 750)
        self.center_window()
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)
        splitter.addWidget(self.create_left_panel())
        splitter.addWidget(self.create_right_panel())
        splitter.setSizes([500, 600])
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)
        self.status_bar.showMessage("Add PDF files to begin")

    def center_window(self):
        """Center the window on the screen."""
        screen = QApplication.primaryScreen().geometry()
        window_geometry = self.frameGeometry()
        center_point = screen.center()
        window_geometry.moveCenter(center_point)
        self.move(window_geometry.topLeft())

    def create_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        files_group = QGroupBox("PDF Files to Merge (Drag to Reorder)")
        files_layout = QVBoxLayout(files_group)
        btn_layout = QHBoxLayout()
        self.add_files_btn = QPushButton("Add PDF Files")
        self.add_files_btn.clicked.connect(self.add_pdf_files)
        self.remove_selected_btn = QPushButton("Remove Selected")
        self.remove_selected_btn.clicked.connect(self.remove_selected_files)
        self.remove_selected_btn.setEnabled(False)
        self.clear_all_btn = QPushButton("Clear All")
        self.clear_all_btn.clicked.connect(self.clear_all_files)
        self.clear_all_btn.setEnabled(False)
        btn_layout.addWidget(self.add_files_btn)
        btn_layout.addWidget(self.remove_selected_btn)
        btn_layout.addWidget(self.clear_all_btn)
        files_layout.addLayout(btn_layout)
        self.pdf_list = PDFListWidget()
        self.pdf_list.itemSelectionChanged.connect(self.on_selection_changed)
        self.pdf_list.itemDoubleClicked.connect(self.on_item_double_clicked)
        files_layout.addWidget(self.pdf_list)
        order_layout = QHBoxLayout()
        self.move_up_btn = QPushButton("Move Up")
        self.move_up_btn.clicked.connect(self.move_selected_up)
        self.move_up_btn.setEnabled(False)
        self.move_down_btn = QPushButton("Move Down")
        self.move_down_btn.clicked.connect(self.move_selected_down)
        self.move_down_btn.setEnabled(False)
        order_layout.addWidget(self.move_up_btn)
        order_layout.addWidget(self.move_down_btn)
        files_layout.addLayout(order_layout)
        layout.addWidget(files_group)
        output_group = QGroupBox("Output Settings")
        output_layout = QVBoxLayout(output_group)
        path_layout = QHBoxLayout()
        path_layout.addWidget(QLabel("Output File:"))
        self.output_path_btn = QPushButton("Select")
        self.output_path_btn.clicked.connect(self.select_output_file)
        path_layout.addWidget(self.output_path_btn)
        output_layout.addLayout(path_layout)
        self.output_path_edit = QLineEdit()
        self.output_path_edit.setPlaceholderText("Auto-generated from first PDF")
        self.output_path_edit.textChanged.connect(self.on_output_path_changed)
        output_layout.addWidget(self.output_path_edit)
        self.add_bookmarks_cb = QCheckBox("Add bookmarks for each PDF")
        self.add_bookmarks_cb.setChecked(True)
        self.add_bookmarks_cb.setToolTip("Creates a table of contents with links to each merged PDF")
        output_layout.addWidget(self.add_bookmarks_cb)
        self.optimize_cb = QCheckBox("Optimize output file (reduce size)")
        self.optimize_cb.setChecked(True)
        self.optimize_cb.setToolTip("Applies compression and cleanup to reduce file size")
        output_layout.addWidget(self.optimize_cb)
        self.open_folder_cb = QCheckBox("Open output folder when complete")
        self.open_folder_cb.setChecked(True)
        output_layout.addWidget(self.open_folder_cb)
        layout.addWidget(output_group)
        self.merge_btn = QPushButton("Merge PDF Files")
        self.merge_btn.clicked.connect(self.start_merge)
        self.merge_btn.setEnabled(False)
        self.merge_btn.setFont(QFont("Arial", 10, QFont.Weight.Bold))
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_operation)
        self.cancel_btn.setEnabled(False)
        layout.addWidget(self.merge_btn)
        layout.addWidget(self.cancel_btn)
        return panel

    def create_right_panel(self) -> QWidget:
        tab_widget = QTabWidget()
        details_tab = QWidget()
        details_layout = QVBoxLayout(details_tab)
        details_layout.addWidget(QLabel("Selected PDF Details:"))
        self.pdf_details_text = QTextEdit()
        self.pdf_details_text.setReadOnly(True)
        details_layout.addWidget(self.pdf_details_text)
        tab_widget.addTab(details_tab, "PDF Details")
        summary_tab = QWidget()
        summary_layout = QVBoxLayout(summary_tab)
        summary_layout.addWidget(QLabel("Merge Summary:"))
        self.summary_text = QTextEdit()
        self.summary_text.setReadOnly(True)
        summary_layout.addWidget(self.summary_text)
        tab_widget.addTab(summary_tab, "Summary")
        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        log_layout.addWidget(QLabel("Operation Log:"))
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        tab_widget.addTab(log_tab, "Log")
        return tab_widget

    def generate_output_filename(self) -> Optional[Path]:
        """Generate output filename based on first PDF and timestamp."""
        if not self.pdf_documents:
            return None
        first_pdf = self.get_ordered_documents()[0]
        base_name = first_pdf.path.stem
        import re
        cleaned = re.sub(r'[^\w\s-]', '', base_name)
        cleaned = re.sub(r'[\s\-_]+', '_', cleaned)
        cleaned = cleaned.strip('_')
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_name = f"{cleaned}_merged_{timestamp}.pdf"
        output_path = first_pdf.path.parent / output_name
        return output_path

    def get_ordered_documents(self) -> List[PDFDocument]:
        """Return PDFDocuments in the current UI order."""
        ordered = []
        for i in range(self.pdf_list.count()):
            item = self.pdf_list.item(i)
            pdf_doc = item.data(Qt.ItemDataRole.UserRole)
            ordered.append(pdf_doc)
        return ordered

    # ---- UI Event Handlers ----
    def add_pdf_files(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "Select PDF Files", "", "PDF Files (*.pdf);;All Files (*)"
        )
        if file_paths:
            for file_path in file_paths:
                pdf_path = Path(file_path)
                if any(doc.path == pdf_path for doc in self.pdf_documents):
                    self.log_text.append(f"⚠ Already added: {pdf_path.name}")
                    continue
                if any(worker.pdf_path == pdf_path for worker in self.info_workers if worker.isRunning()):
                    self.log_text.append(f"⚠ Already loading: {pdf_path.name}")
                    continue
                worker = InfoWorker(pdf_path, self._next_order_index)
                self._next_order_index += 1
                worker.info_fetched.connect(self.on_pdf_info_fetched)
                worker.error_occurred.connect(self.on_info_error)
                self.info_workers.append(worker)
                worker.start()
                self.log_text.append(f"Loading: {pdf_path.name}")
            self.update_ui_state()

    def on_pdf_info_fetched(self, order_index: int, pdf_doc: PDFDocument):
        self._pending_pdf_docs[order_index] = pdf_doc
        self._flush_loaded_pdfs_in_order()

    def _flush_loaded_pdfs_in_order(self):
        while self._next_display_index in self._pending_pdf_docs:
            pdf_doc = self._pending_pdf_docs.pop(self._next_display_index)
            self._next_display_index += 1
            self._append_pdf_document(pdf_doc)

    def _append_pdf_document(self, pdf_doc: PDFDocument):
        self.pdf_documents.append(pdf_doc)
        if pdf_doc.is_valid:
            size_kb = pdf_doc.file_size / 1024
            item_text = f"{pdf_doc.path.name} ({pdf_doc.page_count} pages, {size_kb:.1f} KB)"
            self.log_text.append(f"✓ Loaded: {pdf_doc.path.name} - {pdf_doc.page_count} pages")
        else:
            item_text = f"❌ {pdf_doc.path.name} (INVALID)"
            self.log_text.append(f"✗ Failed: {pdf_doc.path.name} - {pdf_doc.error_message}")
        item = QListWidgetItem(item_text)
        item.setData(Qt.ItemDataRole.UserRole, pdf_doc)
        self.pdf_list.addItem(item)
        if len(self.pdf_documents) == 1 and not self.output_path_edit.text():
            output_path = self.generate_output_filename()
            if output_path:
                self.output_path = output_path
                self.output_path_edit.setText(str(output_path))
        self.update_summary()
        self.update_ui_state()

    def on_info_error(self, error_msg: str):
        self.log_text.append(f"✗ {error_msg}")

    def remove_selected_files(self):
        selected_items = self.pdf_list.selectedItems()
        if not selected_items:
            return
        for item in selected_items:
            row = self.pdf_list.row(item)
            pdf_doc = item.data(Qt.ItemDataRole.UserRole)
            self.pdf_documents.remove(pdf_doc)
            self.pdf_list.takeItem(row)
            self.log_text.append(f"Removed: {pdf_doc.path.name}")
        if self.pdf_documents and not self.output_path_edit.text():
            output_path = self.generate_output_filename()
            if output_path:
                self.output_path = output_path
                self.output_path_edit.setText(str(output_path))
        self.update_summary()
        self.update_ui_state()

    def clear_all_files(self):
        reply = QMessageBox.question(
            self, "Clear All",
            "Remove all PDF files from the list?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.pdf_documents.clear()
            self.pdf_list.clear()
            self.pdf_details_text.clear()
            self.summary_text.clear()
            self.output_path_edit.clear()
            self.output_path = None
            self.log_text.append("Cleared all PDF files")
            self.update_ui_state()

    def move_selected_up(self):
        current_row = self.pdf_list.currentRow()
        if current_row > 0:
            item = self.pdf_list.takeItem(current_row)
            self.pdf_list.insertItem(current_row - 1, item)
            self.pdf_list.setCurrentRow(current_row - 1)
            self.log_text.append(f"Moved up: {item.text()}")
            self.update_summary()

    def move_selected_down(self):
        current_row = self.pdf_list.currentRow()
        if current_row < self.pdf_list.count() - 1:
            item = self.pdf_list.takeItem(current_row)
            self.pdf_list.insertItem(current_row + 1, item)
            self.pdf_list.setCurrentRow(current_row + 1)
            self.log_text.append(f"Moved down: {item.text()}")
            self.update_summary()

    def on_selection_changed(self):
        selected_items = self.pdf_list.selectedItems()
        self.remove_selected_btn.setEnabled(len(selected_items) > 0)
        current_row = self.pdf_list.currentRow()
        self.move_up_btn.setEnabled(current_row > 0)
        self.move_down_btn.setEnabled(
            current_row >= 0 and current_row < self.pdf_list.count() - 1
        )
        if len(selected_items) == 1:
            pdf_doc = selected_items[0].data(Qt.ItemDataRole.UserRole)
            self.show_pdf_details(pdf_doc)

    def on_item_double_clicked(self, item):
        pdf_doc = item.data(Qt.ItemDataRole.UserRole)
        self.show_pdf_details(pdf_doc)

    def show_pdf_details(self, pdf_doc: PDFDocument):
        details = [
            f"Filename: {pdf_doc.path.name}",
            f"Full Path: {pdf_doc.path}",
            f"Title: {pdf_doc.title}",
            f"Pages: {pdf_doc.page_count}",
            f"File Size: {pdf_doc.file_size / 1024:.2f} KB",
            f"Valid: {'Yes' if pdf_doc.is_valid else 'No'}"
        ]
        if not pdf_doc.is_valid:
            details.append(f"Error: {pdf_doc.error_message}")
        self.pdf_details_text.setText("\n".join(details))

    def select_output_file(self):
        default_name = ""
        if self.output_path:
            default_name = str(self.output_path)
        elif self.pdf_documents:
            default_path = self.generate_output_filename()
            if default_path:
                default_name = str(default_path)
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Merged PDF As", default_name, "PDF Files (*.pdf)"
        )
        if file_path:
            self.output_path = Path(file_path)
            self.output_path_edit.setText(str(self.output_path))
            self.log_text.append(f"Output file: {self.output_path.name}")
            self.update_ui_state()

    def on_output_path_changed(self):
        text = self.output_path_edit.text().strip()
        if text:
            self.output_path = Path(text)
        else:
            self.output_path = None
        self.update_ui_state()

    def update_summary(self):
        ordered_docs = self.get_ordered_documents()
        if not ordered_docs:
            self.summary_text.clear()
            return
        valid_pdfs = [doc for doc in ordered_docs if doc.is_valid]
        invalid_pdfs = [doc for doc in ordered_docs if not doc.is_valid]
        total_pages = sum(doc.page_count for doc in valid_pdfs)
        total_size = sum(doc.file_size for doc in valid_pdfs)
        summary = [
            "=== MERGE SUMMARY ===",
            f"Total PDF files: {len(ordered_docs)}",
            f"Valid files: {len(valid_pdfs)}",
            f"Invalid files: {len(invalid_pdfs)}",
            f"Total pages: {total_pages}",
            f"Combined size: {total_size / (1024 * 1024):.2f} MB",
            "",
            "=== MERGE ORDER ===",
        ]
        for i, doc in enumerate(ordered_docs, 1):
            status = "✓" if doc.is_valid else "✗"
            summary.append(f"{i}. {status} {doc.path.name} ({doc.page_count} pages)")
        if invalid_pdfs:
            summary.append("")
            summary.append("⚠ WARNING: Invalid PDFs will be skipped during merge")
        self.summary_text.setText("\n".join(summary))

    def start_merge(self):
        ordered_docs = self.get_ordered_documents()
        valid_pdfs = [doc for doc in ordered_docs if doc.is_valid]
        if len(valid_pdfs) < 2:
            QMessageBox.warning(
                self, "Error",
                "Please add at least 2 valid PDF files to merge."
            )
            return
        if not self.output_path:
            output_path = self.generate_output_filename()
            if not output_path:
                QMessageBox.warning(self, "Error", "Please specify an output file.")
                return
            self.output_path = output_path
            self.output_path_edit.setText(str(self.output_path))
        if self.output_path.exists():
            reply = QMessageBox.question(
                self, "File Exists",
                f"The file {self.output_path.name} already exists.\n\nOverwrite it?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.No:
                return
        job = MergeJob(
            pdf_files=[doc.path for doc in valid_pdfs],
            output_path=self.output_path,
            add_bookmarks=self.add_bookmarks_cb.isChecked(),
            optimize_output=self.optimize_cb.isChecked()
        )
        if self.merge_worker and self.merge_worker.isRunning():
            self.merge_worker.cancel()
            self.merge_worker.wait(2000)
        self.merge_worker = MergeWorker(job)
        self.merge_worker.progress_updated.connect(self.on_progress_updated)
        self.merge_worker.merge_completed.connect(self.on_merge_completed)
        self.merge_worker.error_occurred.connect(self.on_merge_error)
        self.merge_worker.start()
        self.merge_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.add_files_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.log_text.append(f"Starting merge of {len(valid_pdfs)} PDF files...")

    def cancel_operation(self):
        if self.merge_worker and self.merge_worker.isRunning():
            self.merge_worker.cancel()
            self.merge_worker.wait(2000)
            self.log_text.append("Merge cancelled by user")
        self.merge_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.add_files_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_bar.showMessage("Merge cancelled")
        self.update_ui_state()

    def on_progress_updated(self, progress: int, message: str):
        self.progress_bar.setValue(progress)
        self.status_bar.showMessage(message)

    def on_merge_completed(self, success: bool, message: str):
        self.merge_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.add_files_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        if success:
            self.log_text.append(f"✓ {message}")
            self.status_bar.showMessage("Merge completed successfully")
            if self.open_folder_cb.isChecked():
                import subprocess, platform
                try:
                    output_dir = self.output_path.parent
                    if platform.system() == "Windows":
                        os.startfile(str(output_dir))
                    elif platform.system() == "Darwin":
                        subprocess.run(["open", str(output_dir)])
                    else:
                        subprocess.run(["xdg-open", str(output_dir)])
                except Exception as e:
                    self.log_text.append(f"Could not open output folder: {e}")
            QMessageBox.information(
                self, "Success",
                f"PDFs successfully merged!\n\n{message}\n\nOutput: {self.output_path.name}"
            )
        else:
            self.log_text.append(f"✗ Merge failed: {message}")
            self.status_bar.showMessage("Merge failed")
            QMessageBox.critical(self, "Error", f"Merge failed:\n{message}")
        self.update_ui_state()

    def on_merge_error(self, error_msg: str):
        self.merge_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.add_files_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.log_text.append(f"✗ {error_msg}")
        self.status_bar.showMessage("Merge error")
        QMessageBox.critical(self, "Error", error_msg)
        self.update_ui_state()

    def update_ui_state(self):
        has_valid_pdfs = any(doc.is_valid for doc in self.pdf_documents)
        valid_count = sum(1 for doc in self.pdf_documents if doc.is_valid)
        has_output = self.output_path is not None
        self.merge_btn.setEnabled(valid_count >= 2 and has_output)
        self.clear_all_btn.setEnabled(len(self.pdf_documents) > 0)
        if len(self.pdf_documents) == 0:
            self.status_bar.showMessage("Add PDF files to begin")
        elif valid_count < 2:
            self.status_bar.showMessage(f"Add at least {2 - valid_count} more valid PDF file(s)")
        elif not has_output:
            self.status_bar.showMessage("Specify output filename")
        elif self.merge_btn.isEnabled():
            self.status_bar.showMessage(f"Ready to merge {valid_count} PDF files")

    def closeEvent(self, event):
        for worker in self.info_workers:
            if worker.isRunning():
                worker.cancel()
                worker.wait(2000)
        if self.merge_worker and self.merge_worker.isRunning():
            reply = QMessageBox.question(
                self, "Merge in Progress",
                "A merge operation is in progress. Cancel and exit?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.merge_worker.cancel()
                self.merge_worker.wait(2000)
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()

# ---------------------------
# Entry point
# ---------------------------
def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PDF Merger Tool – Advanced")
    app.setStyle("Fusion")
    window = PDFMergerGUI()
    window.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
