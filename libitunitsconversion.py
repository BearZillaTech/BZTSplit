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
# Copyright (c) 2026 by BearZillaTech.                                 #
# Based on OpenHJSplit - Copyright (C) 2013 by marcomg                 #
########################################################################

"""Convert human readable sizes (5MiB, 1.5GB, 700k...) to bytes and back."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Tuple

_PREFIXES = "kmgtpezy"

# Lookup table, keys are lowercase units.
#   k, kb   -> powers of 1000 (SI)
#   kib     -> powers of 1024 (binary)
#   '', b   -> plain bytes
_UNITS = {"": 1, "b": 1}
for _i, _p in enumerate(_PREFIXES, start=1):
    _UNITS[_p] = _UNITS[_p + "b"] = 1000 ** _i
    _UNITS[_p + "ib"] = 1024 ** _i

_SIZE_RE = re.compile(r"\s*(\d+(?:[.,]\d+)?)\s*([A-Za-z]*)\s*")


class UnitError(ValueError):
    """Raised when a size string cannot be understood."""


def _parse(value) -> Tuple[Decimal, str]:
    match = _SIZE_RE.fullmatch(str(value))
    if not match:
        raise UnitError("'%s' is not a valid size (examples: 500KB, 5MiB, 1.5G)" % value)
    return Decimal(match.group(1).replace(",", ".")), match.group(2)


def getUnitAndValue(inVar) -> Tuple[float, str]:
    """Split '5MiB' into (5.0, 'MiB')."""
    number, unit = _parse(inVar)
    return float(number), unit


def getBytes(inVar) -> int:
    """Return the number of bytes described by a size string."""
    number, unit = _parse(inVar)
    try:
        factor = _UNITS[unit.lower()]
    except KeyError:
        raise UnitError("'%s' is not a known unit of measure (in '%s')" % (unit, inVar)) from None
    # Decimal avoids float rounding errors on large values
    return int(number * factor)


def getHumanValue(inVar, si: bool = True) -> str:
    """Return a human readable size, e.g. 1500000 -> '1.5MB'."""
    value = float(int(inVar))
    base = 1000 if si else 1024
    suffixes = ["B"] + [p.upper() + ("B" if si else "iB") for p in _PREFIXES]
    index = 0
    while value >= base and index < len(suffixes) - 1:
        value /= base
        index += 1
    text = ("%.2f" % value).rstrip("0").rstrip(".") if index else "%d" % value
    return text + suffixes[index]


def optimize(inVar, si: bool = True) -> str:
    return getHumanValue(getBytes(inVar), si)
