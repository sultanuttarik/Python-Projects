# Release Checklist

Use this checklist before calling the repository production-ready for a release.

## Code and Validation

- confirm all affected `.pyw` files compile with `python -m py_compile`
- manually test the main flows of each changed tool
- verify cancel behavior for long-running operations
- verify overwrite-confirmation paths
- verify output files are created correctly

## Dependency Validation

- verify Python packages install from `requirements.txt`
- verify FontForge-dependent tools when FontForge is installed
- verify OCR behavior in `PDF_to_Word_Converter_Advanced.pyw` when Tesseract is installed
- verify non-OCR behavior still works without Tesseract

## Documentation

- update [README.md](/D:/Md%20Sultanuttarik/OneDrive/Python/README.md) if behavior changed
- update [docs/TOOLS.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/TOOLS.md) if tool behavior changed
- update [docs/DEPENDENCIES.md](/D:/Md%20Sultanuttarik/OneDrive/Python/docs/DEPENDENCIES.md) if requirements changed
- update [CHANGELOG.md](/D:/Md%20Sultanuttarik/OneDrive/Python/CHANGELOG.md)

## Repository Hygiene

- check `.github/workflows/ci.yml`
- remove placeholder URLs or placeholder maintainer text
- review `.gitignore`
- review issue and PR templates