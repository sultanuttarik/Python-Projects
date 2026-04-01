# Security Policy

## Supported Scope

This repository contains local desktop utilities. Security-sensitive changes include:

- file overwrite and rename behavior
- temporary file handling
- external executable invocation
- path handling and output generation

## Reporting a Vulnerability

If you discover a security issue, please avoid opening a public issue with exploit details.

Instead, report it privately to the maintainer with:

- affected script name
- impact summary
- reproduction steps
- suggested mitigation if available

Until a dedicated private reporting channel is published, handle sensitive reports directly with the repository maintainer rather than using public bug issues.

## Response Expectations

Security issues should be reviewed before feature work when they involve:

- unsafe file replacement or deletion
- command execution risks
- path traversal or unintended overwrite behavior
- dependency-related vulnerabilities