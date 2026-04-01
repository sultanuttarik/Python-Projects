# Tool Reference

This document summarizes the current behavior of each `.pyw` tool in the repository.

## `File_Renamer_Pro.pyw`

Purpose:
Batch rename files in place using a filename template.

Current placeholders:

- `{file_type}`
- `{timestamp}`
- `{original_name}`
- `{extension}`
- `{index}`

Current behavior:

- adds files or all files from a selected folder
- previews generated names in a table
- renames in place
- avoids destination collisions during a batch
- tracks per-row status updates correctly by full source path

## `Font_Converter_Windows.pyw`

Purpose:
Convert font files to another format using FontForge.

Supported formats:

- `ttf`
- `otf`
- `woff`
- `woff2`
- `eot`
- `svg`
- `ufo`
- `sfd`

Current behavior:

- auto-detects FontForge from common locations or `PATH`
- reads font metadata before conversion
- supports copy mode or replace-original mode
- supports overwrite control
- uses safer temporary output handling in replace mode

Requires:

- FontForge installed separately

## `Font_Renamer_Windows.pyw`

Purpose:
Rename font files using extracted FontForge metadata.

Current placeholders:

- `{family_name}`
- `{font_name}`
- `{weight}`
- `{version}`
- `{extension}`

Current behavior:

- fetches font metadata with FontForge
- previews renamed output in the file list
- supports copy mode and replace-original mode
- supports replacing spaces with underscores
- uses safer backup-based replace behavior

Requires:

- FontForge installed separately

## `Image_To_PDF_Converter_Windows.pyw`

Purpose:
Merge multiple images into a single PDF.

Current behavior:

- select multiple images
- reorder images with move up / move down
- choose output folder
- choose color mode: `RGB` or grayscale `L`
- choose output filename prefix
- optionally open output folder after completion
- prompts before overwriting an existing PDF

Python libraries used:

- `Pillow`
- `PyQt6`

## `PDF_Converter_Windows.pyw`

Purpose:
Convert PDF pages to image files.

Current behavior:

- select one PDF
- inspect PDF metadata
- choose output directory
- choose image format: `png`, `jpg`, `tiff`, `bmp`
- choose DPI preset or custom DPI
- choose page prefix
- export all pages or a selected page range
- optionally open output folder after completion

Python libraries used:

- `PyMuPDF`
- `PyQt6`

## `PDF_Merger_Windows.pyw`

Purpose:
Merge multiple PDF files into one output file.

Current behavior:

- add multiple PDFs
- keep user-selected order stable even while metadata loads asynchronously
- reorder entries with drag-and-drop and move buttons
- inspect file details and merge summary
- optionally add bookmarks for each source PDF
- optionally optimize output size
- optionally open output folder after completion

Python libraries used:

- `PyMuPDF`
- `PyQt6`

## `PDF_to_Word_Converter_Advanced.pyw`

Purpose:
Convert PDFs to editable `.docx` files.

Current behavior:

- inspect PDF metadata
- choose page range
- choose conversion mode:
  - auto
  - text only
  - OCR only
- choose OCR DPI
- choose OCR language code
- save output as `.docx`
- prompt before overwriting an existing `.docx`

Python libraries used:

- `PyMuPDF`
- `pdf2docx`
- `python-docx`
- `pytesseract`
- `PyQt6`

OCR notes:

- OCR fallback depends on Tesseract being installed and available in `PATH`
- text-only conversion can still work without Tesseract on normal text PDFs

## Repository Scope

These tools are currently standalone scripts. A future cleanup could extract shared helpers for:

- filename sanitizing
- overwrite confirmation dialogs
- worker cancellation patterns
- shared UI/logging setup
