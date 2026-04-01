#!/usr/bin/env python3
"""
Image to PDF Converter Tool
Opposite of the original PDF to Image Converter:
- Select output folder (not file)
- Cross-platform PyQt6 interface
- Threaded processing for responsiveness
- Comprehensive error handling and logging
- Professional UI layout with proper controls grouping
"""

import sys, os, logging, platform, subprocess
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass

# PyQt6 imports
try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QFileDialog, QTextEdit, QProgressBar,
        QComboBox, QListWidget, QGroupBox, QCheckBox, QMessageBox,
        QSplitter, QTabWidget, QStatusBar, QLineEdit, QListWidgetItem
    )
    from PyQt6.QtCore import QThread, pyqtSignal, Qt
    from PyQt6.QtGui import QFont
except Exception as e:
    print("Error: PyQt6 is required. Install it with: pip install PyQt6")
    sys.exit(1)

# PIL import
try:
    from PIL import Image
except Exception as e:
    print("Error: Pillow is required. Install it with: pip install Pillow")
    sys.exit(1)


@dataclass
class ConversionJob:
    image_paths: List[Path]
    output_file: Path
    image_quality: str  # "RGB" or "L"
    prefix: str = "image"


class ImageProcessor:
    """Handles image to PDF conversion."""
    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def convert_images_to_pdf(self, job: ConversionJob, progress_callback=None, cancel_check=None) -> bool:
        """Convert images to a single PDF."""
        images = []
        try:
            if not job.image_paths:
                raise ValueError("No images provided")

            for i, path in enumerate(job.image_paths):
                if cancel_check and cancel_check():
                    self.logger.info("Conversion cancelled before processing completed")
                    return False

                with Image.open(path) as opened_image:
                    img = opened_image.convert(job.image_quality) if opened_image.mode != job.image_quality else opened_image.copy()
                images.append(img)
                if progress_callback:
                    progress_callback(int(((i + 1) / len(job.image_paths)) * 100),
                                      f"Processing {path.name}")

            if cancel_check and cancel_check():
                self.logger.info("Conversion cancelled before saving PDF")
                return False

            first_image, *rest = images
            first_image.save(job.output_file, save_all=True, append_images=rest)
            self.logger.info(f"Saved PDF to {job.output_file}")
            return True
        except Exception as e:
            self.logger.error(f"Conversion failed: {e}")
            return False
        finally:
            for img in images:
                try:
                    img.close()
                except Exception:
                    pass


class ConversionWorker(QThread):
    progress_updated = pyqtSignal(int, str)
    conversion_completed = pyqtSignal(bool, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, job: ConversionJob):
        super().__init__()
        self.job = job
        self.processor = ImageProcessor()
        self._is_cancelled = False

    def run(self):
        if self._is_cancelled:
            return
        try:
            success = self.processor.convert_images_to_pdf(
                self.job,
                progress_callback=self._progress_callback,
                cancel_check=lambda: self._is_cancelled,
            )
            if not self._is_cancelled:
                msg = f"PDF created at {self.job.output_file}" if success else "Conversion failed"
                self.conversion_completed.emit(success, msg)
        except Exception as e:
            if not self._is_cancelled:
                self.error_occurred.emit(f"Conversion error: {e}")

    def _progress_callback(self, progress: int, message: str):
        if not self._is_cancelled:
            self.progress_updated.emit(progress, message)

    def cancel(self):
        self._is_cancelled = True


class ImageToPDFConverterGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setup_logging()
        self.image_files: List[Path] = []
        self.output_dir: Optional[Path] = None
        self.conversion_worker: Optional[ConversionWorker] = None
        self.init_ui()

    def setup_logging(self):
        logging.basicConfig(level=logging.DEBUG, format="%(asctime)s - %(levelname)s - %(message)s")
        self.logger = logging.getLogger(__name__)

    def init_ui(self):
        self.setWindowTitle("Image to PDF Converter")
        self.resize(1000, 700)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        splitter.addWidget(self.create_left_panel())
        splitter.addWidget(self.create_right_panel())
        splitter.setSizes([400, 600])

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)

    def create_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # Image selection group
        file_group = QGroupBox("Images")
        file_layout = QVBoxLayout(file_group)

        btn_layout = QHBoxLayout()
        self.select_images_btn = QPushButton("Select Images")
        self.select_images_btn.clicked.connect(self.select_images)
        self.clear_images_btn = QPushButton("Clear")
        self.clear_images_btn.clicked.connect(self.clear_images)
        self.clear_images_btn.setEnabled(False)
        btn_layout.addWidget(self.select_images_btn)
        btn_layout.addWidget(self.clear_images_btn)
        file_layout.addLayout(btn_layout)

        self.image_list = QListWidget()
        file_layout.addWidget(self.image_list)

        move_layout = QHBoxLayout()
        self.up_btn = QPushButton("Move Up")
        self.down_btn = QPushButton("Move Down")
        self.up_btn.clicked.connect(self.move_up)
        self.down_btn.clicked.connect(self.move_down)
        move_layout.addWidget(self.up_btn)
        move_layout.addWidget(self.down_btn)
        file_layout.addLayout(move_layout)

        layout.addWidget(file_group)

        # Output settings
        output_group = QGroupBox("Output Settings")
        output_layout = QVBoxLayout(output_group)

        out_btn_layout = QHBoxLayout()
        out_btn_layout.addWidget(QLabel("Output Folder:"))
        self.output_folder_btn = QPushButton("Select")
        self.output_folder_btn.clicked.connect(self.select_output_folder)
        out_btn_layout.addWidget(self.output_folder_btn)
        output_layout.addLayout(out_btn_layout)

        self.output_dir_label = QLabel("Not selected")
        self.output_dir_label.setWordWrap(True)
        self.output_dir_label.setToolTip("Not selected")
        output_layout.addWidget(self.output_dir_label)

        # Image color mode
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("Color Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("RGB")
        self.mode_combo.addItem("L")  # grayscale
        mode_layout.addWidget(self.mode_combo)
        output_layout.addLayout(mode_layout)

        # Filename prefix
        prefix_layout = QHBoxLayout()
        prefix_layout.addWidget(QLabel("Filename Prefix:"))
        self.prefix_edit = QLineEdit("image")
        prefix_layout.addWidget(self.prefix_edit)
        output_layout.addLayout(prefix_layout)

        layout.addWidget(output_group)

        # Options
        options_group = QGroupBox("Options")
        options_layout = QVBoxLayout(options_group)
        self.open_folder_cb = QCheckBox("Open output folder when complete")
        self.open_folder_cb.setChecked(True)
        options_layout.addWidget(self.open_folder_cb)
        layout.addWidget(options_group)

        self.convert_btn = QPushButton("Convert Images to PDF")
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

        info_tab = QWidget()
        info_layout = QVBoxLayout(info_tab)
        info_layout.addWidget(QLabel("Selected Images Info:"))
        self.info_text = QTextEdit()
        self.info_text.setReadOnly(True)
        info_layout.addWidget(self.info_text)
        tab_widget.addTab(info_tab, "Info")

        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        log_layout.addWidget(QLabel("Conversion Log:"))
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        tab_widget.addTab(log_tab, "Log")

        return tab_widget

    # image selection and reordering
    def select_images(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select Image Files", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.tiff);;All Files (*)"
        )
        if files:
            self.image_files = [Path(f) for f in files]
            self.refresh_image_list()
            self.clear_images_btn.setEnabled(True)
            self.log_text.append(f"Selected {len(self.image_files)} images")
            self.update_info_text()
            if not self.output_dir:
                self.output_dir = self.image_files[0].parent
                self.output_dir_label.setText(str(self.output_dir))
                self.output_dir_label.setToolTip(str(self.output_dir))
            self.update_ui_state()

    def refresh_image_list(self):
        self.image_list.clear()
        for path in self.image_files:
            QListWidgetItem(path.name, self.image_list)

    def move_up(self):
        current_row = self.image_list.currentRow()
        if current_row > 0:
            self.image_files.insert(current_row - 1, self.image_files.pop(current_row))
            self.refresh_image_list()
            self.image_list.setCurrentRow(current_row - 1)
            self.update_info_text()

    def move_down(self):
        current_row = self.image_list.currentRow()
        if current_row < len(self.image_files) - 1 and current_row >= 0:
            self.image_files.insert(current_row + 1, self.image_files.pop(current_row))
            self.refresh_image_list()
            self.image_list.setCurrentRow(current_row + 1)
            self.update_info_text()

    def clear_images(self):
        self.image_files = []
        self.image_list.clear()
        self.output_dir = None
        self.output_dir_label.setText("Not selected")
        self.output_dir_label.setToolTip("Not selected")
        self.clear_images_btn.setEnabled(False)
        self.info_text.clear()
        self.log_text.append("Cleared image selection")
        self.update_ui_state()

    def select_output_folder(self):
        directory = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if directory:
            self.output_dir = Path(directory)
            self.output_dir_label.setText(str(self.output_dir))
            self.output_dir_label.setToolTip(str(self.output_dir))
            self.log_text.append(f"Output folder: {self.output_dir}")
            self.update_ui_state()

    def update_info_text(self):
        lines = []
        for img_path in self.image_files:
            try:
                with Image.open(img_path) as im:
                    lines.append(f"{img_path.name} - {im.format}, {im.size[0]}x{im.size[1]}px")
            except:
                lines.append(f"{img_path.name} - [Error reading]")
        self.info_text.setText("\n".join(lines))

    def start_conversion(self):
        if not self.image_files or not self.output_dir:
            QMessageBox.warning(self, "Error", "Please select images and output folder.")
            return

        prefix = self.prefix_edit.text().strip() or "image"
        mode = self.mode_combo.currentText()
        out_file = self.output_dir / f"{prefix}.pdf"

        if out_file.exists():
            reply = QMessageBox.question(
                self,
                "File Exists",
                f"The file {out_file.name} already exists.\n\nOverwrite it?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.log_text.append("Cancelled by user")
                return

        job = ConversionJob(
            image_paths=self.image_files,
            output_file=out_file,
            image_quality=mode,
            prefix=prefix
        )

        if self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.conversion_worker.wait(2000)

        self.conversion_worker = ConversionWorker(job)
        self.conversion_worker.progress_updated.connect(self.on_progress_updated)
        self.conversion_worker.conversion_completed.connect(self.on_conversion_completed)
        self.conversion_worker.error_occurred.connect(self.on_conversion_error)
        self.conversion_worker.start()

        self.convert_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self.log_text.append(f"Starting conversion to PDF: {out_file}")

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

            if self.open_folder_cb.isChecked():
                try:
                    if platform.system() == "Windows":
                        os.startfile(str(self.output_dir))
                    elif platform.system() == "Darwin":
                        subprocess.run(["open", str(self.output_dir)])
                    else:
                        subprocess.run(["xdg-open", str(self.output_dir)])
                except Exception as e:
                    self.log_text.append(f"Could not open output folder: {e}")

            QMessageBox.information(self, "Success", f"Images successfully converted!\n\n{message}")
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
        has_images = bool(self.image_files)
        has_output_dir = bool(self.output_dir)
        self.convert_btn.setEnabled(has_images and has_output_dir)

        if not has_images:
            self.status_bar.showMessage("Select images to begin")
        elif not has_output_dir:
            self.status_bar.showMessage("Select output folder")
        elif self.convert_btn.isEnabled():
            self.status_bar.showMessage("Ready to convert")

    def closeEvent(self, event):
        if self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.conversion_worker.wait(2000)
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Image to PDF Converter")
    window = ImageToPDFConverterGUI()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
