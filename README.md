# Python Desktop Utility Tools

A Windows-first collection of standalone PyQt6 desktop utilities for working with files, fonts, images, and PDFs.

This repository currently contains individual `.pyw` applications rather than a packaged Python module. Each tool can be launched on its own.

## Included Applications

### File and font tools

- `File_Renamer_Pro.pyw`
  Batch rename files using placeholders such as file type, timestamp, original name, extension, and index.
- `Font_Converter_Windows.pyw`
  Convert fonts between supported formats with FontForge.
- `Font_Renamer_Windows.pyw`
  Rename font files based on extracted metadata such as family name, font name, weight, and version.

### PDF and image tools

- `Image_To_PDF_Converter_Windows.pyw`
  Combine multiple images into a single PDF, with ordering controls and color mode selection.
- `PDF_Converter_Windows.pyw`
  Export PDF pages as images with format, DPI, prefix, and page-range controls.
- `PDF_Merger_Windows.pyw`
  Merge multiple PDFs, reorder them, optionally add bookmarks, and optimize output size.
- `PDF_to_Word_Converter_Advanced.pyw`
  Convert PDFs to editable `.docx` files using `pdf2docx`, with OCR fallback through Tesseract for scanned pages.

## Main Features

- PyQt6 desktop interfaces for all tools
- threaded processing to keep the UI responsive
- progress bars and log panels
- overwrite protection in output-generating tools
- improved cancellation behavior in long-running jobs
- safer replace flows in rename/convert tools

## Platform and Runtime

- Primary target: Windows
- Recommended Python: 3.11+
- Launch method: `pythonw` or double-click `.pyw` files when Python is associated correctly

Some scripts include light cross-platform logic, but the repository is still designed mainly around Windows usage and Windows-installed external tools.

## Python Dependencies

Install the Python packages with:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Current Python dependencies are listed in [requirements.txt](/D:/Md%20Sultanuttarik/OneDrive/Python/requirements.txt):

- `PyQt6`
- `Pillow`
- `PyMuPDF`
- `pdf2docx`
- `python-docx`
- `pytesseract`

A dedicated setup and dependency reference is available in [docs/DEPENDENCIES.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/DEPENDENCIES.md).

## External Requirements

Some tools require software outside `pip`.

### FontForge

Required for:

- `Font_Converter_Windows.pyw`
- `Font_Renamer_Windows.pyw`

Install FontForge and ensure the executable is available in `PATH`, or select it from inside the app.

### Tesseract OCR

Required only when OCR is needed in:

- `PDF_to_Word_Converter_Advanced.pyw`

If Tesseract is not installed, text-based conversion can still work for normal text PDFs, but OCR fallback for scanned pages will not be available.

## Quick Start

Run any tool directly, for example:

```powershell
pythonw .\PDF_Merger_Windows.pyw
```

Or:

```powershell
pythonw .\File_Renamer_Pro.pyw
pythonw .\Font_Converter_Windows.pyw
pythonw .\Font_Renamer_Windows.pyw
pythonw .\Image_To_PDF_Converter_Windows.pyw
pythonw .\PDF_Converter_Windows.pyw
pythonw .\PDF_Merger_Windows.pyw
pythonw .\PDF_to_Word_Converter_Advanced.pyw
```

## Tool Reference

A more detailed per-tool reference is available in [docs/TOOLS.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/TOOLS.md).

## Project Docs

- [docs/DEPENDENCIES.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/DEPENDENCIES.md)
- [docs/TOOLS.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/TOOLS.md)
- [CONTRIBUTING.md](/D:/Md%20Sultanuttarik/OneDrive/Python/CONTRIBUTING.md)
- [SECURITY.md](/D:/Md%20Sultanuttarik/OneDrive/Python/SECURITY.md)
- [CHANGELOG.md](/D:/Md%20Sultanuttarik/OneDrive/Python/CHANGELOG.md)
- [docs/RELEASE_CHECKLIST.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/RELEASE_CHECKLIST.md)

## Repository Notes

- This is currently a script collection, not an installable package.
- The apps are GUI-focused and do not yet include automated tests.
- Some tool docstrings mention older dependency assumptions; repository docs are intended to reflect the current code more accurately.

## Suggested Next Improvements

- add screenshots for each GUI tool
- introduce shared helper modules for repeated UI and file-handling logic
- add runtime validation and release packaging from a machine with Python available

## License

This repository is licensed under the MIT License. See [LICENSE](/D:/Md%20Sultanuttarik/OneDrive/Python/LICENSE).
