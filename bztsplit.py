#!/usr/bin/env python3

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

import argparse
import sys
import time

import libbztsplit
import libitunitsconversion


class ProgressBar:
    """Single-line progress display on stderr (only used on a real terminal)."""

    def __init__(self, label, stream=None):
        self.label = label
        self.stream = stream or sys.stderr
        self.last = 0.0
        self.open_line = False

    def __call__(self, done, total):
        now = time.monotonic()
        if done < total and now - self.last < 0.1:  # throttle redraws
            return
        self.last = now
        percent = 100 if total == 0 else 100 * done // total
        self.stream.write("\r%s %3d%% (%s / %s)" % (
            self.label, percent,
            libitunitsconversion.getHumanValue(done, si=False),
            libitunitsconversion.getHumanValue(total, si=False)))
        self.stream.flush()
        self.open_line = True
        if done >= total:
            self.close()

    def close(self):
        if self.open_line:
            self.stream.write("\n")
            self.stream.flush()
            self.open_line = False


def build_parser():
    parser = argparse.ArgumentParser(
        prog="bztsplit",
        description="BZTSplit: split and join files (HJSplit compatible).")
    parser.add_argument("-v", "--version", action="version", version="%(prog)s version 2.0.0")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("-j", "--join", action="store_true", help="join files")
    mode.add_argument("-s", "--split", action="store_true", help="split a file")
    mode.add_argument("--enable-long-paths", action="store_true",
                      help="Windows only: turn on long path support (needs Administrator rights)")
    parser.add_argument("-w", "--weight", help="size of each part when splitting (e.g. 5MiB, 700KB)")
    parser.add_argument("-o", "--output", help="output directory (default: same as the input file)")
    parser.add_argument("-f", "--force", action="store_true", help="overwrite existing output")
    parser.add_argument("--verify", action="store_true",
                        help="compare SHA-256 of the result with the original data (slower)")
    parser.add_argument("--no-space-check", action="store_true",
                        help="skip the free disk space check before splitting or joining")
    parser.add_argument("-q", "--quiet", action="store_true", help="no progress bar or messages")
    parser.add_argument("path", nargs="?",
                        help="file to split, or the first part (.001) to join")
    return parser


def _enable_long_paths(quiet):
    try:
        changed = libbztsplit.enable_long_paths()
    except libbztsplit.BZTSplitError as error:
        print("Error: %s" % error, file=sys.stderr)
        return 1
    if not quiet:
        if changed:
            print("Long path support is now turned on. Open a new terminal window for it "
                  "to take effect (if paths still fail, restart Windows).")
        else:
            print("Long path support is already turned on.")
    return 0


def _make_progress(args):
    if args.quiet or not sys.stderr.isatty():
        return None
    return ProgressBar("Splitting" if args.split else "Joining")


def main(argv=None):
    # A file name the console can't encode must not crash the error message
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.enable_long_paths:
        return _enable_long_paths(args.quiet)
    if args.path is None:
        parser.error("the following arguments are required: path")
    if args.split and not args.weight:
        parser.error("--weight is required when splitting")

    bar = _make_progress(args)
    check_space = not args.no_space_check
    try:
        if args.join:
            libbztsplit.join(args.path, args.output, args.force, args.verify, bar,
                            check_space=check_space)
        else:
            size = libitunitsconversion.getBytes(args.weight)
            libbztsplit.split(args.path, args.output, size, args.force, args.verify, bar,
                             check_space=check_space)
        if args.verify and not args.quiet:
            print("Verification OK")
    except (libbztsplit.BZTSplitError, libitunitsconversion.UnitError, OSError) as error:
        if bar:
            bar.close()
        print("Error: %s" % error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        if bar:
            bar.close()
        print("Interrupted, exiting...", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
