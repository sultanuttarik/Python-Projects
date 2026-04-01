# Changelog

All notable changes to this project should be documented in this file.

The format is based on Keep a Changelog, and this project follows semantic versioning informally for now.

## [Unreleased]

### Added

- repository documentation and dependency guide
- GitHub workflow and issue / PR templates
- production-readiness repo metadata files

### Changed

- improved cancellation behavior in long-running tools
- added overwrite protection to more output-generating tools
- improved rename/replace safety in file and font tools
- aligned repository docs with actual `.pyw` behavior

### Fixed

- font converter replace-mode temporary output handling
- PDF merger selection-order race during async metadata loading
- file renamer row tracking for duplicate filenames across folders
- PDF-to-Word OCR availability logic