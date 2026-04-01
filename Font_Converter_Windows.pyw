#!/usr/bin/env python3
"""
FontForge-powered Font Conversion Tool (cross-platform)
Rewritten for robustness:
- Cross-platform FontForge discovery (PATH + common locations)
- Safe subprocess usage (CREATE_NO_WINDOW only on Windows)
- Proper exception handling and temp file cleanup
- Fixed UI state handling and small bugs
"""

import sys
import os
import shutil
import subprocess
import logging
import tempfile
from pathlib import Path
from typing import List, Optional, Dict
from dataclasses import dataclass
from enum import Enum

# PyQt6 import
try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QFileDialog, QTextEdit, QProgressBar,
        QComboBox, QListWidget, QGroupBox, QCheckBox, QMessageBox,
        QSplitter, QTabWidget, QStatusBar, QLineEdit, QListWidgetItem
    )
    from PyQt6.QtCore import QThread, pyqtSignal, Qt
except Exception as e:
    print("Error: PyQt6 is required. Install it with: pip install PyQt6")
    print("Import error:", e)
    sys.exit(1)


# ---------------------------
# Models & enums
# ---------------------------
class FontFormat(Enum):
    TTF = "ttf"
    OTF = "otf"
    WOFF = "woff"
    WOFF2 = "woff2"
    EOT = "eot"
    SVG = "svg"
    UFO = "ufo"
    SFD = "sfd"


@dataclass
class ConversionJob:
    input_path: Path
    output_path: Path
    target_format: FontFormat
    replace_original: bool = False


# ---------------------------
# FontForge executor
# ---------------------------
class FontForgeExecutor:
    """Manages FontForge command-line operations with cross-platform safety."""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.fontforge_path = self.find_fontforge()

    def find_fontforge(self) -> Optional[str]:
        """Try common locations and PATH to find a FontForge executable."""
        candidates = []

        if sys.platform.startswith("win"):
            # Common Windows install locations + executable names
            candidates.extend([
                r"C:\Program Files (x86)\FontForgeBuilds\bin\fontforge.exe",
                r"C:\Program Files\FontForgeBuilds\bin\fontforge.exe",
                "fontforge.exe",
                "fontforge"
            ])
        else:
            # macOS / Linux common locations and PATH name
            candidates.extend([
                "/usr/local/bin/fontforge",
                "/usr/bin/fontforge",
                "/opt/local/bin/fontforge",
                "fontforge"
            ])

        for candidate in candidates:
            # If an absolute path, check existence; otherwise use shutil.which
            try:
                if os.path.isabs(candidate):
                    if os.path.exists(candidate) and os.access(candidate, os.X_OK):
                        self.logger.info(f"Found FontForge at: {candidate}")
                        return candidate
                else:
                    found = shutil.which(candidate)
                    if found:
                        self.logger.info(f"Found FontForge in PATH: {found}")
                        return found
            except Exception:
                # ignore and continue searching
                continue

        self.logger.error("FontForge executable not found")
        return None

    def _write_script(self, content: str) -> str:
        """Write a temporary script and return its path."""
        fd, script_path = tempfile.mkstemp(suffix=".py", text=True)
        os.close(fd)
        with open(script_path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return script_path

    def get_font_info(self, font_path: Path, timeout: int = 120) -> Optional[Dict]:
        """Extract font metadata using FontForge script.

        Returns a dict or None on failure.
        """
        if not self.fontforge_path:
            self.logger.error("FontForge path not set")
            return None

        # Use simple prints (avoid nested f-string evaluation issues)
        font_path_str = str(font_path).replace('\\', '/')
        script_content = (
            f"import fontforge, sys\n"
            f"try:\n"
            f"    font = fontforge.open(r\"{font_path_str}\")\n"
            f"    print('FAMILY_NAME:' + getattr(font, 'familyname', '{font_path.stem}'))\n"
            f"    print('FONT_NAME:' + getattr(font, 'fontname', '{font_path.stem}'))\n"
            f"    print('WEIGHT:' + getattr(font, 'weight', 'Unknown'))\n"
            f"    print('VERSION:' + getattr(font, 'version', 'Unknown'))\n"
            f"    font.close()\n"
            f"except Exception as e:\n"
            f"    print('ERROR:' + str(e))\n"
            f"    sys.exit(1)\n"
        )

        script_path = None
        try:
            script_path = self._write_script(script_content)

            creationflags = 0
            if sys.platform.startswith("win"):
                # Only set CREATE_NO_WINDOW on Windows if available
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

            proc = subprocess.run(
                [self.fontforge_path, "-script", script_path],
                capture_output=True, text=True, timeout=timeout,
                cwd=str(font_path.parent), creationflags=creationflags
            )

            stdout = proc.stdout or ""
            stderr = proc.stderr or ""

            if proc.returncode == 0 and stdout.strip():
                info = {"format": font_path.suffix.lower().lstrip(".")}
                for line in stdout.strip().splitlines():
                    if ":" in line and not line.startswith("ERROR"):
                        key, val = line.split(":", 1)
                        info[key.strip().lower()] = val.strip()
                return info
            else:
                # If FontForge printed an ERROR line, try to include it in logs
                if stdout.strip().startswith("ERROR:"):
                    self.logger.error(f"FontForge script error for {font_path}: {stdout.strip()}")
                else:
                    self.logger.error(f"FontForge execution failed for {font_path}: {stderr.strip()}")
                # Return fallback minimal info rather than None if desired:
                return {
                    "format": font_path.suffix.lower().lstrip("."),
                    "family_name": font_path.stem,
                    "font_name": font_path.stem,
                    "weight": "Unknown",
                    "version": "Unknown"
                }

        except subprocess.TimeoutExpired:
            self.logger.error(f"FontForge timed out while processing {font_path}")
            return None
        except Exception as e:
            self.logger.exception(f"Unexpected error while getting info for {font_path}: {e}")
            return None
        finally:
            if script_path and os.path.exists(script_path):
                try:
                    os.unlink(script_path)
                except OSError:
                    self.logger.warning(f"Failed to delete temporary script {script_path}")

    def convert_font(self, job: ConversionJob, timeout: int = 120) -> bool:
        """Convert a single font using FontForge script generation.

        Returns True on success, False otherwise.
        """
        if not self.fontforge_path:
            self.logger.error("No FontForge executable available")
            return False

        input_path = str(job.input_path)
        output_path = str(job.output_path)

        # Build a simple script that opens and generates
        # Use simple string concatenation to avoid f-string quoting issues
        script_lines = [
            "import fontforge, sys",
            f"try:",
            f"    font = fontforge.open(r\"{input_path}\")"
        ]

        # Flags for woff/woff2 generation (FontForge expects flags tuple)
        if job.target_format == FontFormat.WOFF2:
            script_lines.append(f"    font.generate(r\"{output_path}\", flags=('woff2',))")
        elif job.target_format == FontFormat.WOFF:
            script_lines.append(f"    font.generate(r\"{output_path}\", flags=('woff',))")
        else:
            script_lines.append(f"    font.generate(r\"{output_path}\")")

        script_lines.extend([
            "    font.close()",
            "    print('SUCCESS')",
            "except Exception as e:",
            "    print('ERROR:' + str(e))",
            "    sys.exit(1)"
        ])

        script_content = "\n".join(script_lines)

        script_path = None
        try:
            script_path = self._write_script(script_content)

            # Ensure output directory exists
            Path(job.output_path).parent.mkdir(parents=True, exist_ok=True)

            creationflags = 0
            if sys.platform.startswith("win"):
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

            proc = subprocess.run(
                [self.fontforge_path, "-script", script_path],
                capture_output=True, text=True, timeout=timeout, creationflags=creationflags
            )

            stdout = proc.stdout or ""
            stderr = proc.stderr or ""

            if proc.returncode == 0:
                # Success if we see SUCCESS in output or simply returncode 0
                self.logger.info(f"Conversion success: {job.input_path} -> {job.output_path}")
                return True
            else:
                # Log helpful details
                if stdout.strip().startswith("ERROR:"):
                    self.logger.error(f"FontForge conversion error: {stdout.strip()}")
                else:
                    self.logger.error(f"FontForge conversion failed: {stderr.strip()}")
                return False

        except subprocess.TimeoutExpired:
            self.logger.error(f"Conversion timed out for {job.input_path}")
            return False
        except Exception as e:
            self.logger.exception(f"Unexpected conversion error for {job.input_path}: {e}")
            return False
        finally:
            if script_path and os.path.exists(script_path):
                try:
                    os.unlink(script_path)
                except OSError:
                    self.logger.warning(f"Failed to remove temp script {script_path}")


# ---------------------------
# Worker threads
# ---------------------------
class InfoWorker(QThread):
    info_fetched = pyqtSignal(str, object)
    all_fetched = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self, paths: List[Path], executor: FontForgeExecutor):
        super().__init__()
        self.paths = paths
        self.executor = executor
        self._is_cancelled = False

    def run(self):
        for p in self.paths:
            if self._is_cancelled:
                break
            try:
                info = self.executor.get_font_info(p)
                if info is None:
                    self.error_occurred.emit(f"Failed to fetch metadata for {p.name}")
                self.info_fetched.emit(str(p), info)
            except Exception as e:
                self.error_occurred.emit(f"Error fetching metadata for {p.name}: {e}")
        if not self._is_cancelled:
            self.all_fetched.emit()

    def cancel(self):
        self._is_cancelled = True


class ConversionWorker(QThread):
    progress_updated = pyqtSignal(int)
    job_completed = pyqtSignal(str, bool, str)
    all_completed = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self, jobs: List[ConversionJob], overwrite: bool):
        super().__init__()
        self.jobs = jobs
        self.overwrite = overwrite
        self.executor = FontForgeExecutor()
        self._is_cancelled = False

    def run(self):
        if not self.executor.fontforge_path:
            self.error_occurred.emit("FontForge executable not found")
            self.all_completed.emit()
            return

        total = len(self.jobs) or 1
        for i, job in enumerate(self.jobs):
            if self._is_cancelled:
                break
            try:
                self.progress_updated.emit(int(((i + 1) / total) * 100))

                # Replacement logic: convert to new file first, then atomically replace if requested
                if job.replace_original:
                    # Keep the temporary file in the same folder and preserve the target extension
                    # so FontForge generates the correct output format.
                    tmp_out = job.input_path.with_name(
                        f"{job.input_path.stem}.__tmp__.{job.target_format.value}"
                    )
                    tmp_job = ConversionJob(job.input_path, tmp_out, job.target_format, replace_original=False)

                    # If target name exists and we won't overwrite, skip
                    final_name = job.input_path.parent / f"{job.input_path.stem}.{job.target_format.value}"
                    if final_name.exists() and not self.overwrite:
                        self.job_completed.emit(str(job.input_path), False, "Skipped (target exists)")
                        # remove any stale tmp if present
                        if tmp_out.exists():
                            try:
                                tmp_out.unlink()
                            except Exception:
                                pass
                        continue

                    ok = self.executor.convert_font(tmp_job)
                    if ok:
                        if self._is_cancelled:
                            if tmp_out.exists():
                                try:
                                    tmp_out.unlink()
                                except Exception:
                                    pass
                            break
                        # attempt to remove original and rename
                        try:
                            # remove original
                            if job.input_path.exists():
                                job.input_path.unlink()
                            if final_name.exists():
                                final_name.unlink()
                            tmp_out.replace(final_name)
                            self.job_completed.emit(str(job.input_path), True, f"Replaced as {final_name.name}")
                        except Exception as e:
                            # cleanup tmp
                            if tmp_out.exists():
                                try:
                                    tmp_out.unlink()
                                except Exception:
                                    pass
                            self.job_completed.emit(str(job.input_path), False, f"Error replacing: {e}")
                    else:
                        # Cleanup and report
                        if tmp_out.exists():
                            try:
                                tmp_out.unlink()
                            except Exception:
                                pass
                        self.job_completed.emit(str(job.input_path), False, "Conversion failed")
                else:
                    # Normal copy-mode conversion to specified output_path
                    if job.output_path.exists() and not self.overwrite:
                        self.job_completed.emit(str(job.input_path), False, "Skipped (file exists)")
                        continue
                    ok = self.executor.convert_font(job)
                    self.job_completed.emit(str(job.input_path), ok, f"Converted to {job.output_path.name}" if ok else "Conversion failed")
            except Exception as e:
                self.job_completed.emit(str(job.input_path), False, f"Error: {e}")

        if not self._is_cancelled:
            self.all_completed.emit()

    def cancel(self):
        self._is_cancelled = True


# ---------------------------
# GUI
# ---------------------------
class FontConverterGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setup_logging()
        self.executor = FontForgeExecutor()
        self.font_files: List[Path] = []
        self.font_infos: Dict[str, Optional[Dict]] = {}
        self.output_directory: Optional[Path] = None
        self.info_worker: Optional[InfoWorker] = None
        self.conversion_worker: Optional[ConversionWorker] = None

        self.init_ui()
        self.check_fontforge()

    def setup_logging(self):
        logging.basicConfig(level=logging.DEBUG, format="%(asctime)s - %(levelname)s - %(message)s")
        self.logger = logging.getLogger(__name__)

    def init_ui(self):
        self.setWindowTitle("Font Converter")
        self.resize(1000, 700)
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        splitter.addWidget(self.create_left_panel())
        splitter.addWidget(self.create_right_panel())
        splitter.setSizes([350, 650])

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)

    def create_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # FontForge path
        ff_group = QGroupBox("FontForge")
        ff_layout = QHBoxLayout(ff_group)
        self.ff_path_edit = QLineEdit(self.executor.fontforge_path or "")
        self.ff_path_edit.setReadOnly(True)
        ff_browse = QPushButton("Browse")
        ff_browse.clicked.connect(self.browse_fontforge)
        ff_layout.addWidget(self.ff_path_edit)
        ff_layout.addWidget(ff_browse)
        layout.addWidget(ff_group)

        # Files
        file_group = QGroupBox("Font Files")
        file_layout = QVBoxLayout(file_group)
        btns = QHBoxLayout()
        self.add_files_btn = QPushButton("Add Files")
        self.add_files_btn.clicked.connect(self.add_font_files)
        self.add_folder_btn = QPushButton("Add Folder")
        self.add_folder_btn.clicked.connect(self.add_font_folder)
        self.clear_files_btn = QPushButton("Clear All")
        self.clear_files_btn.clicked.connect(self.clear_font_files)
        btns.addWidget(self.add_files_btn)
        btns.addWidget(self.add_folder_btn)
        btns.addWidget(self.clear_files_btn)
        file_layout.addLayout(btns)
        self.file_list = QListWidget()
        self.file_list.itemSelectionChanged.connect(self.update_font_info)
        file_layout.addWidget(self.file_list)
        layout.addWidget(file_group)

        # Output settings
        out_group = QGroupBox("Output")
        out_layout = QVBoxLayout(out_group)
        self.replace_original_cb = QCheckBox("Replace original files")
        self.replace_original_cb.stateChanged.connect(self.on_replace_original_changed)
        out_layout.addWidget(self.replace_original_cb)

        fmt_layout = QHBoxLayout()
        fmt_layout.addWidget(QLabel("Target Format:"))
        self.format_combo = QComboBox()
        for fmt in FontFormat:
            self.format_combo.addItem(fmt.value.upper(), fmt)
        self.format_combo.currentIndexChanged.connect(self.update_file_display)
        fmt_layout.addWidget(self.format_combo)
        out_layout.addLayout(fmt_layout)

        dir_layout = QHBoxLayout()
        dir_layout.addWidget(QLabel("Output Directory:"))
        self.output_dir_btn = QPushButton("Select")
        self.output_dir_btn.clicked.connect(self.select_output_directory)
        dir_layout.addWidget(self.output_dir_btn)
        out_layout.addLayout(dir_layout)

        self.output_dir_label = QLabel("Not selected")
        out_layout.addWidget(self.output_dir_label)

        layout.addWidget(out_group)

        # Options
        options_group = QGroupBox("Options")
        options_layout = QVBoxLayout(options_group)
        self.overwrite_cb = QCheckBox("Overwrite existing files")
        options_layout.addWidget(self.overwrite_cb)
        layout.addWidget(options_group)

        # Actions
        self.convert_btn = QPushButton("Convert Fonts")
        self.convert_btn.clicked.connect(self.start_conversion)
        self.convert_btn.setEnabled(False)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_operation)
        self.cancel_btn.setEnabled(False)
        layout.addWidget(self.convert_btn)
        layout.addWidget(self.cancel_btn)
        layout.addStretch()
        return panel

    def create_right_panel(self) -> QWidget:
        tab = QTabWidget()
        info_tab = QWidget()
        info_layout = QVBoxLayout(info_tab)
        info_layout.addWidget(QLabel("Font Information:"))
        self.font_info_text = QTextEdit()
        self.font_info_text.setReadOnly(True)
        info_layout.addWidget(self.font_info_text)
        tab.addTab(info_tab, "Font Info")

        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        log_layout.addWidget(QLabel("Log:"))
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        tab.addTab(log_tab, "Log")
        return tab

    def check_fontforge(self):
        if self.executor.fontforge_path:
            self.status_bar.showMessage(f"FontForge: {self.executor.fontforge_path}")
            self.log_text.append(f"✓ FontForge found: {self.executor.fontforge_path}")
            self.ff_path_edit.setText(self.executor.fontforge_path)
        else:
            self.status_bar.showMessage("FontForge not found")
            self.log_text.append("✗ FontForge not found. Install FontForge with scripting support.")
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle("FontForge Not Found")
            msg.setText("FontForge executable was not found.")
            msg.setInformativeText(
                "Install FontForge and ensure scripting support is enabled.\n"
                "See: https://fontforge.org/en-US/downloads/"
            )
            msg.exec()

    # ---- UI actions ----
    def browse_fontforge(self):
        fp, _ = QFileDialog.getOpenFileName(self, "Select FontForge Executable", "", "Executables (*.exe);;All Files (*)")
        if fp:
            self.executor.fontforge_path = fp
            self.ff_path_edit.setText(fp)
            self.log_text.append(f"FontForge set to: {fp}")
            self.update_ui_state()

    def add_font_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Fonts", "", "Fonts (*.ttf *.otf *.woff *.woff2 *.eot *.svg *.ufo *.sfd);;All Files (*)")
        if files:
            new_paths = self._add_files([Path(f) for f in files])
            if new_paths:
                self._start_info_worker(new_paths)

    def add_font_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Font Folder")
        if folder:
            p = Path(folder)
            candidates = [f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in {'.ttf', '.otf', '.woff', '.woff2', '.eot', '.svg', '.ufo', '.sfd'}]
            new_paths = self._add_files(candidates)
            if new_paths:
                self._start_info_worker(new_paths)

    def _add_files(self, paths: List[Path]) -> List[Path]:
        new = []
        for p in paths:
            if not p.exists() or not p.is_file():
                self.log_text.append(f"✗ Invalid file: {p}")
                continue
            if p not in self.font_files:
                self.font_files.append(p)
                item = QListWidgetItem(f"{p.name} (Fetching...)")
                item.setData(Qt.ItemDataRole.UserRole, str(p))
                self.file_list.addItem(item)
                new.append(p)
            else:
                self.log_text.append(f"Skipped duplicate: {p.name}")
        if new:
            self.log_text.append(f"Added {len(new)} font file(s)")
            if not self.output_directory:
                self.output_directory = new[0].parent
                self.output_dir_label.setText(str(self.output_directory))
        self.update_ui_state()
        return new

    def _start_info_worker(self, paths: List[Path]):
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
        self.font_infos[path_str] = info
        self.update_file_display()
        self.log_text.append(f"{'✓' if info else '✗'} Metadata for {Path(path_str).name}")

    def on_all_fetched(self):
        self.status_bar.showMessage("Metadata fetched")
        self.log_text.append("Metadata fetching completed")
        self.update_ui_state()

    def update_file_display(self):
        replace_mode = self.replace_original_cb.isChecked()
        target_format = self.format_combo.currentData()
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            path_str = item.data(Qt.ItemDataRole.UserRole)
            path = Path(path_str)
            info = self.font_infos.get(path_str)
            if info:
                new_name = f"{path.stem}.{target_format.value}"
                item.setText(f"{path.name} -> {new_name} ({'replace' if replace_mode else 'copy'})")
            else:
                item.setText(f"{path.name} (Fetching...)")

    def update_font_info(self):
        selected = self.file_list.selectedItems()
        if not selected:
            self.font_info_text.clear()
            return
        path_str = selected[0].data(Qt.ItemDataRole.UserRole)
        info = self.font_infos.get(path_str)
        if info:
            lines = []
            for k, v in info.items():
                lines.append(f"{k.capitalize().replace('_',' ')}: {v}")
            self.font_info_text.setText("\n".join(lines))
        else:
            self.font_info_text.setText("No metadata available")

    def on_replace_original_changed(self):
        replace_mode = self.replace_original_cb.isChecked()
        self.output_dir_btn.setEnabled(not replace_mode)
        self.output_dir_label.setText("Not needed (replacing original files)" if replace_mode else str(self.output_directory or "Not selected"))
        self.update_ui_state()
        self.update_file_display()

    def select_output_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if directory:
            self.output_directory = Path(directory)
            self.output_dir_label.setText(str(self.output_directory))
            self.log_text.append(f"Output directory: {self.output_directory}")
            self.update_ui_state()

    def update_ui_state(self):
        has_files = bool(self.font_files)
        has_fontforge = bool(self.executor.fontforge_path)
        replace_mode = self.replace_original_cb.isChecked()
        has_output_dir = replace_mode or (self.output_directory is not None)
        self.convert_btn.setEnabled(has_files and has_fontforge and has_output_dir)
        if not has_fontforge:
            self.status_bar.showMessage("FontForge not found")
        elif not has_files:
            self.status_bar.showMessage("No files selected")
        else:
            self.status_bar.showMessage(f"{len(self.font_files)} font(s) selected ({'replace' if replace_mode else 'copy'} mode)")

    def start_conversion(self):
        if not self.font_files or not self.executor.fontforge_path:
            QMessageBox.warning(self, "Error", "Please select font files and ensure FontForge is installed.")
            return
        replace_mode = self.replace_original_cb.isChecked()
        if not replace_mode and not self.output_directory:
            QMessageBox.warning(self, "Error", "Select an output directory or enable 'Replace original files'.")
            return

        jobs: List[ConversionJob] = []
        target_format = self.format_combo.currentData()
        for p in self.font_files:
            info = self.font_infos.get(str(p))
            if not info:
                self.log_text.append(f"✗ Skipping {p.name}: No metadata")
                continue
            if replace_mode:
                out = p.parent / f"{p.stem}.{target_format.value}"
            else:
                out = self.output_directory / f"{p.stem}.{target_format.value}"
            jobs.append(ConversionJob(p, out, target_format, replace_mode))

        if not jobs:
            QMessageBox.warning(self, "Error", "No valid files to convert.")
            return

        if replace_mode:
            reply = QMessageBox.question(
                self, "Confirm",
                f"Replace {len(jobs)} original files? This cannot be undone.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.log_text.append("Cancelled by user")
                return

        if self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.conversion_worker.wait(2000)

        self.conversion_worker = ConversionWorker(jobs, self.overwrite_cb.isChecked())
        self.conversion_worker.progress_updated.connect(self.progress_bar.setValue)
        self.conversion_worker.job_completed.connect(self.job_completed)
        self.conversion_worker.all_completed.connect(self.conversion_completed)
        self.conversion_worker.error_occurred.connect(self.log_text.append)
        self.conversion_worker.start()

        self.convert_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.log_text.append(f"Starting {'replace' if replace_mode else 'copy'} for {len(jobs)} files...")

    def cancel_operation(self):
        if self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.conversion_worker.wait(2000)
            self.log_text.append("Conversion cancelled")
        elif self.info_worker and self.info_worker.isRunning():
            self.info_worker.cancel()
            self.info_worker.wait(2000)
            self.log_text.append("Metadata fetch cancelled")
        self.convert_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.update_ui_state()

    def job_completed(self, filepath: str, success: bool, message: str):
        self.log_text.append(f"{'✓' if success else '✗'} {Path(filepath).name}: {message}")

    def conversion_completed(self):
        mode = "replace" if self.replace_original_cb.isChecked() else "copy"
        self.log_text.append(f"All {mode} operations completed")
        self.convert_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.status_bar.showMessage(f"{mode.capitalize()} completed")
        QMessageBox.information(self, "Done", f"All font {mode} operations completed!")

    def closeEvent(self, event):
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
    app.setApplicationName("Font Converter")
    w = FontConverterGUI()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
