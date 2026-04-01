# Contributing Guide

Thanks for contributing to this repository.

## Project Shape

This repository currently contains standalone `.pyw` desktop tools rather than a shared package. When making changes:

- keep fixes focused
- avoid unrelated refactors
- preserve current GUI behavior unless the change intentionally updates it
- document any dependency changes

## Local Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

See [docs/DEPENDENCIES.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/DEPENDENCIES.md) for external requirements like FontForge and Tesseract.

## Validation

At minimum, validate the affected scripts:

```powershell
python -m py_compile .\File_Renamer_Pro.pyw
python -m py_compile .\Font_Converter_Windows.pyw
python -m py_compile .\Font_Renamer_Windows.pyw
python -m py_compile .\Image_To_PDF_Converter_Windows.pyw
python -m py_compile .\PDF_Converter_Windows.pyw
python -m py_compile .\PDF_Merger_Windows.pyw
python -m py_compile .\PDF_to_Word_Converter_Advanced.pyw
```

If your change affects runtime behavior, test the actual GUI flow involved.

Examples:

- rename flow for file/font tools
- cancel flow for long-running conversion jobs
- overwrite confirmation paths
- FontForge detection for font tools
- OCR and non-OCR paths for PDF-to-Word

## Pull Requests

- keep PRs focused and reviewable
- update docs when behavior changes
- mention any external software requirements in the PR description
- include screenshots when the UI changes

## Coding Notes

- prefer ASCII unless the file already uses non-ASCII characters intentionally
- keep PyQt worker logic cancel-aware
- avoid destructive file handling when a safer replace/backup flow is possible
- prefer consistency with the existing script style unless improving a clear problem