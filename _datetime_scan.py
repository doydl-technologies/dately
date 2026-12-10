#
# DOYDL's Temporal Parsing & Normalization Engine — dately
#
# A deterministic engine for parsing, resolving, and normalizing
# natural and symbolic temporal expressions through structured
# tokenization, grammatical analysis, and rule-based semantic
# composition.
#
# Copyright (c) 2024-2026 DOYDL Technologies.
#
# SPDX-License-Identifier: MIT
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
#

import logging
import re
from datetime import datetime as dt
from functools import lru_cache

import numpy as num
import pandas as panda

from ._parse_settings import _DATE_ORDERS, _DEFAULT_SETTINGS, AmbiguousDateError, DateParseError, _year_for_partial_date
from .dt_nlp.arithmetic import timeline
from .mold.pyd.time_zones import time_zones_dict as tz_dict

# Exclude month abbreviations from named zones so a month such as Jan cannot be consumed as a zone.
_month_abbrs = {f.upper() for f in timeline.months if len(f) == 3}
# Try longer abbreviations first.
_tz_abbrs = sorted({k.upper() for k in tz_dict} - _month_abbrs, key=len, reverse=True)
_tz_pattern = "|".join(map(re.escape, _tz_abbrs))

_TIME_DETECTION_RE = re.compile(
    rf"""
    (?<!\d)                           # not preceded by a digit
    (?:                               # ──────────────────────────────
        # Option 1 — clock time, with optional zone
        (?:
            (?:\d{{1,2}}:\d{{2}}(?: :\d{{2}})? | \d{{6}})
            (?:\.\d{{1,6}})?          # fractional seconds
            (?:\s*[AP]M)?             # AM/PM
            (?:\s*(?:[+-]\d{{2}}:?\d{{2}} | [+-]\d{{4}} | (?:{_tz_pattern}) | Z))?
        )
        |
        # Option 2 — standalone timezone
        (?:(?<=\s)|^) (?:[+-]\d{{2}}:?\d{{2}} | [+-]\d{{4}} | (?:{_tz_pattern}) | Z)
    )
    (?=\s|$)                          # must be followed by space or end
    """,
    re.IGNORECASE | re.VERBOSE,
)


_WEEKDAY_DETECTION_RE = re.compile(
    r"^(?P<weekday>("
    r"Mon(?:day)?|"
    r"Tue(?:sday)?|"
    r"Wed(?:nesday)?|"
    r"Thu(?:rsday)?|"
    r"Fri(?:day)?|"
    r"Sat(?:urday)?|"
    r"Sun(?:day)?"
    r"))"
    r"(?P<sep>(?:,\s+|\s+))?",  # Capture the separator so format detection can reproduce it.
    re.IGNORECASE,
)

_STRICT_TIME_RE = re.compile(
    r"^(?:"
    r"(?:\d{1,2}:\d{2}(?::\d{2})?|\d{6})"
    r"(?:\.\d{1,6})?"
    r"(?:\s*[AP]M)?"
    r")"
    r"(?:\s*(?:[+-]\d{2}:?\d{2}|[+-]\d{4}|[A-Z]{3,4}|Z))?"
    r"$",
    re.IGNORECASE,
)


def _get_time_components(datetime_string):
    """
    Return whether mixed date/time text contains a time component.

    Standalone times and validated ISO timestamps are handled separately.
    """
    cleaned = " ".join(datetime_string.split())
    if validate_iso8601(cleaned, split=False):
        return False
    time_match = _STRICT_TIME_RE.search(cleaned)
    datetime_match = _TIME_DETECTION_RE.search(cleaned)
    if time_match:
        return False
    return datetime_match is not None


def _basic_iso8601(
    candidate: str,
    split: bool = False,
):
    """
    Validate basic ISO timestamps with an eight-digit date and compact time.

    With split=True, return [date, "T", time] on success or None on failure.
    The time may include up to seven fractional digits and a Z or signed offset.
    """
    allowed_chars = set("0123456789TZ+-.,")
    for ch in candidate:
        if ch not in allowed_chars:
            return None if split else False

    valid_T_positions = []
    for i in range(1, len(candidate) - 1):
        if candidate[i] == "T" and candidate[i - 1].isdigit() and candidate[i + 1].isdigit():
            valid_T_positions.append(i)

    if not valid_T_positions:
        return None if split else False

    for tpos in valid_T_positions:
        left_side = candidate[:tpos]
        right_side = candidate[tpos + 1 :]

        if len(left_side) != 8 or not left_side.isdigit():
            continue

        if len(right_side) > 20:
            continue

        if __is_valid_basic_time(right_side):
            if split:
                return [left_side, "T", right_side]
            else:
                return True

    return None if split else False


def __is_valid_basic_time(time_str: str) -> bool:
    """
    Validates the time portion after 'T' in basic ISO8601 format.
    """
    i = 0
    n = len(time_str)

    if n < 2:
        return False

    hour_str = time_str[0:2]
    if not hour_str.isdigit():
        return False
    hour_val = int(hour_str)
    if not (0 <= hour_val <= 23):
        return False
    i = 2

    # An hour without minutes is valid.
    if i == n:
        return True

    # A zone designator may immediately follow the hour.
    next_char = time_str[i]
    if next_char in ("Z", "+", "-"):
        return __validate_time_zone_basic(time_str[i:])

    if n - i < 2 or not time_str[i : i + 2].isdigit():
        return False
    minute_val = int(time_str[i : i + 2])
    if not (0 <= minute_val <= 59):
        return False
    i += 2

    # A value ending here represents hours and minutes.
    if i == n:
        return True

    next_char = time_str[i]

    if next_char in ("Z", "+", "-"):
        return __validate_time_zone_basic(time_str[i:])

    if n - i < 2 or not time_str[i : i + 2].isdigit():
        return False
    second_val = int(time_str[i : i + 2])
    if not (0 <= second_val <= 59):
        return False
    i += 2

    if i == n:
        return True

    # Seconds may be followed by a fraction or timezone designator.
    next_char = time_str[i]
    if next_char in ("Z", "+", "-"):
        return __validate_time_zone_basic(time_str[i:])

    if next_char not in (".", ","):
        return False  # invalid char after seconds

    i += 1
    frac_start = i
    while i < n and time_str[i].isdigit():
        i += 1
    frac_len = i - frac_start
    if frac_len == 0 or frac_len > 7:
        return False

    if i == n:
        return True

    next_char = time_str[i]
    if next_char in ("Z", "+", "-"):
        return __validate_time_zone_basic(time_str[i:])

    return False


def __validate_time_zone_basic(tz_str: str) -> bool:
    """
    Validates a timezone portion (starting with Z, +, or -).
    """
    if tz_str == "Z":
        return True

    if tz_str[0] not in ("+", "-"):
        return False

    tz_str = tz_str[1:]
    if len(tz_str) not in (2, 4):
        return False

    if not tz_str.isdigit():
        return False

    offset_hour = int(tz_str[:2])
    if not (0 <= offset_hour <= 23):
        return False

    if len(tz_str) == 4:
        offset_minute = int(tz_str[2:])
        if not (0 <= offset_minute <= 59):
            return False
    return True


def _extended_iso8601(
    candidate: str,
    split: bool = False,
):
    """
    Validate extended ISO timestamps with a YYYY-MM-DD date.

    With split=True, return [date, "T", time] on success or None on failure.
    Time fields are separated by colons, and signed offsets use ±HH or ±HH:MM.
    """
    allowed_chars = set("0123456789T-:Z+-,.")
    for ch in candidate:
        if ch not in allowed_chars:
            return None if split else False

    valid_T_positions = []
    for i in range(1, len(candidate) - 1):
        if candidate[i] == "T":
            valid_T_positions.append(i)

    if not valid_T_positions:
        return None if split else False

    for tpos in valid_T_positions:
        left_side = candidate[:tpos]
        right_side = candidate[tpos + 1 :]

        if len(left_side) != 10 or not __is_valid_extended_date(left_side):
            continue

        if __is_valid_extended_time(right_side):
            if split:
                return [left_side, "T", right_side]
            else:
                return True

    return None if split else False


def __is_valid_extended_date(date_str: str) -> bool:
    """Check the YYYY-MM-DD structure without validating calendar ranges."""
    if len(date_str) != 10:
        return False

    if date_str[4] != "-" or date_str[7] != "-":
        return False

    year_part = date_str[0:4]
    if not year_part.isdigit():
        return False

    month_part = date_str[5:7]
    if not month_part.isdigit():
        return False

    day_part = date_str[8:10]
    return day_part.isdigit()


def __is_valid_extended_time(time_str: str) -> bool:
    """
    Validates extended time format, which can be:
      hh[:mm[:ss[.frac]]] [Z or ±hh[:mm]] ?

    Steps:
      1) hour => 2 digits, (00..23)
      2) optional ":mm" => (00..59)
      3) optional ":ss" => (00..59)
      4) optional fractional => '.' or ',' followed by 1..7 digits
      5) optional timezone => 'Z' or (+|-)hh(:mm)

    Examples of valid times:
      "14"                -> hour only (valid when no colon follows).
      "14:00"             -> hour, minute
      "14:30:59"          -> hour, minute, second
      "14:30:59.123"      -> fractional seconds
      "14:30:59,123Z"     -> fractional with comma + Z
      "14:30Z"            -> hour, minute + Z
      "14Z"               -> hour only + Z
      "14:30:59+05:00"    -> with offset
      "14:30-03"          -> offset = -03 (no minutes)
    """
    i = 0
    n = len(time_str)

    # Extended times use colons between clock fields.
    if not __parse_two_digits_in_range_extended(time_str, i, 0, 23):
        return False
    i += 2

    if i == n:
        return True

    if time_str[i] == ":":
        i += 1
        if not __parse_two_digits_in_range_extended(time_str, i, 0, 59):
            return False
        i += 2

        if i == n:
            return True

        if i < n and time_str[i] == ":":
            i += 1
            if not __parse_two_digits_in_range_extended(time_str, i, 0, 59):
                return False
            i += 2

            if i == n:
                return True

            if i < n and time_str[i] in (".", ","):
                i = __parse_fractional_seconds_extended(time_str, i)
                if i < 0:
                    return False
                if i == n:
                    return True

                return __parse_time_zone_if_any_extended(time_str, i)

            return __parse_time_zone_if_any_extended(time_str, i)

        # Minutes may be followed by a fraction or timezone.
        if i < n and time_str[i] in (".", ","):
            i = __parse_fractional_seconds_extended(time_str, i)
            if i < 0:
                return False
            if i == n:
                return True
            return __parse_time_zone_if_any_extended(time_str, i)

        return __parse_time_zone_if_any_extended(time_str, i)

    if time_str[i] in (".", ","):
        # A fraction may follow the hour directly, as in 14.123Z.
        i = __parse_fractional_seconds_extended(time_str, i)
        if i < 0:
            return False
        if i == n:
            return True
        return __parse_time_zone_if_any_extended(time_str, i)

    return __parse_time_zone_if_any_extended(time_str, i)


def __parse_two_digits_in_range_extended(s: str, idx: int, low: int, high: int) -> bool:
    """
    Checks if s[idx:idx+2] is two digits and within [low..high].
    Returns True/False. Does NOT advance an index; just a direct check.
    """
    if idx + 2 > len(s):
        return False
    part = s[idx : idx + 2]
    if not part.isdigit():
        return False
    val = int(part)
    return low <= val <= high


def __parse_fractional_seconds_extended(s: str, idx: int) -> int:
    """
    s[idx] should be '.' or ','
    Then parse 1..7 digits as fractional seconds.
    Returns the new index if valid, or -1 if invalid.
    """
    if idx >= len(s) or s[idx] not in (".", ","):
        return -1
    idx += 1
    start_frac = idx
    while idx < len(s) and s[idx].isdigit():
        idx += 1
    frac_len = idx - start_frac
    if frac_len == 0 or frac_len > 7:
        return -1
    return idx


def __parse_time_zone_if_any_extended(s: str, idx: int) -> bool:
    """
    If there's nothing left, that's valid (no timezone).
    If there's leftover, it must be a valid timezone => 'Z' or ±hh(:mm).
    """
    if idx == len(s):
        return True

    return __validate_time_zone_extended(s[idx:])


def __validate_time_zone_extended(tz_str: str) -> bool:
    """
    Extended format timezone can be:
      'Z'               -> UTC
      +hh(:mm) or -hh(:mm)
        - hours => 00..23
        - optional :mm => 00..59

    Examples:
      "Z"
      "+05"
      "-05:00"
      "+00:59"
    """
    if tz_str == "Z":
        return True

    if not tz_str:
        return False

    sign = tz_str[0]
    if sign not in ("+", "-"):
        return False

    body = tz_str[1:]
    if not body:
        return False

    if len(body) < 2:
        return False
    if not body[:2].isdigit():
        return False
    offset_hour = int(body[:2])
    if not (0 <= offset_hour <= 23):
        return False

    if len(body) == 2:
        return True

    if body[2] != ":":
        return False

    minute_part = body[3:]
    if len(minute_part) != 2 or not minute_part.isdigit():
        return False
    offset_min = int(minute_part)
    return 0 <= offset_min <= 59


def validate_iso8601(iso_string, split=True):
    """
    Validate a basic or extended ISO timestamp.

    With split=False, return a Boolean. With split=True, a valid timestamp
    returns [date, "T", time]. Invalid input returns False or None.
    """
    iso_string = " ".join(iso_string.split())

    fromiso_regex = re.compile(
        r"^(?P<date>\d{4}-\d{2}-\d{2})T"
        r"(?P<time>\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?)"
        r"(?P<tz>[+-]\d{2}:\d{2})?$"
    )
    match = fromiso_regex.match(iso_string)
    if match:
        try:
            dt.fromisoformat(iso_string)
            valid = True
        except ValueError:
            valid = False

        if valid:
            if split:
                parts = iso_string.split("T", 1)
                return [parts[0], "T", parts[1]]
            else:
                return True
        else:
            return False
    else:
        result = _basic_iso8601(
            candidate=iso_string, split=split
        )  # The fallback below handles extended forms outside the strict fromisoformat path.
        if not result:
            return _extended_iso8601(candidate=iso_string, split=split)
        return result


def iso8601strptime(iso_string, return_patched=False):
    """
    Detect the strptime format for an ISO timestamp with a T separator.

    With return_patched=True, return the normalized input and format together.
    Extra fractional digits and UTC offsets are represented as literals in the
    format. The resulting datetime is naive.
    """
    # Locate a `T` bounded by digits, matching the ISO validator.
    match_t = re.search(r"(?<=\d)T(?=\d)", iso_string)
    if not match_t:
        raise ValueError("String does not contain a valid 'T' between digits.")

    date_part = iso_string[: match_t.start()]
    time_part_and_offset = iso_string[match_t.end() :]

    date_format = None
    if len(date_part) == 10 and date_part[4] == "-" and date_part[7] == "-":
        date_format = "%Y-%m-%d"
    elif len(date_part) == 8 and date_part.isdigit():
        date_format = "%Y%m%d"
    else:
        raise ValueError(f"Unrecognized date format in '{date_part}'.")

    final_format = date_format + "T"

    offset_pattern = re.compile(r"(Z|[+\-]\d{2}(:?\d{2})?)$")
    offset_str = ""
    pure_time = time_part_and_offset

    off_match = offset_pattern.search(time_part_and_offset)
    if off_match:
        offset_str = off_match.group(1)
        pure_time = time_part_and_offset[: off_match.start()]

    frac_match = re.search(r"[.,](\d+)$", pure_time)
    fraction_digits = 0
    if frac_match:
        fraction_digits = len(frac_match.group(1))

    patched_pure_time = pure_time

    colon_count = pure_time.count(":")
    base_time_format = None
    if fraction_digits > 0:
        frac_sep_pos = re.search(r"[.,]", pure_time).start()
        core_time = pure_time[:frac_sep_pos]
    else:
        core_time = pure_time

    if colon_count >= 1:
        if colon_count == 2:
            base_time_format = "%H:%M:%S"
        elif colon_count == 1:
            base_time_format = "%H:%M"
        else:
            raise ValueError(f"Invalid extended time format: '{pure_time}'")
    else:
        length_core = len(core_time)
        if length_core == 2:
            base_time_format = "%H"
        elif length_core == 4:
            base_time_format = "%H%M"
        elif length_core == 6:
            base_time_format = "%H%M%S"
        else:
            raise ValueError(f"Cannot determine basic time format for '{core_time}'")

    # Use %f for up to six fractional digits and treat any remaining digits as literals.
    if fraction_digits > 0:
        frac_format = ".%f"
        patched_pure_time = patched_pure_time.replace(",", ".")

        dot_pos = patched_pure_time.rfind(".")
        actual_frac_len = len(patched_pure_time) - (dot_pos + 1)

        if actual_frac_len < 6:
            needed = 6 - actual_frac_len
            patched_pure_time += "0" * needed
        elif actual_frac_len > 6:
            leftover_count = actual_frac_len - 6
            leftover_str = patched_pure_time[-leftover_count:]
            patched_pure_time = patched_pure_time[:-leftover_count]

            frac_format = f".%f{leftover_str}"
    else:
        frac_format = ""

    time_format = base_time_format + frac_format
    final_format += time_format

    if offset_str:
        # Offsets remain literal because using `%H` and `%M` again would redefine
        # `strptime` fields already present in the time portion.
        final_format += offset_str
        patched_time_part = patched_pure_time + offset_str
    else:
        patched_time_part = patched_pure_time

    patched_iso_string = date_part + "T" + patched_time_part
    result = (patched_iso_string, final_format) if return_patched else final_format

    try:
        _test_format = dt.strptime(iso_string, final_format)
        if _test_format:
            return result
    except (TypeError, ValueError):
        pass


class DateFormatLibrary:
    """
    Group format candidates by date, time, and special forms.

    Precompute separator variants for the format detector.
    """

    def __init__(self):
        """Initializes predefined date, time, and special formats for `DateFormatFinder`."""
        # --------------------------------------------------------------------
        # --------------------------------------------------------------------
        self.dates = [
            "%m/%d/%y",
            "%B/%d/%Y",
            "%Y/%B/%d",
            "%y%m%d",
            "%m/%d/%Y",
            "%d/%m/%Y",
            "%y/%m/%d",
            "%d/%B/%Y",
            "%Y/%b/%d",
            "%b/%d/%Y",
            "%Y/%m/%d",
            "%Y%m%d",
            "%d/%m/%y",
            "%d/%b/%Y",
            "%a, %b %d, %Y",
            "%A, %B %d, %Y",
            "%d/%B/%y",
            "%B %d, %y",
            "%d %B %y",
        ]

        # --------------------------------------------------------------------
        # --------------------------------------------------------------------
        self.times = [
            "%H",
            "%I",
            "%H:%M",
            "%H:%M:%S",
            "%H:%M:%S:%f",
            "%H:%M %p",
            "%H:%M:%S %p",
            "%H:%M:%S:%f %p",
            "%I:%M",
            "%I:%M %p",
            "%I:%M:%S",
            "%I:%M:%S %p",
            "%I:%M:%S:%f",
            "%I:%M:%S:%f %p",
            "%H:%M:%S %z",
            "%H:%M:%S %Z",
            "%I:%M %p %z",
            "%I:%M %p %Z",
            "%H:%M:%S:%f %z",
            "%H:%M:%S:%f %Z",
            "%I:%M:%S %p %z",
            "%I:%M:%S %p %Z",
            "%H %p",
            "%I %p",
            "%H:%M:%S:%f %p %z",
            "%H:%M:%S:%f %p %Z",
            "%I:%M:%S:%f %p %z",
            "%I:%M:%S:%f %p %Z",
            "%H%M%S",
            "%H:%M:%S%z",
            "%H:%M:%SZ",
            "%H:%M:%S.%f",
            "%H:%M:%S.%f%z",
            "%H:%M:%S",
            "%z",
            "%Z",
        ]

        # --------------------------------------------------------------------
        # --------------------------------------------------------------------
        self.unique = [
            "%A the %dth of %B, %Y",
            "%A",
            "%a",
            "%A, %d %B %Y",
            "%Y, %b %d",
            "%B %d",
            "%B %d, %Y",
            "%b %d, %Y",
            "%b",
            "%B",
            "%B, %Y",
            "%b. %d, %Y",
            "%d %B",
            "%d %B, %Y",
            "%d of %B, %Y",
            "%d-%b-%y",
            "%d",
            "%dth %B %Y",
            "%dth of %B %Y",
            "%dth of %B, %Y",
            "%H",
            "%I",
            "%m-%Y-%d",
            "%m-%Y",
            "%m",
            "%M",
            "%m/%Y",
            "%m/%Y/%d",
            "%Y %B",
            "%Y Q%q",
            "%Y-%j",
            "%Y-%m",
            "%y",
            "%Y",
            "%Y, %B %d",
            "%Y.%m",
            "%Y/%m",
            "%Y-W%U-%w",
            "%Y-W%V-%u",
            "%a, %d %b %Y",
            "%b %d %y",
            "%b-%d-%y",
            "%b-%Y-%d",
            "%b.%Y-%d",
            "%d %b, %Y",
            "%d %B, %y",
            "%d-%Y.%m",
            "%d-%Y/%m",
            "%d.%Y-%m",
            "%d/%Y-%m",
            "%d/%Y.%m",
            "%m.%Y-%d",
            "%m.%Y/%d",
            "%m/%Y-%d",
            "on %B %d, %Y",
            "%B %dth, %Y",
            "%d-%b-%Y %Z",
        ]

        # --------------------------------------------------------------------
        # --------------------------------------------------------------------
        self.all_formats = self.dates + self.times + self.unique
        self.precomputed = self._precompute_with_separators()

    def _precompute_with_separators(self):
        """Generates format variations using different separators (`/`, `.`, `-`, ` `, `""`)."""
        separators = ["/", ".", "-", " ", ""]
        result = set(self.all_formats)
        for fmt in self.all_formats:
            for sep in separators:
                result.add(fmt.replace("/", sep))
        return list(result)

    def Dates(self):
        return self.dates

    def Times(self):
        return self.times

    def Unique(self):
        return self.unique

    def All(self):
        return self.all_formats

    def Precomputed(self):
        return self.precomputed


_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{8}")
_ISO_DATETIME_START = re.compile(r"(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{8})T[0-9]", re.IGNORECASE)
_NUMERIC_DATE = re.compile(r"([0-9]{1,4})([/ .-])([0-9]{1,4})(?:([/ .-])([0-9]{1,4}))?")
_NAMED_PARTIAL_DATE = ("%B %d", "%d %B", "%b %d", "%d %b")
_YEAR_DIRECTIVES = {"%Y", "%y", "%G"}


def _date_directives(fmt):
    return set(re.findall(r"%%|%[A-Za-z]", fmt))


def _has_year(fmt):
    return bool(_date_directives(fmt) & _YEAR_DIRECTIVES)


def _is_partial_calendar_format(fmt):
    fields = _date_directives(fmt)
    return not fields & _YEAR_DIRECTIVES and bool(fields & {"%m", "%b", "%B", "%d", "%j"})


def _read_date(text, fmt, year=None):
    if year is not None or "%d" in fmt:
        fields = _date_directives(fmt)
        if not fields & _YEAR_DIRECTIVES and (year is not None or "%d" in fields):
            # Make strptime's historical default explicit when no year was selected.
            year = 1900 if year is None else year
            return dt.strptime(f"{text}|{year:04d}", fmt + "|%Y")
    return dt.strptime(text, fmt)


def _parse_input_date(text, fmt, options, default_year=None):
    if options.numeric_policy or options.reference_date is not None:
        text = " ".join(text.split())
    if options.reference_date is not None:
        default_year = options.reference_date.year
    year = default_year if options.missing_year == "legacy" else None
    if _is_partial_calendar_format(fmt):
        year = _year_for_partial_date(options, default_year, text)
    try:
        return _read_date(text, fmt, year)
    except ValueError as exc:
        if year is not None and not _has_year(fmt):
            raise DateParseError(f"{text!r} is not a valid date in {year}.") from exc
        raise


def _numeric_date_format(text, options):
    if _ISO_DATE.fullmatch(text):
        # Fixed slices avoid strptime accepting variable-width numeric fields.
        digits = text.replace("-", "")
        try:
            dt(int(digits[:4]), int(digits[4:6]), int(digits[6:]))
        except ValueError as exc:
            raise DateParseError(f"Invalid ISO date {text!r}.") from exc
        return "%Y-%m-%d" if "-" in text else "%Y%m%d"
    match = _NUMERIC_DATE.fullmatch(text)
    if match is None:
        return None

    first, first_sep, second, second_sep, third = match.groups()
    two_fields = third is None
    values = (first, second) if two_fields else (first, second, third)
    if two_fields and any(len(value) > 2 for value in values):
        # Leave year/month and month/year forms to the existing detector.
        return None
    year = _year_for_partial_date(options, 2000, text) if two_fields else None
    codes = {"M": "%m", "D": "%d", "Y": "%Y"}
    formats = {}
    orders = (options.order,) if options.order else _DATE_ORDERS
    for order in orders:
        layout = order.replace("Y", "") if two_fields else order
        year_width = 4 if two_fields else len(values[order.index("Y")])
        if year_width not in (2, 4) or any(len(v) > 2 for v, field in zip(values, layout) if field != "Y"):
            continue
        fields = ["%y" if field == "Y" and year_width == 2 else codes[field] for field in layout]
        fmt = fields[0] + first_sep + fields[1]
        if not two_fields:
            fmt += second_sep + fields[2]
        try:
            parsed = _read_date(text, fmt, year)
        except ValueError:
            continue
        formats.setdefault(parsed.date(), fmt)

    if not formats:
        msg = f"Invalid date {text!r} for {options.order} order." if options.order else f"Invalid date {text!r}."
        raise DateParseError(msg)
    if len(formats) > 1 and options.ambiguity == "raise":
        raise AmbiguousDateError(text, formats)
    return next(iter(formats.values()))


def _is_explicit_numeric_date(text):
    return bool(_ISO_DATE.fullmatch(text) or _NUMERIC_DATE.fullmatch(text))


class DateFormatFinder:
    """Detect strptime-compatible date and time formats."""

    def __init__(self):
        self.formats = DateFormatLibrary()

    def _format_candidates(self, fmt):
        """
        Given a format string, generate a list of candidate formats
        by substituting certain specifiers with their alternatives.
        """
        alternate_map = {
            "%z": "%Z",
            "%Z": "%z",
            "%a": "%A",
            "%A": "%a",
            "%b": "%B",
            "%B": "%b",
            "%y": "%Y",
            "%Y": "%y",
        }
        candidates = [fmt]
        for spec, alt in alternate_map.items():
            for candidate in tuple(candidates):
                if spec in candidate and alt not in candidate:
                    variant = candidate.replace(spec, alt)
                    if variant not in candidates:
                        candidates.append(variant)
        return candidates

    @staticmethod
    def _remove_ordinal_suffixes(date_string):
        pattern = re.compile(r"(\d+)(st|nd|rd|th)", re.IGNORECASE)
        matches = list(pattern.finditer(date_string))
        return pattern.sub(r"\1", date_string), matches[-1][2] if matches else None

    def generate_formats(self, date_str, datetime_formats, partial_year=None):
        """
        Try to parse the date_str using each format candidate.
        For formats with a timezone specifier, try both the given format and its alternative.
        """
        for fmt in datetime_formats:
            for candidate in self._format_candidates(fmt):
                try:
                    year = partial_year if partial_year is not None and _is_partial_calendar_format(candidate) else None
                    _read_date(date_str, candidate, year)
                    return candidate
                except ValueError:
                    continue
        return None

    def try_formats(self, formats, substring, local_seen, partial_year=None):
        """
        Iterates through given formats and attempts to match `substring`.
        Also checks precomputed formats to maximize detection accuracy.
        """
        for fmt in formats:
            if (fmt, substring) in local_seen:
                continue
            result = self.generate_formats(substring, [fmt], partial_year)
            local_seen.add((fmt, substring))
            if result:
                return result
        for fmt in self.formats.Precomputed():
            if (fmt, substring) in local_seen:
                continue
            result = self.generate_formats(substring, [fmt], partial_year)
            local_seen.add((fmt, substring))
            if result:
                return result
        return None

    # The package reuses one finder and the cache retains at most 2,048 entries.
    @lru_cache(maxsize=2048)  # noqa: B019
    def _search_scalar(self, date_string, options):
        """Detect and cache the format for one input and its parsing settings."""
        # Detect yearless February 29 before validating against the supplied year.
        partial_year = 2000 if options.missing_year != "legacy" or options.reference_date is not None else None

        # Handle standalone month abbreviations before searching other formats.
        if len(" ".join(date_string.split())) == 3:
            try:
                month_abbr_to_full = {
                    month[:3].lower(): month
                    for month in [
                        "January",
                        "February",
                        "March",
                        "April",
                        "May",
                        "June",
                        "July",
                        "August",
                        "September",
                        "October",
                        "November",
                        "December",
                    ]
                }
                normalized_month = " ".join(date_string.split()).lower()
                if normalized_month in month_abbr_to_full:
                    return "%b"
            except (AttributeError, TypeError):
                pass

        date_string = " ".join(date_string.split())
        date_string, day_suffix = self._remove_ordinal_suffixes(date_string)

        # Check ISO timestamps before searching heuristic formats.
        try:
            _is_iso = iso8601strptime(date_string)
            if _is_iso:
                return _is_iso
        except (TypeError, ValueError):
            pass
        if options.numeric_policy and _ISO_DATETIME_START.match(date_string):
            raise DateParseError(f"Invalid ISO date or time {date_string!r}.")

        # Remove a trailing named zone during format matching and restore it as a literal.
        tz_pattern = r"\b(" + "|".join(re.escape(tz) for tz in tz_dict) + r")\b\s*$"
        tz_match = re.search(tz_pattern, date_string, re.IGNORECASE)
        tz_literal = None
        if tz_match:
            tz_literal = tz_match.group(1)
            date_string = date_string[: tz_match.start()].rstrip()

        def find_date_format(text):
            if options.numeric_policy:
                fmt = _numeric_date_format(text, options)
                if fmt:
                    return fmt
            if partial_year is not None:
                # Recognize the month and day before legacy month/year heuristics.
                for fmt in _NAMED_PARTIAL_DATE:
                    try:
                        _read_date(text, fmt, partial_year)
                    except ValueError:
                        continue
                    return fmt
            local_seen = set()
            fmt = self.try_formats(self.formats.Dates(), text, local_seen, partial_year)
            return fmt or self.try_formats(self.formats.Unique(), text, local_seen, partial_year)

        # Separate a leading weekday so the date candidates can match the remaining text.
        weekday_format_str = ""
        matched_weekday = None
        matched_sep = ""
        weekday_match = _WEEKDAY_DETECTION_RE.match(date_string)
        if weekday_match:
            matched_weekday = weekday_match.group("weekday")
            matched_sep = weekday_match.group("sep") or ""
            date_string = date_string[weekday_match.end() :].lstrip()

            if len(matched_weekday) <= 3:
                weekday_format_str = "%a"
            else:
                weekday_format_str = "%A"
            if matched_sep:
                weekday_format_str += matched_sep

            # Preserve the spacing after a captured weekday separator, as in Fri, 23-Aug-2024.
            if matched_sep:
                weekday_format_str += " "
        if _get_time_components(date_string):
            date_only = _TIME_DETECTION_RE.sub("", date_string).strip()
            time_matches = [m.group(0) for m in _TIME_DETECTION_RE.finditer(date_string)]
            time_string = " ".join(time_matches).strip()

            date_format = find_date_format(date_only)
            if not date_format:
                raise ValueError("No matching date format found for the date part.")

            ampm_match = re.search(r"(?i)\b(?:AM|PM)\b", time_string)
            if ampm_match:
                # Restrict candidates according to whether the visible hour requires 24-hour time.
                hour_match = re.match(r"\s*(\d{1,2})", time_string)
                if hour_match:
                    hour_val = int(hour_match.group(1))
                    if hour_val < 13:
                        candidate_time_formats = [fmt for fmt in self.formats.Times() if "%p" in fmt and "%I" in fmt]
                    else:
                        candidate_time_formats = [fmt for fmt in self.formats.Times() if "%p" in fmt and "%H" in fmt]
                else:
                    candidate_time_formats = [fmt for fmt in self.formats.Times() if "%p" in fmt and "%I" in fmt]
            else:
                candidate_time_formats = self.formats.Times()

            local_seen_time = set()
            time_format = None
            for fmt in candidate_time_formats:
                if (fmt, time_string) in local_seen_time:
                    continue
                result = self.generate_formats(time_string, [fmt])
                local_seen_time.add((fmt, time_string))
                if result:
                    time_format = result
                    break

            # For AM/PM input, fall back to precomputed 12-hour candidates.
            if not time_format:
                fallback_formats = (
                    [fmt for fmt in self.formats.Precomputed() if "%p" in fmt and "%I" in fmt]
                    if ampm_match
                    else self.formats.Precomputed()
                )
                for fmt in fallback_formats:
                    if (fmt, time_string) in local_seen_time:
                        continue
                    result = self.generate_formats(time_string, [fmt])
                    local_seen_time.add((fmt, time_string))
                    if result:
                        time_format = result
                        break
            if not time_format:
                raise ValueError("No matching time format found for the time part.")

            combined_format = None
            combined_format = f"{date_format} {time_format}"
            if matched_weekday:
                combined_format = weekday_format_str + combined_format

                test_string = matched_weekday + matched_sep
                if matched_sep:
                    test_string += " "
                test_string += date_only
                if time_string:
                    test_string += " " + time_string
                if tz_literal:
                    test_string += " " + tz_literal

                self.generate_formats(test_string.strip(), [combined_format])

            if tz_literal:
                if "%Z" in combined_format:
                    combined_format = combined_format.replace("%Z", tz_literal)
                elif "%z" in combined_format:
                    combined_format = combined_format.replace("%z", tz_literal)
                else:
                    combined_format += " " + tz_literal
                if combined_format:
                    combined_format = " ".join(combined_format.split())

            # Restore a captured ordinal suffix such as `5th`.
            if day_suffix:
                suffix_lower = day_suffix.lower()
                if "%d" in combined_format:
                    combined_format = combined_format.replace("%d", f"%d{suffix_lower}")
            return combined_format

        else:
            date_format = find_date_format(date_string)
            if not date_format:
                raise ValueError("No matching format found for the given date string.")

            final_format = None
            final_format = date_format
            if matched_weekday:
                final_format = weekday_format_str + final_format

                test_string = matched_weekday + matched_sep
                if matched_sep:
                    test_string += " "
                test_string += date_string
                if tz_literal:
                    test_string += " " + tz_literal
                self.generate_formats(test_string.strip(), [final_format])

            if tz_literal:
                if "%Z" in final_format:
                    final_format = final_format.replace("%Z", tz_literal)
                elif "%z" in final_format:
                    final_format = final_format.replace("%z", tz_literal)
                else:
                    final_format += " " + tz_literal

                if final_format:
                    final_format = " ".join(final_format.split())

            # Restore a captured ordinal suffix such as `5th`.
            if day_suffix:
                suffix_lower = day_suffix.lower()
                if "%d" in final_format:
                    final_format = final_format.replace("%d", f"%d{suffix_lower}")

            return final_format

    def search(self, date_input, options=_DEFAULT_SETTINGS):
        """
        Detect one format or map detection over a collection.

        Preserve the container type when possible, including a Series index.
        """
        if isinstance(date_input, str):
            return self._search_scalar(date_input, options)

        if isinstance(date_input, panda.Series):
            original_index = date_input.index
            date_input = date_input.astype(str)
            results = [self._search_scalar(item, options) for item in date_input]
            return panda.Series(results, index=original_index, dtype=object)

        if isinstance(date_input, dict):
            return {k: self._search_scalar(v, options) for k, v in date_input.items()}

        try:
            original_type = type(date_input)
            results = [self._search_scalar(item, options) for item in date_input]
        except TypeError:
            return self._search_scalar(str(date_input), options)

        if isinstance(date_input, list):
            return results
        elif isinstance(date_input, tuple):
            return tuple(results)
        elif isinstance(date_input, set):
            return set(results)
        elif isinstance(date_input, num.ndarray):
            return num.array(results, dtype=object)
        else:
            try:
                return original_type(results)
            except Exception:
                logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
                return results

    @staticmethod
    def clear_cache():
        DateFormatFinder._search_scalar.cache_clear()


DateTimeScan = DateFormatFinder()


__all__ = ["DateTimeScan"]
