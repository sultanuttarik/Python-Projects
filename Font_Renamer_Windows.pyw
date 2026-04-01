#!/usr/bin/env python3
"""
FontForge-powered Font Renaming Tool for Windows
Uses external FontForge process to extract metadata and rename font files
"""

import sys
import os
import subprocess
import logging
from pathlib import Path
from typing import List, Optional, Dict
from dataclasses import dataclass
import tempfile
import shutil
import re

try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QFileDialog, QTextEdit, QProgressBar,
        QListWidget, QGroupBox, QCheckBox, QMessageBox, QSplitter, QTabWidget, QStatusBar, QLineEdit,
        QListWidgetItem
    )
    from PyQt6.QtCore import QThread, pyqtSignal, Qt
except ImportError:
    print("Error: PyQt6 is required. Install it with: pip install PyQt6")
    sys.exit(1)


@dataclass
class RenameJob:
    """Represents a font renaming job"""
    input_path: Path
    output_path: Path
    replace_original: bool = False


class FontForgeExecutor:
    """Manages FontForge command-line operations"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.fontforge_path = self.find_fontforge()

    def find_fontforge(self) -> Optional[str]:
        """Locate FontForge executable on Windows"""
        possible_paths = [
            r"C:\Program Files (x86)\FontForgeBuilds\bin\fontforge.exe",
            r"C:\Program Files\FontForgeBuilds\bin\fontforge.exe",
            "fontforge.exe",  # In PATH
            "fontforge"       # In PATH (no .exe)
        ]
        for path in possible_paths:
            if shutil.which(path):
                self.logger.info(f"Found FontForge at: {path}")
                return path
        self.logger.error("FontForge executable not found")
        return None

    def get_font_info(self, font_path: Path) -> Optional[Dict]:
        """Extract font metadata using FontForge script"""
        if not self.fontforge_path:
            self.logger.error("FontForge path not set")
            return None
        try:
            # Ensure forward slashes for FontForge compatibility
            font_path_str = str(font_path).replace('\\', '/')
            script_content = f"""#!/usr/bin/env python
import fontforge
import sys
try:
    font = fontforge.open(r"{font_path_str}")
    print(f"FAMILY_NAME:{{getattr(font, 'familyname', '{font_path.stem}')}}")
    print(f"FONT_NAME:{{getattr(font, 'fontname', '{font_path.stem}')}}")
    print(f"WEIGHT:{{getattr(font, 'weight', 'Unknown')}}")
    print(f"VERSION:{{getattr(font, 'version', 'Unknown')}}")
    font.close()
except Exception as e:
    print(f"ERROR: {{str(e)}}")
    sys.exit(1)
"""
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
                f.write(script_content)
                script_path = f.name
            try:
                cmd = [self.fontforge_path, "-script", script_path]
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform.startswith("win") else 0
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=120,  # Increased timeout for large files
                    cwd=font_path.parent,
                    creationflags=creationflags  # Hide console window on Windows
                )
                if result.returncode == 0 and result.stdout:
                    info = {'format': font_path.suffix.lower().lstrip('.')}
                    for line in result.stdout.strip().split('\n'):
                        if ':' in line and not line.startswith('ERROR'):
                            key, value = line.split(':', 1)
                            info[key.lower()] = value.strip()
                    return info
                else:
                    self.logger.error(f"FontForge failed for {font_path}: {result.stderr}")
                    return {
                        'format': font_path.suffix.lower().lstrip('.'),
                        'family_name': font_path.stem,
                        'font_name': font_path.stem,
                        'weight': 'Unknown',
                        'version': 'Unknown'
                    }
            finally:
                try:
                    os.unlink(script_path)
                except OSError:
                    self.logger.warning(f"Failed to delete temporary script: {script_path}")
        except subprocess.TimeoutExpired:
            self.logger.error(f"FontForge timeout for {font_path}")
            return None
        except Exception as e:
            self.logger.error(f"Error processing {font_path}: {str(e)}")
            return None


class InfoWorker(QThread):
    """Thread to fetch font metadata"""
    info_fetched = pyqtSignal(str, object)
    all_fetched = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self, paths: List[Path], executor: FontForgeExecutor):
        super().__init__()
        self.paths = paths
        self.executor = executor
        self._is_cancelled = False

    def run(self):
        for path in self.paths:
            if self._is_cancelled:
                break
            info = self.executor.get_font_info(path)
            if info is None:
                self.error_occurred.emit(f"Failed to fetch metadata for {path.name}")
            self.info_fetched.emit(str(path), info)
        if not self._is_cancelled:
            self.all_fetched.emit()

    def cancel(self):
        self._is_cancelled = True


class RenameWorker(QThread):
    """Thread to perform font renaming"""
    progress_updated = pyqtSignal(int)
    job_completed = pyqtSignal(str, bool, str)
    all_completed = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self, jobs: List[RenameJob], overwrite: bool):
        super().__init__()
        self.jobs = jobs
        self.overwrite = overwrite
        self._is_cancelled = False

    def run(self):
        total_jobs = len(self.jobs)
        for i, job in enumerate(self.jobs):
            if self._is_cancelled:
                break
            try:
                self.progress_updated.emit(int(((i + 1) / total_jobs) * 100))
                if job.replace_original:
                    backup_path = job.input_path.with_suffix(job.input_path.suffix + '.backup_tmp')
                    try:
                        new_path = job.input_path.parent / job.output_path.name
                        if new_path == job.input_path:
                            self.job_completed.emit(str(job.input_path), True, "Name unchanged")
                            continue
                        if new_path.exists() and not self.overwrite:
                            self.job_completed.emit(str(job.input_path), False, "Skipped (target exists)")
                            continue
                        if backup_path.exists():
                            backup_path.unlink()
                        job.input_path.replace(backup_path)
                        try:
                            if new_path.exists():
                                new_path.unlink()
                            backup_path.replace(new_path)
                            self.job_completed.emit(str(job.input_path), True, f"Replaced as {new_path.name}")
                        except Exception:
                            if backup_path.exists() and not job.input_path.exists():
                                backup_path.replace(job.input_path)
                            raise
                    except (PermissionError, OSError) as e:
                        if backup_path.exists():
                            try:
                                if not job.input_path.exists():
                                    backup_path.replace(job.input_path)
                                else:
                                    backup_path.unlink()
                            except OSError:
                                pass
                        self.job_completed.emit(str(job.input_path), False, f"Error: {str(e)}")
                else:
                    if job.output_path.exists() and not self.overwrite:
                        self.job_completed.emit(str(job.input_path), False, "Skipped (file exists)")
                        continue
                    job.output_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(job.input_path, job.output_path)
                    self.job_completed.emit(str(job.input_path), True, f"Copied to {job.output_path.name}")
            except Exception as e:
                self.job_completed.emit(str(job.input_path), False, f"Error: {str(e)}")
        if not self._is_cancelled:
            self.all_completed.emit()

    def cancel(self):
        self._is_cancelled = True


class FontRenamerGUI(QMainWindow):
    """Main GUI for font renaming application"""

    def __init__(self):
        super().__init__()
        self.executor = FontForgeExecutor()
        self.font_files: List[Path] = []
        self.font_infos: Dict[str, Optional[Dict]] = {}
        self.output_directory: Optional[Path] = None
        self.info_worker: Optional[InfoWorker] = None
        self.rename_worker: Optional[RenameWorker] = None
        self.setup_logging()
        self.init_ui()
        self.check_fontforge()

    def setup_logging(self):
        """Configure logging to console only"""
        logging.basicConfig(
            level=logging.DEBUG,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)

    def check_fontforge(self):
        """Verify FontForge availability"""
        if self.executor.fontforge_path:
            self.status_bar.showMessage(f"FontForge found: {self.executor.fontforge_path}")
            self.log_text.append(f"✓ FontForge found: {self.executor.fontforge_path}")
        else:
            self.status_bar.showMessage("FontForge not found - please install")
            self.log_text.append("✗ FontForge not found! Install from: https://fontforge.org/en-US/downloads/windows/")

    def init_ui(self):
        """Initialize the GUI layout"""
        self.setWindowTitle("Font Renamer - Windows")
        self.setGeometry(100, 100, 1000, 700)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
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
        """Create left panel with controls"""
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # FontForge Path
        ff_group = QGroupBox("FontForge")
        ff_layout = QHBoxLayout(ff_group)
        self.ff_path_edit = QLineEdit(self.executor.fontforge_path or "")
        self.ff_path_edit.setReadOnly(True)
        self.ff_path_edit.setPlaceholderText("FontForge executable path")
        ff_browse_btn = QPushButton("Browse")
        ff_browse_btn.clicked.connect(self.browse_fontforge)
        ff_layout.addWidget(self.ff_path_edit)
        ff_layout.addWidget(ff_browse_btn)
        layout.addWidget(ff_group)

        # Font Files
        file_group = QGroupBox("Font Files")
        file_layout = QVBoxLayout(file_group)
        file_buttons = QHBoxLayout()
        self.add_files_btn = QPushButton("Add Files")
        self.add_files_btn.clicked.connect(self.add_font_files)
        self.add_folder_btn = QPushButton("Add Folder")
        self.add_folder_btn.clicked.connect(self.add_font_folder)
        self.clear_files_btn = QPushButton("Clear All")
        self.clear_files_btn.clicked.connect(self.clear_font_files)
        file_buttons.addWidget(self.add_files_btn)
        file_buttons.addWidget(self.add_folder_btn)
        file_buttons.addWidget(self.clear_files_btn)
        file_layout.addLayout(file_buttons)
        self.file_list = QListWidget()
        self.file_list.itemSelectionChanged.connect(self.update_font_info)
        file_layout.addWidget(self.file_list)
        layout.addWidget(file_group)

        # Naming Settings
        naming_group = QGroupBox("Naming")
        naming_layout = QVBoxLayout(naming_group)
        template_layout = QHBoxLayout()
        template_layout.addWidget(QLabel("Template:"))
        self.template_edit = QLineEdit("{font_name}.{extension}")
        self.template_edit.textChanged.connect(self.update_file_display)
        template_layout.addWidget(self.template_edit)
        naming_layout.addLayout(template_layout)
        naming_layout.addWidget(QLabel("Placeholders: {family_name}, {font_name}, {weight}, {version}, {extension}"))
        layout.addWidget(naming_group)

        # Output Settings
        output_group = QGroupBox("Output")
        output_layout = QVBoxLayout(output_group)
        self.replace_original_cb = QCheckBox("Replace original files")
        self.replace_original_cb.stateChanged.connect(self.on_replace_original_changed)
        output_layout.addWidget(self.replace_original_cb)
        dir_layout = QHBoxLayout()
        dir_layout.addWidget(QLabel("Output Directory:"))
        self.output_dir_btn = QPushButton("Select")
        self.output_dir_btn.clicked.connect(self.select_output_directory)
        dir_layout.addWidget(self.output_dir_btn)
        output_layout.addLayout(dir_layout)
        self.output_dir_label = QLabel("Not selected")
        output_layout.addWidget(self.output_dir_label)
        layout.addWidget(output_group)

        # Options
        options_group = QGroupBox("Options")
        options_layout = QVBoxLayout(options_group)
        self.replace_spaces_cb = QCheckBox("Replace spaces with underscores")
        self.replace_spaces_cb.stateChanged.connect(self.update_file_display)
        self.overwrite_cb = QCheckBox("Overwrite existing files")
        options_layout.addWidget(self.replace_spaces_cb)
        options_layout.addWidget(self.overwrite_cb)
        layout.addWidget(options_group)

        # Action Buttons
        self.rename_btn = QPushButton("Rename Fonts")
        self.rename_btn.clicked.connect(self.start_rename)
        self.rename_btn.setEnabled(False)
        layout.addWidget(self.rename_btn)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_operation)
        self.cancel_btn.setEnabled(False)
        layout.addWidget(self.cancel_btn)
        layout.addStretch()
        return panel

    def create_right_panel(self) -> QWidget:
        """Create right panel with tabs"""
        tab_widget = QTabWidget()
        info_tab = QWidget()
        info_layout = QVBoxLayout(info_tab)
        self.font_info_text = QTextEdit()
        self.font_info_text.setReadOnly(True)
        info_layout.addWidget(QLabel("Font Information:"))
        info_layout.addWidget(self.font_info_text)
        tab_widget.addTab(info_tab, "Font Info")
        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(QLabel("Log:"))
        log_layout.addWidget(self.log_text)
        tab_widget.addTab(log_tab, "Log")
        return tab_widget

    def browse_fontforge(self):
        """Browse for FontForge executable"""
        file_path, _ = QFileDialog.getOpenFileName(self, "Select FontForge", "", "Executables (*.exe)")
        if file_path:
            self.executor.fontforge_path = file_path
            self.ff_path_edit.setText(file_path)
            self.log_text.append(f"FontForge set to: {file_path}")
            self.update_ui_state()

    def on_replace_original_changed(self):
        """Handle replace original checkbox toggle"""
        replace_mode = self.replace_original_cb.isChecked()
        self.output_dir_btn.setEnabled(not replace_mode)
        self.output_dir_label.setText("Not needed (replacing original files)" if replace_mode else
                                      str(self.output_directory or "Not selected"))
        self.update_ui_state()
        self.update_file_display()

    def select_output_directory(self):
        """Select output directory"""
        directory = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if directory:
            self.output_directory = Path(directory)
            self.output_dir_label.setText(str(self.output_directory))
            self.log_text.append(f"Output directory: {self.output_directory}")
            self.update_ui_state()

    def update_ui_state(self):
        """Update UI based on state"""
        has_files = bool(self.font_files)
        has_fontforge = bool(self.executor.fontforge_path)
        replace_mode = self.replace_original_cb.isChecked()
        has_output_dir = replace_mode or self.output_directory is not None
        self.rename_btn.setEnabled(has_files and has_fontforge and has_output_dir)
        self.status_bar.showMessage(
            f"{len(self.font_files)} font(s) selected ({'replace' if replace_mode else 'copy'} mode)"
            if has_files else "FontForge not found" if not has_fontforge else "Ready"
        )

    def add_font_files(self):
        """Add font files to process"""
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select Fonts", "",
            "Fonts (*.ttf *.otf *.woff *.woff2 *.eot *.svg *.ufo *.sfd);;All Files (*)"
        )
        if files:
            new_paths = self._add_files([Path(f) for f in files])
            if new_paths:
                self._start_info_worker(new_paths)

    def add_font_folder(self):
        """Add all font files from a folder"""
        folder = QFileDialog.getExistingDirectory(self, "Select Font Folder")
        if folder:
            folder_path = Path(folder)
            new_paths = [
                f for f in folder_path.rglob('*')
                if f.is_file() and f.suffix.lower() in {'.ttf', '.otf', '.woff', '.woff2', '.eot', '.svg', '.ufo', '.sfd'}
            ]
            new_paths = self._add_files(new_paths)
            if new_paths:
                self._start_info_worker(new_paths)

    def _add_files(self, paths: List[Path]) -> List[Path]:
        """Add files to file list and return new paths"""
        new_paths = []
        for path in paths:
            if not path.exists() or not path.is_file():
                self.log_text.append(f"✗ Invalid file: {path}")
                continue
            if path not in self.font_files:
                self.font_files.append(path)
                item = QListWidgetItem(f"{path.name} (Fetching...)")
                item.setData(Qt.ItemDataRole.UserRole, str(path))
                self.file_list.addItem(item)
                new_paths.append(path)
            else:
                self.log_text.append(f"Skipped duplicate: {path.name}")
        if new_paths:
            self.log_text.append(f"Added {len(new_paths)} font file(s)")
            if not self.output_directory:
                self.output_directory = new_paths[0].parent
                self.output_dir_label.setText(str(self.output_directory))
        self.update_ui_state()
        return new_paths

    def _start_info_worker(self, paths: List[Path]):
        """Start metadata fetching for new files"""
        if self.info_worker and self.info_worker.isRunning():
            self.info_worker.cancel()
            self.info_worker.wait(2000)
        self.info_worker = InfoWorker(paths, self.executor)
        self.info_worker.info_fetched.connect(self.on_info_fetched)
        self.info_worker.all_fetched.connect(self.on_all_fetched)
        self.info_worker.error_occurred.connect(self.log_text.append)
        self.info_worker.start()
        self.status_bar.showMessage(f"Fetching metadata for {len(paths)} files...")

    def clear_font_files(self):
        """Clear all font files"""
        if self.info_worker and self.info_worker.isRunning():
            self.info_worker.cancel()
            self.info_worker.wait(2000)
        self.font_files.clear()
        self.font_infos.clear()
        self.file_list.clear()
        self.font_info_text.clear()
        self.output_directory = None
        self.output_dir_label.setText("Not selected")
        self.log_text.append("Cleared all font files")
        self.update_ui_state()

    def on_info_fetched(self, path_str: str, info: Optional[Dict]):
        """Handle fetched metadata"""
        self.font_infos[path_str] = info
        self.update_file_display()
        self.log_text.append(f"{'✓' if info else '✗'} Metadata for {Path(path_str).name}")

    def on_all_fetched(self):
        """Handle completion of metadata fetching"""
        self.status_bar.showMessage("Metadata fetched")
        self.log_text.append("Metadata fetching completed")
        self.update_ui_state()

    def update_file_display(self):
        """Update file list with new names"""
        replace_mode = self.replace_original_cb.isChecked()
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            path_str = item.data(Qt.ItemDataRole.UserRole)
            path = Path(path_str)
            info = self.font_infos.get(path_str)
            if info:
                new_name = self.compute_new_name(info, path.suffix.lstrip('.'))
                item.setText(f"{path.name} -> {new_name} ({'replace' if replace_mode else 'copy'})"
                             if not new_name.startswith("Error:") else f"{path.name} ({new_name})")
            else:
                item.setText(f"{path.name} (Fetching...)")

    def update_font_info(self):
        """Update font info display"""
        selected = self.file_list.selectedItems()
        if not selected:
            self.font_info_text.clear()
            return
        path_str = selected[0].data(Qt.ItemDataRole.UserRole)
        info = self.font_infos.get(path_str)
        self.font_info_text.setText(
            "\n".join(f"{k.capitalize().replace('_', ' ')}: {v}" for k, v in info.items())
            if info else "No metadata available"
        )

    def compute_new_name(self, info: Dict, ext: str) -> str:
        """Compute new file name from template"""
        try:
            template = self.template_edit.text()
            if not template:
                return "Error: Empty template"
            data = {k: str(v) for k, v in info.items()}
            data['extension'] = ext
            name = template.format_map(data)
            name = re.sub(r'[\\/:*?"<>|]', '_', name)  # Sanitize file name
            if self.replace_spaces_cb.isChecked():
                name = name.replace(' ', '_')
            return re.sub(r'_+', '_', name).strip('_')
        except KeyError as e:
            return f"Error: Invalid placeholder {e}"
        except Exception as e:
            return f"Error: {str(e)}"

    def start_rename(self):
        """Start renaming process"""
        if not self.font_files or not self.executor.fontforge_path:
            QMessageBox.warning(self, "Error", "Please select font files and ensure FontForge is installed.")
            return
        replace_mode = self.replace_original_cb.isChecked()
        if not replace_mode and not self.output_directory:
            QMessageBox.warning(self, "Error", "Select an output directory or enable 'Replace original files'.")
            return

        jobs = []
        for path in self.font_files:
            info = self.font_infos.get(str(path))
            if not info:
                self.log_text.append(f"✗ Skipping {path.name}: No metadata")
                continue
            new_name = self.compute_new_name(info, path.suffix.lstrip('.'))
            if new_name.startswith("Error:"):
                self.log_text.append(f"✗ Skipping {path.name}: {new_name}")
                continue
            output_path = path.parent / new_name if replace_mode else self.output_directory / new_name
            jobs.append(RenameJob(path, output_path, replace_mode))

        if not jobs:
            QMessageBox.warning(self, "Error", "No valid files to rename.")
            return

        if replace_mode:
            reply = QMessageBox.question(
                self, "Confirm", f"Replace {len(jobs)} original files? This cannot be undone.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.log_text.append("Cancelled by user")
                return

        if self.rename_worker and self.rename_worker.isRunning():
            self.rename_worker.cancel()
            self.rename_worker.wait(2000)
        self.rename_worker = RenameWorker(jobs, self.overwrite_cb.isChecked())
        self.rename_worker.progress_updated.connect(self.progress_bar.setValue)
        self.rename_worker.job_completed.connect(self.job_completed)
        self.rename_worker.all_completed.connect(self.rename_completed)
        self.rename_worker.error_occurred.connect(self.log_text.append)
        self.rename_worker.start()
        self.rename_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.log_text.append(f"Starting {'replace' if replace_mode else 'copy'} for {len(jobs)} files...")

    def cancel_operation(self):
        """Cancel ongoing operation"""
        if self.rename_worker and self.rename_worker.isRunning():
            self.rename_worker.cancel()
            self.rename_worker.wait(2000)
            self.log_text.append("Rename cancelled")
        elif self.info_worker and self.info_worker.isRunning():
            self.info_worker.cancel()
            self.info_worker.wait(2000)
            self.log_text.append("Metadata fetch cancelled")
        self.rename_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.update_ui_state()

    def job_completed(self, filepath: str, success: bool, message: str):
        """Handle individual job completion"""
        self.log_text.append(f"{'✓' if success else '✗'} {Path(filepath).name}: {message}")

    def rename_completed(self):
        """Handle completion of all rename jobs"""
        mode = "replace" if self.replace_original_cb.isChecked() else "copy"
        self.log_text.append(f"All {mode} operations completed")
        self.rename_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.status_bar.showMessage(f"{mode.capitalize()} completed")
        QMessageBox.information(self, "Done", f"All font {mode} operations completed!")

    def closeEvent(self, event):
        """Handle window close"""
        if self.info_worker and self.info_worker.isRunning():
            self.info_worker.cancel()
            self.info_worker.wait(2000)
        if self.rename_worker and self.rename_worker.isRunning():
            self.rename_worker.cancel()
            self.rename_worker.wait(2000)
        event.accept()


def main():
    """Application entry point"""
    app = QApplication(sys.argv)
    app.setApplicationName("Font Renamer - Windows")
    window = FontRenamerGUI()
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
