#!/usr/bin/env python3
"""
PDF → Word (.docx) Converter – Advanced

Features
- PyQt6 GUI (similar layout to your PDF→Image tool)
- Threaded workers for responsiveness
- Convert text-based PDFs to editable .docx via pdf2docx
- OCR fallback for scanned PDFs via pdf2image + pytesseract + python-docx
- Per-page detection: prefers real text; OCR only when a page has no extractable text
- Page range selection, progress bar, detailed log
- Auto prefix, open-output-folder option, robust error handling

Dependencies (install before running)
    pip install PyQt6 pdf2docx python-docx PyMuPDF pdf2image pytesseract pillow

For OCR you must also install Tesseract engine on your OS and ensure the executable is in PATH.
Windows: https://github.com/UB-Mannheim/tesseract/wiki
Linux:   sudo apt-get install tesseract-ocr
macOS:   brew install tesseract

Optional languages: install the language packs for Tesseract (e.g., ben, hin, fra) and select in the app.

Note: Output is .docx (modern editable Word). Legacy .doc is not supported by these libraries.
"""

import sys
import logging
from pathlib import Path
from typing import Optional, Tuple
from dataclasses import dataclass
from enum import Enum

# PyQt6
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFileDialog, QTextEdit, QProgressBar,
    QComboBox, QGroupBox, QCheckBox, QMessageBox, QStatusBar,
    QLineEdit, QSpinBox, QTabWidget
)
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QFont

# PDF/text libs
import fitz  # PyMuPDF
from pdf2docx import Converter as PDF2DocxConverter
from docx import Document
from docx.shared import Pt

# OCR libs
from PIL import Image
try:
    import pytesseract
    OCR_AVAILABLE = True
except Exception:
    OCR_AVAILABLE = False


class ConvertMode(Enum):
    AUTO = "Auto (text first, OCR fallback)"
    TEXT_ONLY = "Text only (pdf2docx)"
    OCR_ONLY = "OCR only (images→text)"


@dataclass
class Job:
    pdf_path: Path
    output_docx: Path
    page_range: Optional[Tuple[int, int]]  # 1-based inclusive
    mode: ConvertMode
    ocr_lang: str
    dpi: int  # for OCR rasterization


@dataclass
class PDFInfo:
    path: Path
    pages: int
    title: str
    author: str


class PDFHelper:
    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def get_info(self, pdf_path: Path) -> Optional[PDFInfo]:
        try:
            doc = fitz.open(str(pdf_path))
            meta = doc.metadata or {}
            info = PDFInfo(
                path=pdf_path,
                pages=len(doc),
                title=meta.get("title") or pdf_path.stem,
                author=meta.get("author") or "Unknown",
            )
            doc.close()
            return info
        except Exception as e:
            self.logger.error(f"Failed to read PDF info: {e}")
            return None

    def page_has_text(self, doc: fitz.Document, idx0: int) -> bool:
        try:
            page = doc[idx0]
            text = page.get_text("text").strip()
            return len(text) > 0
        except Exception as e:
            self.logger.warning(f"text detection failed on page {idx0+1}: {e}")
            return False


class InfoWorker(QThread):
    info_ready = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, pdf_path: Path):
        super().__init__()
        self.pdf_path = pdf_path
        self.helper = PDFHelper()

    def run(self):
        info = self.helper.get_info(self.pdf_path)
        if info:
            self.info_ready.emit(info)
        else:
            self.error.emit("Unable to read PDF info")


class ConvertWorker(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(str)
    finished_err = pyqtSignal(str)

    def __init__(self, job: Job):
        super().__init__()
        self.job = job
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def _emit(self, p: int, m: str):
        if not self._cancel:
            self.progress.emit(max(0, min(100, p)), m)

    def run(self):
        try:
            if self.job.mode == ConvertMode.TEXT_ONLY:
                self._convert_text_only()
            elif self.job.mode == ConvertMode.OCR_ONLY:
                self._convert_ocr_only()
            else:
                self._convert_auto()
            if not self._cancel:
                self.finished_ok.emit(str(self.job.output_docx))
        except Exception as e:
            if not self._cancel:
                self.finished_err.emit(str(e))

    # --- conversion paths ---
    def _convert_text_only(self):
        self._emit(1, "Initializing text conversion")
        self._pdf2docx_convert(self.job.page_range)
        self._emit(100, "Done")

    def _convert_ocr_only(self):
        if not OCR_AVAILABLE:
            raise RuntimeError("OCR stack not available. Install pdf2image and pytesseract.")
        self._emit(1, "Rasterizing pages for OCR")
        self._ocr_pages_to_docx(self.job.page_range)
        self._emit(100, "Done")

    def _convert_auto(self):
        # First attempt text extraction per page; OCR pages that have no text
        if not OCR_AVAILABLE:
            # Fallback gracefully: full pdf2docx if OCR stack missing
            self._emit(1, "OCR not available; using text conversion for all pages")
            self._pdf2docx_convert(self.job.page_range)
            return
        pdf = fitz.open(str(self.job.pdf_path))
        total = len(pdf)
        start0, end0 = self._range0(pdf, self.job.page_range)
        # temp docx built page-by-page
        docx = Document()
        docx.styles['Normal'].font.size = Pt(11)
        pages = list(range(start0, end0))
        for i, pidx in enumerate(pages, start=1):
            if self._cancel:
                pdf.close()
                return
            has_text = False
            try:
                has_text = PDFHelper().page_has_text(pdf, pidx)
            except Exception:
                has_text = False
            self._emit(int((i-1)/len(pages)*100), f"Processing page {pidx+1}")
            if has_text:
                page = pdf[pidx]
                txt = page.get_text("text")
                if txt.strip():
                    docx.add_paragraph(txt)
                else:
                    img = self._page_to_image(pdf, pidx, self.job.dpi)
                    text = pytesseract.image_to_string(img, lang=self.job.ocr_lang or 'eng')
                    docx.add_paragraph(text)
            else:
                img = self._page_to_image(pdf, pidx, self.job.dpi)
                text = pytesseract.image_to_string(img, lang=self.job.ocr_lang or 'eng')
                docx.add_paragraph(text)
            if i < len(pages):
                docx.add_page_break()
        pdf.close()
        docx.save(str(self.job.output_docx))
        self._emit(99, "Finalizing document")

    # --- helpers ---
    def _pdf2docx_convert(self, page_range: Optional[Tuple[int, int]]):
        cv = PDF2DocxConverter(str(self.job.pdf_path))
        try:
            start, end = None, None
            if page_range:
                start, end = page_range[0]-1, page_range[1]  # pdf2docx uses 0-based start, end-exclusive
            self._emit(5, "Converting with pdf2docx")
            cv.convert(str(self.job.output_docx), start=start, end=end)
        finally:
            cv.close()

    def _range0(self, pdf: fitz.Document, page_range: Optional[Tuple[int, int]]):
        n = len(pdf)
        if not page_range:
            return 0, n
        s = max(1, page_range[0]) - 1
        e = min(n, page_range[1])
        if e < s:
            s, e = e, s
        return s, e

    def _page_to_image(self, pdf: fitz.Document, idx0: int, dpi: int) -> Image.Image:
        page = pdf[idx0]
        zoom = dpi/72.0
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        return img

    def _ocr_pages_to_docx(self, page_range: Optional[Tuple[int, int]]):
        # Directly rasterize with PyMuPDF to avoid external poppler dependency
        pdf = fitz.open(str(self.job.pdf_path))
        docx = Document()
        docx.styles['Normal'].font.size = Pt(11)
        s0, e0 = self._range0(pdf, page_range)
        pages = list(range(s0, e0))
        for i, pidx in enumerate(pages, start=1):
            if self._cancel:
                pdf.close()
                return
            self._emit(int((i-1)/len(pages)*100), f"OCR page {pidx+1}")
            img = self._page_to_image(pdf, pidx, self.job.dpi)
            text = pytesseract.image_to_string(img, lang=self.job.ocr_lang or 'eng')
            docx.add_paragraph(text)
            if i < len(pages):
                docx.add_page_break()
        pdf.close()
        docx.save(str(self.job.output_docx))


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.pdf_path: Optional[Path] = None
        self.output_dir: Optional[Path] = None
        self.pdf_info: Optional[PDFInfo] = None
        self.worker: Optional[ConvertWorker] = None

        self._setup_logging()
        self._init_ui()

    def _setup_logging(self):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
        self.logger = logging.getLogger("PDF2Word")

    def _init_ui(self):
        self.setWindowTitle("PDF → Word (.docx) Converter – Advanced")
        self.resize(1000, 720)
        central = QWidget(); self.setCentralWidget(central)
        root = QVBoxLayout(central)

        tabs = QTabWidget()
        root.addWidget(tabs)

        # --- Main tab ---
        main = QWidget(); tabs.addTab(main, "Convert")
        main_l = QHBoxLayout(main)

        left = QVBoxLayout(); right = QVBoxLayout()
        main_l.addLayout(left, 2)
        main_l.addLayout(right, 3)

        # File group
        g_file = QGroupBox("PDF File")
        lf = QVBoxLayout(g_file)
        hb = QHBoxLayout()
        self.btn_select = QPushButton("Select PDF")
        self.btn_select.clicked.connect(self._select_pdf)
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self._clear_pdf)
        self.btn_clear.setEnabled(False)
        hb.addWidget(self.btn_select); hb.addWidget(self.btn_clear)
        lf.addLayout(hb)
        self.lbl_pdf = QLabel("No PDF selected")
        self.lbl_pdf.setWordWrap(True)
        lf.addWidget(self.lbl_pdf)
        left.addWidget(g_file)

        # Output group
        g_out = QGroupBox("Output")
        lo = QVBoxLayout(g_out)
        hb2 = QHBoxLayout(); hb2.addWidget(QLabel("Output Folder:"))
        self.btn_out = QPushButton("Select")
        self.btn_out.clicked.connect(self._select_out)
        hb2.addWidget(self.btn_out); lo.addLayout(hb2)
        self.lbl_out = QLabel("Not selected"); self.lbl_out.setWordWrap(True)
        lo.addWidget(self.lbl_out)

        hb3 = QHBoxLayout(); hb3.addWidget(QLabel("Filename (no extension):"))
        self.edit_name = QLineEdit("output")
        hb3.addWidget(self.edit_name); lo.addLayout(hb3)
        left.addWidget(g_out)

        # Range group
        g_range = QGroupBox("Page Range")
        lr = QHBoxLayout(g_range)
        lr.addWidget(QLabel("From"))
        self.spin_from = QSpinBox(); self.spin_from.setMinimum(1); self.spin_from.setValue(1)
        lr.addWidget(self.spin_from)
        lr.addWidget(QLabel("To"))
        self.spin_to = QSpinBox(); self.spin_to.setMinimum(1); self.spin_to.setValue(1)
        lr.addWidget(self.spin_to)
        left.addWidget(g_range)

        # Options group
        g_opt = QGroupBox("Options")
        lo2 = QVBoxLayout(g_opt)
        self.cmb_mode = QComboBox();
        for m in ConvertMode:
            self.cmb_mode.addItem(m.value, m)
        lo2.addWidget(QLabel("Mode")); lo2.addWidget(self.cmb_mode)

        hb_dpi = QHBoxLayout(); hb_dpi.addWidget(QLabel("OCR DPI"))
        self.spin_dpi = QSpinBox(); self.spin_dpi.setRange(100, 600); self.spin_dpi.setValue(300)
        hb_dpi.addWidget(self.spin_dpi); lo2.addLayout(hb_dpi)

        hb_lang = QHBoxLayout(); hb_lang.addWidget(QLabel("OCR language code"))
        self.cmb_lang = QComboBox()
        # Common languages; user can type custom too
        langs = ["eng", "ben", "hin", "ara", "fra", "deu", "spa"]
        self.cmb_lang.setEditable(True)
        self.cmb_lang.addItems(langs)
        hb_lang.addWidget(self.cmb_lang); lo2.addLayout(hb_lang)

        self.cb_open = QCheckBox("Open output folder when done"); self.cb_open.setChecked(True)
        lo2.addWidget(self.cb_open)
        left.addWidget(g_opt)

        # Actions
        self.btn_convert = QPushButton("Convert to .docx")
        self.btn_convert.setFont(QFont("Arial", 10, QFont.Weight.Bold))
        self.btn_convert.clicked.connect(self._start_convert)
        self.btn_convert.setEnabled(False)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self._cancel)
        self.btn_cancel.setEnabled(False)
        left.addWidget(self.btn_convert)
        left.addWidget(self.btn_cancel)
        left.addStretch()

        # Right panel: info + log
        g_info = QGroupBox("PDF Info")
        ri = QVBoxLayout(g_info)
        self.txt_info = QTextEdit(); self.txt_info.setReadOnly(True)
        ri.addWidget(self.txt_info)
        right.addWidget(g_info)

        g_log = QGroupBox("Log")
        rl = QVBoxLayout(g_log)
        self.txt_log = QTextEdit(); self.txt_log.setReadOnly(True)
        rl.addWidget(self.txt_log)
        right.addWidget(g_log)

        # Status
        self.status = QStatusBar(); self.setStatusBar(self.status)
        self.pbar = QProgressBar(); self.pbar.setVisible(False)
        self.status.addPermanentWidget(self.pbar)
        self.status.showMessage("Select a PDF to begin")

        # About tab
        about = QWidget(); tabs.addTab(about, "About")
        ab = QVBoxLayout(about)
        ab.addWidget(QLabel("This tool converts PDF to editable Word (.docx).\n"
                             "Auto mode uses text extraction per page and OCR fallback.\n"
                             "For best OCR results, install Tesseract language packs and choose the correct code."))
        ab.addStretch()

    # --- UI handlers ---
    def _select_pdf(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select PDF", "", "PDF Files (*.pdf)")
        if not path:
            return
        self.pdf_path = Path(path)
        self.lbl_pdf.setText(f"Selected: {self.pdf_path.name}")
        self.btn_clear.setEnabled(True)
        if not self.output_dir:
            self.output_dir = self.pdf_path.parent
            self.lbl_out.setText(str(self.output_dir))
            self.edit_name.setText(self._autoname(self.pdf_path.stem))
        self._fetch_info()
        self._update_state()

    def _clear_pdf(self):
        self.pdf_path = None
        self.pdf_info = None
        self.lbl_pdf.setText("No PDF selected")
        self.txt_info.clear()
        self.btn_clear.setEnabled(False)
        self._update_state()

    def _select_out(self):
        d = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if d:
            self.output_dir = Path(d)
            self.lbl_out.setText(str(self.output_dir))
            self._update_state()

    def _fetch_info(self):
        if not self.pdf_path:
            return
        self.status.showMessage("Reading PDF info…")
        self.info_w = InfoWorker(self.pdf_path)
        self.info_w.info_ready.connect(self._on_info)
        self.info_w.error.connect(self._on_info_err)
        self.info_w.start()

    def _on_info(self, info: PDFInfo):
        self.pdf_info = info
        self.spin_from.setMaximum(info.pages)
        self.spin_to.setMaximum(info.pages)
        self.spin_from.setValue(1)
        self.spin_to.setValue(info.pages)
        self.txt_info.setText(
            f"File: {info.path.name}\nTitle: {info.title}\nAuthor: {info.author}\nPages: {info.pages}"
        )
        self.status.showMessage("PDF loaded")
        self.txt_log.append("✓ PDF info loaded")
        self._update_state()

    def _on_info_err(self, msg: str):
        self.txt_log.append(f"✗ {msg}")
        self.status.showMessage("Failed to read PDF info")

    def _start_convert(self):
        if not (self.pdf_path and self.output_dir and self.pdf_info):
            QMessageBox.warning(self, "Error", "Select a PDF and output folder first")
            return
        name = self.edit_name.text().strip() or self._autoname(self.pdf_path.stem)
        out = self.output_dir / f"{name}.docx"
        if out.exists():
            reply = QMessageBox.question(
                self,
                "File Exists",
                f"The file {out.name} already exists.\n\nOverwrite it?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.txt_log.append("Cancelled by user")
                return
        rng = (self.spin_from.value(), self.spin_to.value())
        if rng[0] > rng[1]:
            QMessageBox.warning(self, "Error", "From-page cannot be greater than To-page")
            return
        mode = self.cmb_mode.currentData()
        ocr_lang = self.cmb_lang.currentText().strip() or "eng"
        dpi = self.spin_dpi.value()
        job = Job(self.pdf_path, out, rng, mode, ocr_lang, dpi)

        self.worker = ConvertWorker(job)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.finished_err.connect(self._on_err)
        self.worker.start()
        self.btn_convert.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.pbar.setVisible(True); self.pbar.setValue(0)
        self.txt_log.append(f"Starting: {mode.value}, pages {rng[0]}-{rng[1]}")

    def _cancel(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(2000)
            self.txt_log.append("Conversion cancelled")
        self.btn_convert.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.pbar.setVisible(False)
        self.status.showMessage("Cancelled")

    def _on_progress(self, p: int, msg: str):
        self.pbar.setValue(p)
        self.status.showMessage(msg)

    def _on_done(self, out_path: str):
        self.btn_convert.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.pbar.setVisible(False)
        self.status.showMessage("Done")
        self.txt_log.append(f"✓ Saved: {out_path}")
        QMessageBox.information(self, "Success", f"Saved to:\n{out_path}")
        if self.cb_open.isChecked():
            self._open_folder(Path(out_path).parent)

    def _on_err(self, msg: str):
        self.btn_convert.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.pbar.setVisible(False)
        self.status.showMessage("Failed")
        self.txt_log.append(f"✗ Error: {msg}")
        QMessageBox.critical(self, "Error", msg)

    def _open_folder(self, folder: Path):
        try:
            if sys.platform.startswith('win'):
                os.startfile(str(folder))
            elif sys.platform == 'darwin':
                import subprocess; subprocess.run(["open", str(folder)])
            else:
                import subprocess; subprocess.run(["xdg-open", str(folder)])
        except Exception as e:
            self.txt_log.append(f"Could not open folder: {e}")

    def _update_state(self):
        ready = self.pdf_path is not None and self.output_dir is not None and self.pdf_info is not None
        self.btn_convert.setEnabled(ready)

    def _autoname(self, stem: str) -> str:
        # Simple cleanup similar to your other app
        import re
        name = stem.lower()
        name = re.sub(r"[\s\-_]+", "_", name).strip("_")
        if len(name) > 30:
            name = name[:30]
        return name or "output"


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PDF → Word Converter – Advanced")
    w = App(); w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
