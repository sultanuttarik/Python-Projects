# Dependency Guide

This repository contains standalone `.pyw` desktop tools. Some depend only on Python packages, while others also require external desktop software.

## Dependency Summary

### Python packages

Install all Python packages with:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

Current packages in [requirements.txt](/D:/Md%20Sultanuttarik/OneDrive/Python/requirements.txt):

- `PyQt6`
- `Pillow`
- `PyMuPDF`
- `pdf2docx`
- `python-docx`
- `pytesseract`

### External tools

These are not installed by `pip`.

- FontForge
  Required for font conversion and font metadata tools.
- Tesseract OCR
  Required only for OCR features in the PDF to Word converter.

## Tool-by-Tool Requirements

## `File_Renamer_Pro.pyw`

Needs:

- `PyQt6`

No external software required.

## `Font_Converter_Windows.pyw`

Needs:

- `PyQt6`

External software:

- FontForge

## `Font_Renamer_Windows.pyw`

Needs:

- `PyQt6`

External software:

- FontForge

## `Image_To_PDF_Converter_Windows.pyw`

Needs:

- `PyQt6`
- `Pillow`

No external software required.

## `PDF_Converter_Windows.pyw`

Needs:

- `PyQt6`
- `PyMuPDF`

No external software required.

## `PDF_Merger_Windows.pyw`

Needs:

- `PyQt6`
- `PyMuPDF`

No external software required.

## `PDF_to_Word_Converter_Advanced.pyw`

Needs:

- `PyQt6`
- `PyMuPDF`
- `pdf2docx`
- `python-docx`

Optional Python package already included in `requirements.txt`:

- `pytesseract`

External software for OCR mode:

- Tesseract OCR

Notes:

- text-based conversion can work without Tesseract
- OCR fallback for scanned pages requires Tesseract to be installed and available in `PATH`

## Windows Installation Notes

## Python

Recommended:

- Python 3.11 or newer

Useful checks:

```powershell
python --version
pythonw --version
```

If `python` is not available in your shell, make sure Python is installed and added to `PATH`.

## FontForge

Used by:

- `Font_Converter_Windows.pyw`
- `Font_Renamer_Windows.pyw`

After installing FontForge, verify it with:

```powershell
fontforge -version
```

If that does not work, the apps can still let you browse to the executable manually.

## Tesseract OCR

Used by:

- OCR mode in `PDF_to_Word_Converter_Advanced.pyw`

After installing Tesseract, verify it with:

```powershell
tesseract --version
```

You can also check available OCR languages:

```powershell
tesseract --list-langs
```

## Quick Verification

After installing dependencies, these are the main checks:

```powershell
python -m pip show PyQt6 Pillow PyMuPDF pdf2docx python-docx pytesseract
fontforge -version
tesseract --version
```

Not every command above must succeed for every tool:

- if you do not use the font tools, FontForge is not required
- if you do not use OCR in the PDF to Word tool, Tesseract is not required

## Troubleshooting

## `python` or `pythonw` not found

- reinstall Python
- enable the option to add Python to `PATH`
- reopen PowerShell after installation

## Font tools do not detect FontForge

- make sure FontForge is installed
- make sure `fontforge.exe` is in `PATH`
- use the in-app Browse button to select the executable manually

## OCR mode does not work

- make sure `pytesseract` is installed
- make sure Tesseract is installed separately
- make sure `tesseract.exe` is available in `PATH`
- make sure the selected OCR language is actually installed

## Related Files

- [README.md](/D:/Md%20Sultanuttarik/OneDrive/Python/README.md)
- [requirements.txt](/D:/Md%20Sultanuttarik/OneDrive/Python/requirements.txt)
- [docs/TOOLS.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/TOOLS.md)