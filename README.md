# BZTSplit

[![CI](https://github.com/BearZillaTech/BZTSplit/actions/workflows/Ci.yml/badge.svg)](https://github.com/BearZillaTech/BZTSplit/actions/workflows/Ci.yml)

A small command-line tool to **split** large files into parts and **join** them back together. It is an open source alternative to HJSplit and is compatible with it: parts are named `file.ext.001`, `file.ext.002`, and so on, so files split by HJSplit can be joined with BZTSplit and the other way around.

BZTSplit is free software, licensed under the GPLv3, and written in Python 3. It has no dependencies beyond the Python standard library.

## Features

- Split a file into parts of a size you choose
- Join parts back into the original file
- Progress bar for large files
- Optional SHA-256 verification of the result
- Safe by default: never overwrites existing files unless you say so, and never leaves a half-written file behind
- Checks for free disk space before starting
- On Windows, detects paths that are too long and explains how to fix it

A graphical interface is planned for the future. For now, BZTSplit is command line only.

## Installation

**Option 1: install with pipx** (recommended for using the command):

```
pipx install bztsplit
```

[pipx](https://pipx.pypa.io/) installs command-line tools in their own isolated space, so they never clash with other Python packages on your system. This is also the way to go on recent Linux and macOS systems where `pip install` into the system Python is refused with an "externally-managed-environment" error. If you don't have pipx yet:

- macOS: `brew install pipx`, then `pipx ensurepath`
- Linux: install the `pipx` package from your distribution (for example `sudo apt install pipx`), then `pipx ensurepath`
- Windows: `python -m pip install --user pipx`, then `python -m pipx ensurepath`

Then open a new terminal window. To update later, run `pipx upgrade bztsplit`.

**Option 2: install with pip:**

```
pip install bztsplit
```

**Option 3: install from a clone of this repository:**

```
pip install .
```

**Option 4: run without installing.** From the project folder:

```
python3 bztsplit.py [options] path
```

On Windows, use `python` instead of `python3`.

The examples below use the installed `bztsplit` command.
## Quick start

Split a file into 5 MiB parts:

```
bztsplit -s -w 5MiB movie.mkv
```

This creates `movie.mkv.001`, `movie.mkv.002`, and so on, in the same folder as the original.

Join the parts back together by naming the **first** part:

```
bztsplit -j movie.mkv.001
```

This recreates `movie.mkv` in the same folder. All the other parts are found automatically.

## Options

| Option | Meaning |
| --- | --- |
| `-s`, `--split` | Split a file. Requires `-w`. |
| `-j`, `--join` | Join parts. Give the first part (the one ending in `.001`). |
| `-w`, `--weight SIZE` | Size of each part when splitting, such as `5MiB` or `700KB`. |
| `-o`, `--output DIR` | Put the result in this folder instead of next to the input. The folder is created if needed. |
| `-f`, `--force` | Overwrite existing output (see below). |
| `--verify` | After the job, compare a SHA-256 checksum of the result with the original data. Slower, but confirms the result is correct. |
| `--no-space-check` | Skip the free disk space check. |
| `-q`, `--quiet` | No progress bar and no messages. |
| `--enable-long-paths` | Windows only. Turns on long path support (needs Administrator rights). |
| `-v`, `--version` | Show the version. |
| `-h`, `--help` | Show help. |

Use exactly one of `-s`, `-j` or `--enable-long-paths` per command.

### Sizes

A size is a number followed by an optional unit. Units are not case sensitive, and a comma or a dot both work as the decimal separator.

| Units | Meaning | Examples |
| --- | --- | --- |
| none, `B` | bytes | `1000000` |
| `K`, `KB`, `M`, `MB`, `G`, `GB`, `T`, `TB` ... | powers of 1000 | `700KB`, `1.5GB` |
| `KiB`, `MiB`, `GiB`, `TiB` ... | powers of 1024 | `5MiB`, `1GiB` |

So `5MB` is 5,000,000 bytes and `5MiB` is 5,242,880 bytes. Pick the one that matches the limit you are working against. For example, many email and upload limits are quoted in MB.

## Examples

Split into 100 MB parts and put them in a different folder:

```
bztsplit -s -w 100MB -o /backups/parts bigfile.iso
```

Split and check that the parts are correct:

```
bztsplit -s -w 1GiB --verify bigfile.iso
```

Join into a different folder, replacing an existing file:

```
bztsplit -j -o /restore --force /backups/parts/bigfile.iso.001
```

## How it behaves

- **Parts are named** `name.ext.001`, `name.ext.002`, and so on. Part numbers past 999 continue as `.1000`, `.1001`, and so on. HJSplit itself stops at 999, so a file that needs more parts than that may not be readable by other tools. Use a larger part size if you need compatibility.
- **Joining needs all the parts.** If any part is missing, BZTSplit stops and tells you which one, instead of producing a damaged file.
- **Nothing is overwritten unless you use `--force`.** If the output already exists, BZTSplit stops with a message. With `--force` when splitting, old parts with the same name are removed first, so leftovers from an earlier run cannot end up in a later join.
- **Failures leave nothing behind.** When joining, the data is written to a temporary file (`name.tmp`) and renamed only when everything succeeded. If you press Ctrl+C or something goes wrong, the temporary file is removed. When splitting, any parts already written are removed.
- **Free disk space is checked first.** BZTSplit compares the space needed with the space available and stops early with a clear message if it won't fit. With `--force`, the old parts about to be deleted count as available space, and nothing is deleted if the check fails. The check is skipped automatically on filesystems that cannot report free space. It compares file sizes, so a nearly full disk can still run out of space partway through. In that case the partial output is cleaned up as described above.
- **Exit codes:** `0` on success, `1` on an error (messages go to standard error), `2` for incorrect command-line usage, `130` when interrupted with Ctrl+C. This makes BZTSplit easy to use in scripts.
- **The progress bar** is only shown in an interactive terminal, so redirecting output to a file or running from a script stays clean.

## Windows notes

Windows limits paths to 259 characters unless long path support is turned on, and it reports a too-long path as "file not found" or "invalid name", which is hard to diagnose. BZTSplit checks for this before touching any files. If a path is too long and long path support is off, it stops and explains the options:

1. **Let BZTSplit turn it on.** Open Command Prompt or PowerShell with **Run as administrator** and run:

   ```
   bztsplit --enable-long-paths
   ```

   Then open a new terminal window. If paths still fail, restart Windows. This needs Windows 10 version 1607 or newer.

2. **Set it by hand.** In an Administrator PowerShell:

   ```
   New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force
   ```

3. **Use a shorter path.** Move the file closer to the drive root, or choose a shorter folder with `-o`.

Note that this changes a system-wide Windows setting. Other programs, such as older tools or parts of Windows Explorer, may still have trouble with very long paths even after it is on.

Windows and macOS usually treat `FILE.BIN.001` and `file.bin.001` as the same file, and BZTSplit follows that when it looks for parts.

## Development

Install the development tools and run the tests and the linter:

```
pip install -e ".[dev]"
pytest
ruff check .
```

The tests cover splitting and joining at awkward sizes, missing parts, overwrite protection, cleanup after failures, verification, the progress callback, the command-line behavior, and the Windows and disk space checks. The Windows checks are simulated, so they run on every system.

The project has three modules:

- `bztsplit.py` is the command-line interface.
- `libbztsplit.py` does the splitting and joining. It can also be used from other Python code. It raises `BZTSplitError` for expected problems instead of exiting.
- `libitunitsconversion.py` converts sizes such as `5MiB` to bytes and back.

## License and credits

BZTSplit is free software: you can redistribute it and modify it under the terms of the GNU General Public License, version 3 or (at your option) any later version. It comes with no warranty. See the license text at <https://www.gnu.org/licenses/gpl-3.0.html>.

BZTSplit is based on OpenHJSplit by marcomg (Copyright (C) 2013). HJSplit is a trademark of its respective owner, and this project is not affiliated with it.
