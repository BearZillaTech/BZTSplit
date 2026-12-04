########################################################################
# This program is free software: you can redistribute it and/or modify #
# it under the terms of the GNU General Public License as published by #
# the Free Software Foundation, either version 3 of the License, or    #
# (at your option) any later version.                                  #
#                                                                      #
# This program is distributed in the hope that it will be useful,      #
# but WITHOUT ANY WARRANTY; without even the implied warranty of       #
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the        #
# GNU General Public License for more details.                         #
#                                                                      #
# You should have received a copy of the GNU General Public License    #
# along with this program.  If not, see <http://www.gnu.org/licenses/>.#
#                                                                      #
# Copyright (C) 2026 by BearZillaTech                                  #
# Based on OpenHJSplit - Copyright (C) 2013 by marcomg                 #
########################################################################

"""BZTSplit: HJSplit compatible file splitting and joining (file.ext.001, .002, ...)."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import libitunitsconversion

BUFFER_SIZE = 1024 * 1024  # 1 MiB: far fewer syscalls than the old 1 KiB

# progress callback: progress(bytes_done, bytes_total)
ProgressCallback = Callable[[int, int], None]

# Windows and (by default) macOS filesystems ignore case, so "A.BIN.001"
# and "a.bin.001" are the same file there and part lookup must agree.
_REGEX_FLAGS = re.IGNORECASE if sys.platform in ("win32", "darwin") else 0

# Windows path limits, both counting the terminating NUL character.
# Creating a folder is stricter than creating a file: Windows keeps room
# for an 8.3 file name inside the new folder.
MAX_PATH = 260
MAX_DIR_PATH = 248
_LONG_PATHS_KEY = r"SYSTEM\CurrentControlSet\Control\FileSystem"
_LONG_PATHS_VALUE = "LongPathsEnabled"


class BZTSplitError(Exception):
    """Raised for any user-facing error (missing file, bad part, ...)."""


class _Progress:
    def __init__(self, callback: Optional[ProgressCallback], total: int) -> None:
        self.callback = callback
        self.total = total
        self.done = 0

    def add(self, amount: int) -> None:
        self.done += amount
        if self.callback:
            self.callback(self.done, self.total)


# ---------------------------------------------------------------- Windows long paths

def _is_windows() -> bool:
    return sys.platform == "win32"


def long_paths_enabled() -> Optional[bool]:
    """Is Windows long path support turned on? None when not running on Windows."""
    if not _is_windows():
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _LONG_PATHS_KEY) as key:
            return winreg.QueryValueEx(key, _LONG_PATHS_VALUE)[0] == 1
    except (ImportError, OSError):
        return False  # key or value missing: Windows default is "off"


def enable_long_paths() -> bool:
    """Turn on Windows long path support (needs Administrator rights).

    Returns True if the setting was changed, False if it was already on.
    """
    if not _is_windows():
        raise BZTSplitError("long path support is a Windows setting, nothing to turn on here")
    if long_paths_enabled():
        return False
    import winreg
    try:
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, _LONG_PATHS_KEY, 0,
                                winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, _LONG_PATHS_VALUE, 0, winreg.REG_DWORD, 1)
    except PermissionError:
        raise BZTSplitError(
            "turning on long path support needs Administrator rights: open Command Prompt "
            "or PowerShell with 'Run as administrator' and run this command again") from None
    except OSError as error:
        raise BZTSplitError("could not change the Windows registry: %s" % error) from None
    return True


def _check_long_paths(files: Iterable = (), dirs: Iterable = ()) -> None:
    """On Windows without long path support, fail early with instructions.

    Without this, a too long path makes Windows report "file not found" or
    "invalid name", which is confusing. Does nothing on other systems.
    """
    if not _is_windows():
        return
    too_long: List[Tuple[str, int, int]] = []  # (path, length, longest allowed)
    for paths, limit in ((files, MAX_PATH), (dirs, MAX_DIR_PATH)):
        for path in paths:
            raw = str(path)
            if raw.startswith("\\\\?\\"):  # extended-length prefix: no limit applies
                continue
            full = os.path.abspath(raw)
            if len(full) >= limit:
                too_long.append((full, len(full), limit - 1))
    if not too_long or long_paths_enabled():
        return

    lines = ["path too long for Windows (%d characters, the limit is %d): %s" % (n, limit, path)
             for path, n, limit in too_long]
    lines += [
        "Windows long path support is turned off. To fix this, either:",
        "  - open Command Prompt or PowerShell as Administrator and run:",
        "        bztsplit --enable-long-paths",
        "    then open a new terminal (needs Windows 10 version 1607 or newer)",
        "  - or set it by hand in an Administrator PowerShell:",
        r'        New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" '
        r'-Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force',
        "  - or use a shorter path: move the file closer to the drive root, "
        "or pick a shorter folder with -o",
    ]
    raise BZTSplitError("\n".join(lines))


# ---------------------------------------------------------------- free disk space

def _human(size: int) -> str:
    return libitunitsconversion.getHumanValue(size, si=False)


def _check_free_space(directory: Path, needed: int, credit: int = 0) -> None:
    """Fail early if `directory` cannot hold `needed` more bytes.

    `credit` is space that is about to be freed (old parts removed by --force).
    """
    try:
        free = shutil.disk_usage(directory).free  # space available to this user
    except OSError:
        return  # some network or virtual filesystems can't say: don't block the job
    available = free + credit
    if available >= needed:
        return
    raise BZTSplitError(
        "not enough free space in %s: %s needed, %s available (short by %s). "
        "Free up some space, choose another folder with -o, or skip this check "
        "with --no-space-check" % (directory, _human(needed), _human(available),
                                   _human(needed - available)))


# ---------------------------------------------------------------- split and join

def _part_path(base: Path, number: int) -> Path:
    return base.with_name("%s.%03d" % (base.name, number))


def _existing_parts(base: Path) -> Dict[int, Path]:
    """Map part number -> path for every base.NNN found next to base."""
    pattern = re.compile(re.escape(base.name) + r"\.(\d{3,})", _REGEX_FLAGS)
    parts: Dict[int, Path] = {}
    if base.parent.is_dir():
        with os.scandir(base.parent) as entries:
            for entry in entries:
                match = pattern.fullmatch(entry.name)
                if match and entry.is_file():
                    parts[int(match.group(1))] = Path(entry.path)
    return parts


def _copy(src, dst, buf: bytearray, limit: Optional[int] = None,
          tracker: Optional[_Progress] = None) -> int:
    """Copy up to `limit` bytes (all if None) from src to dst. Returns bytes copied."""
    view = memoryview(buf)
    copied = 0
    while limit is None or copied < limit:
        want = len(buf) if limit is None else min(len(buf), limit - copied)
        read = src.readinto(view[:want])
        if not read:
            break
        dst.write(view[:read])
        copied += read
        if tracker:
            tracker.add(read)
    return copied


def _digest(paths: Iterable[Path]) -> bytes:
    """SHA-256 of the concatenated content of `paths`."""
    sha = hashlib.sha256()
    buf = bytearray(BUFFER_SIZE)
    view = memoryview(buf)
    for path in paths:
        with path.open("rb") as handle:
            while True:
                read = handle.readinto(view)
                if not read:
                    break
                sha.update(view[:read])
    return sha.digest()


def split(inFileSrc, output, splitIn: int, force: bool = False,
          verify: bool = False, progress: Optional[ProgressCallback] = None,
          check_space: bool = True) -> List[Path]:
    """Split a file into parts of `splitIn` bytes. Returns the created paths."""
    if splitIn <= 0:
        raise BZTSplitError("the part size must be greater than zero")
    src = Path(inFileSrc)
    _check_long_paths([src])  # first: a too long input path would look like "not found"
    if not src.is_file():
        raise BZTSplitError("the file %s does not exist" % src)
    size = src.stat().st_size
    if size == 0:
        raise BZTSplitError("the file %s is empty, nothing to split" % src)

    out_dir = Path(output) if output else src.parent
    base = out_dir / src.name
    last_part = _part_path(base, -(-size // splitIn))  # the longest part name
    _check_long_paths([last_part], [] if out_dir.is_dir() else [out_dir])
    out_dir.mkdir(parents=True, exist_ok=True)

    # Stale parts from an older run would end up in a later join
    stale = _existing_parts(base)
    if stale and not force:
        raise BZTSplitError("%s already exists (use --force to overwrite)"
                           % _part_path(base, min(stale)))
    if check_space:  # before deleting anything, so a failed check loses nothing
        _check_free_space(out_dir, size, credit=sum(p.stat().st_size for p in stale.values()))
    for path in stale.values():
        path.unlink()

    created: List[Path] = []
    tracker = _Progress(progress, size)
    buf = bytearray(min(BUFFER_SIZE, splitIn))
    try:
        with src.open("rb") as source:
            number = 1
            while True:
                part = _part_path(base, number)
                created.append(part)
                with part.open("wb") as target:
                    copied = _copy(source, target, buf, splitIn, tracker)
                if copied == 0:  # file size was an exact multiple of splitIn
                    part.unlink()
                    created.pop()
                    break
                if copied < splitIn:  # short part -> end of file reached
                    break
                number += 1
        if verify and _digest([src]) != _digest(created):
            raise BZTSplitError("verification failed: the parts do not match %s" % src)
    except BaseException:  # includes Ctrl+C: don't leave half-written parts
        for part in created:
            if part.exists():
                part.unlink()
        raise
    return created


def join(firstFileIn, output, force: bool = False, verify: bool = False,
         progress: Optional[ProgressCallback] = None, check_space: bool = True) -> Path:
    """Join file.ext.001, .002, ... back into file.ext. Returns the output path."""
    first = Path(firstFileIn)
    _check_long_paths([first])  # first: a too long input path would look like "not found"
    match = re.fullmatch(r"(.+)\.(\d{3,})", first.name)
    if not match or int(match.group(2)) != 1:
        raise BZTSplitError("%s is not a first part (the name must end with .001)" % first)
    if not first.is_file():
        raise BZTSplitError("the file %s does not exist" % first)

    parts = _existing_parts(first.parent / match.group(1))
    if 1 not in parts:
        raise BZTSplitError("could not find the part files next to %s" % first)
    name = parts[1].name.rsplit(".", 1)[0]  # real name, as stored on disk
    missing = [n for n in range(1, max(parts) + 1) if n not in parts]
    if missing:
        raise BZTSplitError("missing part(s): " + ", ".join("%s.%03d" % (name, n) for n in missing))
    ordered = [parts[n] for n in sorted(parts)]
    total = sum(path.stat().st_size for path in ordered)

    out_dir = Path(output) if output else first.parent
    target = out_dir / name
    # Write to a temp file and rename at the end: a failed, unverified or
    # interrupted join never leaves a truncated file under the real name.
    # The temp file sits next to the target so the rename stays on one
    # filesystem (atomic on Linux/macOS, replace-in-place on Windows).
    tmp = target.with_name(target.name + ".tmp")
    _check_long_paths([target, tmp], [] if out_dir.is_dir() else [out_dir])
    out_dir.mkdir(parents=True, exist_ok=True)
    if target.exists() and not force:
        raise BZTSplitError("%s already exists (use --force to overwrite)" % target)
    if check_space:
        _check_free_space(out_dir, total)

    tracker = _Progress(progress, total)
    buf = bytearray(BUFFER_SIZE)
    try:
        with tmp.open("wb") as out:
            for path in ordered:
                with path.open("rb") as part:
                    _copy(part, out, buf, None, tracker)
        if verify and _digest([tmp]) != _digest(ordered):
            raise BZTSplitError("verification failed: the joined file does not match the parts")
        os.replace(tmp, target)
    except BaseException:
        if tmp.exists():
            tmp.unlink()
        raise
    return target
