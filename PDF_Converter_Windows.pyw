#!/usr/bin/env python3
"""
PDF to Image Converter Tool
Redesigned following professional GUI patterns:
- Cross-platform PyQt6 interface
- Threaded processing for responsiveness
- Comprehensive error handling and logging
- Professional UI layout with proper controls grouping
- Auto-detection of filename prefix from PDF name
"""

import sys
import os
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
from enum import Enum

# PyQt6 imports
try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QFileDialog, QTextEdit, QProgressBar,
        QComboBox, QListWidget, QGroupBox, QCheckBox, QMessageBox,
        QSplitter, QTabWidget, QStatusBar, QLineEdit, QListWidgetItem,
        QSpinBox
    )
    from PyQt6.QtCore import QThread, pyqtSignal, Qt
    from PyQt6.QtGui import QFont
except Exception as e:
    print("Error: PyQt6 is required. Install it with: pip install PyQt6")
    print("Import error:", e)
    sys.exit(1)

# PyMuPDF import
try:
    import fitz
except Exception as e:
    print("Error: PyMuPDF is required. Install it with: pip install PyMuPDF")
    print("Import error:", e)
    sys.exit(1)


# ---------------------------
# Models & enums
# ---------------------------
class ImageFormat(Enum):
    PNG = "png"
    JPEG = "jpg"
    TIFF = "tiff"
    BMP = "bmp"


class ImageQuality(Enum):
    LOW = (72, "Low (72 DPI)")
    MEDIUM = (150, "Medium (150 DPI)")
    HIGH = (300, "High (300 DPI)")
    ULTRA = (600, "Ultra (600 DPI)")
    CUSTOM = (0, "Custom DPI")


@dataclass
class ConversionJob:
    pdf_path: Path
    output_directory: Path
    image_format: ImageFormat
    dpi: int
    page_range: Optional[tuple] = None  # (start, end) or None for all pages
    prefix: str = "page"


@dataclass
class PDFInfo:
    path: Path
    page_count: int
    title: str
    author: str
    creator: str
    producer: str
    creation_date: str
    modification_date: str


# ---------------------------
# PDF processor
# ---------------------------
class PDFProcessor:
    """Handles PDF operations and metadata extraction."""

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def get_pdf_info(self, pdf_path: Path) -> Optional[PDFInfo]:
        """Extract PDF metadata and basic information."""
        try:
            doc = fitz.open(str(pdf_path))
            metadata = doc.metadata
            
            info = PDFInfo(
                path=pdf_path,
                page_count=len(doc),
                title=metadata.get('title', 'Unknown') or pdf_path.stem,
                author=metadata.get('author', 'Unknown') or 'Unknown',
                creator=metadata.get('creator', 'Unknown') or 'Unknown',
                producer=metadata.get('producer', 'Unknown') or 'Unknown',
                creation_date=metadata.get('creationDate', 'Unknown') or 'Unknown',
                modification_date=metadata.get('modDate', 'Unknown') or 'Unknown'
            )
            doc.close()
            return info
            
        except Exception as e:
            self.logger.error(f"Failed to get PDF info for {pdf_path}: {e}")
            return None

    def convert_pdf_to_images(self, job: ConversionJob, progress_callback=None, cancel_check=None) -> bool:
        """Convert PDF pages to images with progress reporting."""
        doc = None
        try:
            doc = fitz.open(str(job.pdf_path))
            total_pages = len(doc)
            
            # Determine page range
            if job.page_range:
                start_page, end_page = job.page_range
                start_page = max(0, start_page - 1)  # Convert to 0-based
                end_page = min(total_pages, end_page)
            else:
                start_page, end_page = 0, total_pages
            
            pages_to_process = end_page - start_page
            
            # Create output directory
            job.output_directory.mkdir(parents=True, exist_ok=True)
            
            # Process each page
            for i, page_num in enumerate(range(start_page, end_page)):
                if cancel_check and cancel_check():
                    self.logger.info("PDF to image conversion cancelled")
                    return False
                page = doc[page_num]
                
                # Create pixmap with specified DPI
                mat = fitz.Matrix(job.dpi / 72, job.dpi / 72)
                pix = page.get_pixmap(matrix=mat)
                
                # Generate output filename
                page_display_num = page_num + 1
                filename = f"{job.prefix}_{page_display_num:03d}.{job.image_format.value}"
                output_path = job.output_directory / filename
                
                # Save image
                pix.save(str(output_path))
                pix = None  # Free memory
                
                # Report progress
                if progress_callback:
                    progress = int(((i + 1) / pages_to_process) * 100)
                    progress_callback(progress, f"Converting page {page_display_num}")
                
                self.logger.info(f"Converted page {page_display_num} to {output_path}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Conversion failed: {e}")
            return False
        finally:
            if doc is not None:
                doc.close()


# ---------------------------
# Worker threads
# ---------------------------
class InfoWorker(QThread):
    info_fetched = pyqtSignal(str, object)
    error_occurred = pyqtSignal(str)

    def __init__(self, pdf_path: Path):
        super().__init__()
        self.pdf_path = pdf_path
        self.processor = PDFProcessor()
        self._is_cancelled = False

    def run(self):
        if not self._is_cancelled:
            try:
                info = self.processor.get_pdf_info(self.pdf_path)
                if info:
                    self.info_fetched.emit(str(self.pdf_path), info)
                else:
                    self.error_occurred.emit(f"Failed to read PDF: {self.pdf_path.name}")
            except Exception as e:
                self.error_occurred.emit(f"Error reading PDF: {e}")

    def cancel(self):
        self._is_cancelled = True


class ConversionWorker(QThread):
    progress_updated = pyqtSignal(int, str)
    conversion_completed = pyqtSignal(bool, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, job: ConversionJob):
        super().__init__()
        self.job = job
        self.processor = PDFProcessor()
        self._is_cancelled = False

    def run(self):
        if self._is_cancelled:
            return
            
        try:
            success = self.processor.convert_pdf_to_images(
                self.job, 
                progress_callback=self._progress_callback,
                cancel_check=lambda: self._is_cancelled,
            )
            
            if not self._is_cancelled:
                message = f"Successfully converted to {self.job.output_directory}" if success else "Conversion failed"
                self.conversion_completed.emit(success, message)
                
        except Exception as e:
            if not self._is_cancelled:
                self.error_occurred.emit(f"Conversion error: {e}")

    def _progress_callback(self, progress: int, message: str):
        if not self._is_cancelled:
            self.progress_updated.emit(progress, message)

    def cancel(self):
        self._is_cancelled = True


# ---------------------------
# Main GUI
# ---------------------------
class PDFImageConverterGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setup_logging()
        self.pdf_file: Optional[Path] = None
        self.pdf_info: Optional[PDFInfo] = None
        self.output_directory: Optional[Path] = None
        self.info_worker: Optional[InfoWorker] = None
        self.conversion_worker: Optional[ConversionWorker] = None

        self.init_ui()

    def setup_logging(self):
        logging.basicConfig(level=logging.DEBUG, format="%(asctime)s - %(levelname)s - %(message)s")
        self.logger = logging.getLogger(__name__)

    def init_ui(self):
        self.setWindowTitle("PDF to Image Converter")
        self.resize(1000, 700)
        
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        
        # Create splitter for left/right panels
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)
        
        splitter.addWidget(self.create_left_panel())
        splitter.addWidget(self.create_right_panel())
        splitter.setSizes([400, 600])

        # Status bar with progress
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)

    def create_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # PDF File Selection Group
        file_group = QGroupBox("PDF File")
        file_layout = QVBoxLayout(file_group)
        
        file_btn_layout = QHBoxLayout()
        self.select_pdf_btn = QPushButton("Select PDF File")
        self.select_pdf_btn.clicked.connect(self.select_pdf_file)
        self.clear_pdf_btn = QPushButton("Clear")
        self.clear_pdf_btn.clicked.connect(self.clear_pdf_file)
        self.clear_pdf_btn.setEnabled(False)
        
        file_btn_layout.addWidget(self.select_pdf_btn)
        file_btn_layout.addWidget(self.clear_pdf_btn)
        file_layout.addLayout(file_btn_layout)
        
        self.pdf_file_label = QLabel("No PDF selected")
        self.pdf_file_label.setWordWrap(True)
        file_layout.addWidget(self.pdf_file_label)
        
        layout.addWidget(file_group)

        # Output Settings Group
        output_group = QGroupBox("Output Settings")
        output_layout = QVBoxLayout(output_group)
        
        # Output directory
        dir_layout = QHBoxLayout()
        dir_layout.addWidget(QLabel("Output Directory:"))
        self.output_dir_btn = QPushButton("Select")
        self.output_dir_btn.clicked.connect(self.select_output_directory)
        dir_layout.addWidget(self.output_dir_btn)
        output_layout.addLayout(dir_layout)
        
        self.output_dir_label = QLabel("Not selected")
        self.output_dir_label.setWordWrap(True)
        output_layout.addWidget(self.output_dir_label)
        
        # Image format
        format_layout = QHBoxLayout()
        format_layout.addWidget(QLabel("Format:"))
        self.format_combo = QComboBox()
        for fmt in ImageFormat:
            self.format_combo.addItem(fmt.value.upper(), fmt)
        format_layout.addWidget(self.format_combo)
        output_layout.addLayout(format_layout)
        
        # Image quality/DPI
        quality_layout = QHBoxLayout()
        quality_layout.addWidget(QLabel("Quality:"))
        self.quality_combo = QComboBox()
        for quality in ImageQuality:
            self.quality_combo.addItem(quality.value[1], quality)
        self.quality_combo.currentIndexChanged.connect(self.on_quality_changed)
        quality_layout.addWidget(self.quality_combo)
        output_layout.addLayout(quality_layout)
        
        # Custom DPI input (initially hidden)
        self.custom_dpi_layout = QHBoxLayout()
        self.custom_dpi_layout.addWidget(QLabel("Custom DPI:"))
        self.custom_dpi_spin = QSpinBox()
        self.custom_dpi_spin.setRange(50, 1200)
        self.custom_dpi_spin.setValue(150)
        self.custom_dpi_layout.addWidget(self.custom_dpi_spin)
        output_layout.addLayout(self.custom_dpi_layout)
        self.custom_dpi_layout.itemAt(0).widget().setVisible(False)
        self.custom_dpi_spin.setVisible(False)
        
        # Filename prefix
        prefix_layout = QHBoxLayout()
        prefix_layout.addWidget(QLabel("Filename Prefix:"))
        self.prefix_edit = QLineEdit("page")
        prefix_layout.addWidget(self.prefix_edit)
        output_layout.addLayout(prefix_layout)
        
        layout.addWidget(output_group)

        # Page Range Group
        range_group = QGroupBox("Page Range")
        range_layout = QVBoxLayout(range_group)
        
        self.all_pages_cb = QCheckBox("Convert all pages")
        self.all_pages_cb.setChecked(True)
        self.all_pages_cb.stateChanged.connect(self.on_page_range_changed)
        range_layout.addWidget(self.all_pages_cb)
        
        self.range_layout = QHBoxLayout()
        self.range_layout.addWidget(QLabel("From page:"))
        self.start_page_spin = QSpinBox()
        self.start_page_spin.setMinimum(1)
        self.range_layout.addWidget(self.start_page_spin)
        
        self.range_layout.addWidget(QLabel("To page:"))
        self.end_page_spin = QSpinBox()
        self.end_page_spin.setMinimum(1)
        self.range_layout.addWidget(self.end_page_spin)
        range_layout.addLayout(self.range_layout)
        
        # Initially disable range controls
        self.start_page_spin.setEnabled(False)
        self.end_page_spin.setEnabled(False)
        
        layout.addWidget(range_group)

        # Options Group
        options_group = QGroupBox("Options")
        options_layout = QVBoxLayout(options_group)
        self.open_folder_cb = QCheckBox("Open output folder when complete")
        self.open_folder_cb.setChecked(True)
        options_layout.addWidget(self.open_folder_cb)
        layout.addWidget(options_group)

        # Action Buttons
        self.convert_btn = QPushButton("Convert PDF to Images")
        self.convert_btn.clicked.connect(self.start_conversion)
        self.convert_btn.setEnabled(False)
        self.convert_btn.setFont(QFont("Arial", 10, QFont.Weight.Bold))
        
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_operation)
        self.cancel_btn.setEnabled(False)
        
        layout.addWidget(self.convert_btn)
        layout.addWidget(self.cancel_btn)
        layout.addStretch()
        
        return panel

    def create_right_panel(self) -> QWidget:
        tab_widget = QTabWidget()
        
        # PDF Info Tab
        info_tab = QWidget()
        info_layout = QVBoxLayout(info_tab)
        info_layout.addWidget(QLabel("PDF Information:"))
        self.pdf_info_text = QTextEdit()
        self.pdf_info_text.setReadOnly(True)
        info_layout.addWidget(self.pdf_info_text)
        tab_widget.addTab(info_tab, "PDF Info")
        
        # Log Tab
        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        log_layout.addWidget(QLabel("Conversion Log:"))
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        tab_widget.addTab(log_tab, "Log")
        
        return tab_widget

    def extract_prefix_from_filename(self, filename: str) -> str:
        """Extract a meaningful prefix from the PDF filename."""
        import re
        
        # Convert to lowercase for processing
        name = filename.lower()
        
        # Remove common suffixes that don't make good prefixes
        suffixes_to_remove = [
            '_pdf', '-pdf', ' pdf',
            '_document', '-document', ' document',
            '_file', '-file', ' file',
            '_final', '-final', ' final',
            '_v1', '_v2', '_v3', '-v1', '-v2', '-v3',
            '_version', '-version', ' version'
        ]
        
        for suffix in suffixes_to_remove:
            if name.endswith(suffix):
                name = name[:-len(suffix)]
                break
        
        # Clean up the name: remove special characters, keep alphanumeric and basic separators
        cleaned = re.sub(r'[^\w\s-]', '', name)
        
        # Replace spaces and multiple separators with single underscore
        cleaned = re.sub(r'[\s\-_]+', '_', cleaned)
        
        # Remove leading/trailing underscores
        cleaned = cleaned.strip('_')
        
        # If result is too short or empty, use default
        if len(cleaned) < 2:
            return "page"
        
        # Limit length to reasonable size
        if len(cleaned) > 20:
            cleaned = cleaned[:20]
        
        return cleaned or "page"

    # ---- UI Event Handlers ----
    def select_pdf_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select PDF File", "", "PDF Files (*.pdf);;All Files (*)"
        )
        if file_path:
            self.pdf_file = Path(file_path)
            self.pdf_file_label.setText(f"Selected: {self.pdf_file.name}")
            self.clear_pdf_btn.setEnabled(True)
            self.log_text.append(f"Selected PDF: {self.pdf_file.name}")
            
            # AUTO-DETECT FILENAME PREFIX FROM PDF NAME
            auto_prefix = self.extract_prefix_from_filename(self.pdf_file.stem)
            self.prefix_edit.setText(auto_prefix)
            self.log_text.append(f"Auto-detected prefix: '{auto_prefix}'")
            
            # Set default output directory to same as PDF
            if not self.output_directory:
                self.output_directory = self.pdf_file.parent
                self.output_dir_label.setText(str(self.output_directory))
            
            # Start info fetching
            self.start_info_worker()
            self.update_ui_state()

    def clear_pdf_file(self):
        if self.info_worker and self.info_worker.isRunning():
            self.info_worker.cancel()
            self.info_worker.wait(2000)
        
        self.pdf_file = None
        self.pdf_info = None
        self.pdf_file_label.setText("No PDF selected")
        self.pdf_info_text.clear()
        self.clear_pdf_btn.setEnabled(False)
        self.start_page_spin.setMaximum(1)
        self.end_page_spin.setMaximum(1)
        
        # RESET PREFIX TO DEFAULT
        self.prefix_edit.setText("page")
        
        self.log_text.append("Cleared PDF file selection")
        self.update_ui_state()

    def select_output_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if directory:
            self.output_directory = Path(directory)
            self.output_dir_label.setText(str(self.output_directory))
            self.log_text.append(f"Output directory: {self.output_directory}")
            self.update_ui_state()

    def on_quality_changed(self):
        quality = self.quality_combo.currentData()
        is_custom = quality == ImageQuality.CUSTOM
        self.custom_dpi_layout.itemAt(0).widget().setVisible(is_custom)
        self.custom_dpi_spin.setVisible(is_custom)

    def on_page_range_changed(self):
        all_pages = self.all_pages_cb.isChecked()
        self.start_page_spin.setEnabled(not all_pages)
        self.end_page_spin.setEnabled(not all_pages)

    def start_info_worker(self):
        if not self.pdf_file:
            return
            
        if self.info_worker and self.info_worker.isRunning():
            self.info_worker.cancel()
            self.info_worker.wait(2000)
        
        self.info_worker = InfoWorker(self.pdf_file)
        self.info_worker.info_fetched.connect(self.on_info_fetched)
        self.info_worker.error_occurred.connect(self.on_info_error)
        self.info_worker.start()
        
        self.status_bar.showMessage("Reading PDF information...")

    def on_info_fetched(self, path_str: str, info: PDFInfo):
        self.pdf_info = info
        
        # Update info display
        info_text = [
            f"File: {info.path.name}",
            f"Title: {info.title}",
            f"Author: {info.author}",
            f"Creator: {info.creator}",
            f"Producer: {info.producer}",
            f"Created: {info.creation_date}",
            f"Modified: {info.modification_date}",
            f"Pages: {info.page_count}"
        ]
        self.pdf_info_text.setText("\n".join(info_text))
        
        # Update page range controls
        self.start_page_spin.setMaximum(info.page_count)
        self.end_page_spin.setMaximum(info.page_count)
        self.start_page_spin.setValue(1)
        self.end_page_spin.setValue(info.page_count)
        
        self.status_bar.showMessage(f"PDF loaded: {info.page_count} pages")
        self.log_text.append(f"✓ PDF info loaded: {info.page_count} pages")
        self.update_ui_state()

    def on_info_error(self, error_msg: str):
        self.log_text.append(f"✗ {error_msg}")
        self.status_bar.showMessage("Failed to read PDF")

    def start_conversion(self):
        if not self.pdf_file or not self.output_directory or not self.pdf_info:
            QMessageBox.warning(self, "Error", "Please select a PDF file and output directory.")
            return
        
        # Get conversion parameters
        image_format = self.format_combo.currentData()
        quality = self.quality_combo.currentData()
        
        if quality == ImageQuality.CUSTOM:
            dpi = self.custom_dpi_spin.value()
        else:
            dpi = quality.value[0]
        
        page_range = None
        if not self.all_pages_cb.isChecked():
            start_page = self.start_page_spin.value()
            end_page = self.end_page_spin.value()
            if start_page > end_page:
                QMessageBox.warning(self, "Error", "Start page cannot be greater than end page.")
                return
            page_range = (start_page, end_page)
        
        prefix = self.prefix_edit.text().strip() or "page"
        
        # Create job
        job = ConversionJob(
            pdf_path=self.pdf_file,
            output_directory=self.output_directory,
            image_format=image_format,
            dpi=dpi,
            page_range=page_range,
            prefix=prefix
        )
        
        # Start conversion
        if self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.conversion_worker.wait(2000)
        
        self.conversion_worker = ConversionWorker(job)
        self.conversion_worker.progress_updated.connect(self.on_progress_updated)
        self.conversion_worker.conversion_completed.connect(self.on_conversion_completed)
        self.conversion_worker.error_occurred.connect(self.on_conversion_error)
        self.conversion_worker.start()
        
        # Update UI for conversion state
        self.convert_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        
        page_info = f"pages {page_range[0]}-{page_range[1]}" if page_range else "all pages"
        self.log_text.append(f"Starting conversion: {page_info} at {dpi} DPI to {image_format.value.upper()}")

    def cancel_operation(self):
        if self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.conversion_worker.wait(2000)
            self.log_text.append("Conversion cancelled by user")
        
        self.convert_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.status_bar.showMessage("Conversion cancelled")
        self.update_ui_state()

    def on_progress_updated(self, progress: int, message: str):
        self.progress_bar.setValue(progress)
        self.status_bar.showMessage(message)

    def on_conversion_completed(self, success: bool, message: str):
        self.convert_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        
        if success:
            self.log_text.append(f"✓ Conversion completed: {message}")
            self.status_bar.showMessage("Conversion completed successfully")
            
            # Open output folder if requested
            if self.open_folder_cb.isChecked():
                import subprocess, platform
                try:
                    if platform.system() == "Windows":
                        os.startfile(str(self.output_directory))
                    elif platform.system() == "Darwin":  # macOS
                        subprocess.run(["open", str(self.output_directory)])
                    else:  # Linux
                        subprocess.run(["xdg-open", str(self.output_directory)])
                except Exception as e:
                    self.log_text.append(f"Could not open output folder: {e}")
            
            QMessageBox.information(self, "Success", f"PDF successfully converted!\n\n{message}")
        else:
            self.log_text.append(f"✗ Conversion failed: {message}")
            self.status_bar.showMessage("Conversion failed")
            QMessageBox.critical(self, "Error", f"Conversion failed:\n{message}")
        
        self.update_ui_state()

    def on_conversion_error(self, error_msg: str):
        self.convert_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.log_text.append(f"✗ {error_msg}")
        self.status_bar.showMessage("Conversion error")
        QMessageBox.critical(self, "Error", error_msg)
        self.update_ui_state()

    def update_ui_state(self):
        has_pdf = self.pdf_file is not None
        has_output_dir = self.output_directory is not None
        has_info = self.pdf_info is not None
        
        self.convert_btn.setEnabled(has_pdf and has_output_dir and has_info)
        
        if not has_pdf:
            self.status_bar.showMessage("Select a PDF file to begin")
        elif not has_output_dir:
            self.status_bar.showMessage("Select output directory")
        elif not has_info:
            self.status_bar.showMessage("Loading PDF information...")
        elif self.convert_btn.isEnabled():
            self.status_bar.showMessage("Ready to convert")

    def closeEvent(self, event):
        # Clean shutdown of worker threads
        if self.info_worker and self.info_worker.isRunning():
            self.info_worker.cancel()
            self.info_worker.wait(2000)
        
        if self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.conversion_worker.wait(2000)
        
        event.accept()


# ---------------------------
# Entry point
# ---------------------------
def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PDF to Image Converter")
    
    # Set application icon if available
    try:
        from PyQt6.QtGui import QIcon
        # You could set an icon here if you have one
        # app.setWindowIcon(QIcon("icon.png"))
    except:
        pass
    
    window = PDFImageConverterGUI()
    window.show()
    
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
