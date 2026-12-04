# Changelog

All notable changes to BZTSplit are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## [2.0.0] - 2026-12-04

First release of BZTSplit, based on OpenHJSplit 1.0 by marcomg.

### Added
- `--force` to overwrite existing output, `--verify` for a SHA-256 check of the result,
  `--quiet`, and `--no-space-check`.
- Free disk space check before splitting or joining.
- Windows long path check with clear instructions, and `--enable-long-paths` to turn the
  Windows setting on.
- Progress bar in interactive terminals.
- Automatic detection of all parts when joining, with a clear error for missing parts.
- Test suite, run on Linux, macOS and Windows with GitHub Actions.
- `bztsplit` command when installed with `pip`.

### Changed
- Renamed from OpenHJSplit to BZTSplit (`bztsplit.py`, `libbztsplit.py`).
- Splitting and joining are much faster (1 MiB buffer instead of 1 KiB).
- Joining writes to a temporary file and renames it when finished, so a failed or
  interrupted join never leaves a damaged file. Splitting removes partial parts on failure.
- Errors go to standard error with proper exit codes (0 success, 1 error, 2 usage error,
  130 interrupted).
- Size units are case-insensitive, and invalid sizes give a clear message.
- Requires Python 3.10 or newer.

### Fixed
- Copy loop counted a full buffer even after a short read.
- Input files were never closed after splitting.
- Joining created an empty output file before checking that the first part existed.
- Joining silently produced a damaged file when a part in the middle was missing.
- Part files were not found on case-insensitive filesystems (Windows, macOS) when the
  name was typed with different capitalization.

[2.0.0]: https://github.com/BearZillaTech/BZTSplit/releases/tag/V2.0.0
