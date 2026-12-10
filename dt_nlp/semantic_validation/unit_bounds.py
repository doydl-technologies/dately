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

"""
Validate ordinal positions and quantities against calendar-unit bounds.

The bounds reject impossible requests such as a 55th day of a month.
The resolver evaluates the exact range for a particular date.
"""

import logging

from ..arithmetic import numbers
from ..temporal_core.temporal_units import normalize_named_unit
from ..temporal_preprocessing import PhraseEngine

unitContextMaxBounds = {
    # Core units
    ("day", "week"): 7,
    ("weekday", "week"): 5,
    ("weekend", "week"): 2,
    ("day", "month"): 31,
    ("day", "year"): 366,
    ("weekday", "month"): 23,
    ("weekday", "year"): 262,
    ("week", "month"): 5,
    ("week", "year"): 53,
    ("month", "year"): 12,
    ("quarter", "year"): 4,
    ("season", "year"): 4,
    ("day", "quarter"): 92,
    ("day", "season"): 92,
    ("weekday", "quarter"): 66,
    ("weekday", "season"): 66,
    ("week", "quarter"): 14,
    ("week", "season"): 14,
    ("month", "quarter"): 3,
    ("month", "season"): 3,
    # Specific months — leap-safe
    ("day", "january"): 31,
    ("day", "february"): 29,
    ("day", "march"): 31,
    ("day", "april"): 30,
    ("day", "may"): 31,
    ("day", "june"): 30,
    ("day", "july"): 31,
    ("day", "august"): 31,
    ("day", "september"): 30,
    ("day", "october"): 31,
    ("day", "november"): 30,
    ("day", "december"): 31,
    ("day", "jan"): 31,
    ("day", "feb"): 29,
    ("day", "mar"): 31,
    ("day", "apr"): 30,
    ("day", "jun"): 30,
    ("day", "jul"): 31,
    ("day", "aug"): 31,
    ("day", "sep"): 30,
    ("day", "oct"): 31,
    ("day", "nov"): 30,
    ("day", "dec"): 31,
    ("month", "q1"): 3,
    ("month", "q2"): 3,
    ("month", "q3"): 3,
    ("month", "q4"): 3,
    ("week", "q1"): 14,
    ("week", "q2"): 14,
    ("week", "q3"): 14,
    ("week", "q4"): 14,
    ("weekday", "q1"): 66,
    ("weekday", "q2"): 66,
    ("weekday", "q3"): 66,
    ("weekday", "q4"): 66,
    ("day", "q1"): 92,
    ("day", "q2"): 92,
    ("day", "q3"): 92,
    ("day", "q4"): 92,
    ("month", "spring"): 3,
    ("month", "summer"): 3,
    ("month", "fall"): 3,
    ("month", "autumn"): 3,
    ("month", "winter"): 3,
    # Weekday of month
    ("monday", "month"): 5,
    ("tuesday", "month"): 5,
    ("wednesday", "month"): 5,
    ("thursday", "month"): 5,
    ("friday", "month"): 5,
    ("saturday", "month"): 5,
    ("sunday", "month"): 5,
    # Weekday of quarter
    ("monday", "quarter"): 14,
    ("tuesday", "quarter"): 14,
    ("wednesday", "quarter"): 14,
    ("thursday", "quarter"): 14,
    ("friday", "quarter"): 14,
    ("saturday", "quarter"): 14,
    ("sunday", "quarter"): 14,
    # Weekday of season (same as quarter)
    ("monday", "season"): 14,
    ("tuesday", "season"): 14,
    ("wednesday", "season"): 14,
    ("thursday", "season"): 14,
    ("friday", "season"): 14,
    ("saturday", "season"): 14,
    ("sunday", "season"): 14,
    # Weekday of year (based on max 53 weeks)
    ("monday", "year"): 53,
    ("tuesday", "year"): 53,
    ("wednesday", "year"): 53,
    ("thursday", "year"): 53,
    ("friday", "year"): 53,
    ("saturday", "year"): 53,
    ("sunday", "year"): 53,
    # Weekday of month
    ("mon", "month"): 5,
    ("tue", "month"): 5,
    ("wed", "month"): 5,
    ("thu", "month"): 5,
    ("fri", "month"): 5,
    ("sat", "month"): 5,
    ("sun", "month"): 5,
    # Weekday of quarter
    ("mon", "quarter"): 14,
    ("tue", "quarter"): 14,
    ("wed", "quarter"): 14,
    ("thu", "quarter"): 14,
    ("fri", "quarter"): 14,
    ("sat", "quarter"): 14,
    ("sun", "quarter"): 14,
    # Weekday of season (same as quarter)
    ("mon", "season"): 14,
    ("tue", "season"): 14,
    ("wed", "season"): 14,
    ("thu", "season"): 14,
    ("fri", "season"): 14,
    ("sat", "season"): 14,
    ("sun", "season"): 14,
    # Weekday of year (based on max 53 weeks)
    ("mon", "year"): 53,
    ("tue", "year"): 53,
    ("wed", "year"): 53,
    ("thu", "year"): 53,
    ("fri", "year"): 53,
    ("sat", "year"): 53,
    ("sun", "year"): 53,
    # Days in a weekend
    ("day", "weekend"): 2,
    ("weekday", "weekend"): 0,
}

rangeContextMaxBounds = {
    # days
    ("day", "week"): 7,
    ("day", "month"): 31,
    ("day", "quarter"): 92,
    ("day", "year"): 366,
    # weeks
    ("week", "month"): 5,
    ("week", "quarter"): 14,
    ("week", "year"): 53,
    # months
    ("month", "quarter"): 3,
    ("month", "season"): 3,
    ("month", "year"): 12,
    # quarters
    ("quarter", "year"): 4,
}

FILLER_WORDS = {"this", "the"}
DIRECTIONAL = {"last", "next"}


def extract_ordinal(token):
    """Return 55 for '55th', 3 for 'third', else None."""
    try:
        if numbers.num_type(token) == "ordinalNumber":
            return int(numbers.to_type(token, "cardinalNumber"))
    except Exception:
        logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
    return None


def extract_cardinal(token):
    """
    Returns 8 for '8', 'eight'; 3 for 'three', else None.
    """
    try:
        if numbers.num_type(token) in {"cardinalNumber", "cardinalWord"}:
            return int(numbers.to_type(token, "cardinalNumber"))
    except Exception:
        logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
    return None


def is_within_unit_bounds(contained_unit, container_unit, ordinal):
    """
    Checks if an ordinal index (e.g. '55th') is valid for the given containment pair.
    """
    key = (contained_unit.lower(), container_unit.lower())
    max_allowed = unitContextMaxBounds.get(key)

    if max_allowed is None:
        return True, "No upper bound defined for this unit pair"

    if ordinal <= max_allowed:
        return True, f"{ordinal} is within bounds for {contained_unit} of {container_unit} (max {max_allowed})"
    else:
        return False, f"{ordinal} exceeds max bound for {contained_unit} of {container_unit} (max {max_allowed})"


def validate_bounds(structure_result, original_tokens):
    """
    Inspect a structure‑validator result and decide whether the phrase
    violates any numeric bounds. Returns (is_ok, reason).
    """
    if structure_result["structure"] not in {"containment", "compound"}:
        return True, "Bound check skipped — structure does not involve ordinal containment"

    parts = structure_result.get("parts", {})
    contained = parts.get("contained")
    container = parts.get("anchor")  # anchor == container in compound output
    ordinal_val = extract_ordinal(original_tokens[0]) if original_tokens else None

    # If no ordinal present (e.g., 'day of april'), nothing to bound‑check.
    if ordinal_val is None:
        return True, "No ordinal index detected — bounds check not applicable"

    # Partial dates require deriving the container from their parsed components.
    try:
        if PhraseEngine.is_partial_date([container], include_year=True, return_val=False):
            parts = PhraseEngine.is_partial_date([container], include_year=True, return_val=True)
            container_unit = "day" if parts.get("day") else "month"
        else:
            container_unit = normalize_named_unit(container)
        contained_unit = normalize_named_unit(contained)
    except Exception as e:
        logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
        return False, f"Normalization error: {e}"

    is_ok, reason = is_within_unit_bounds(contained_unit, container_unit, ordinal_val)
    return is_ok, reason


def validate_range_bounds(tokens):
    """
    Validate expressions like
      "last 8 weeks of month",
      "next 3 days this quarter",
      "last 8 week month"
    Returns (ok: bool, reason: str).
    """
    t = [x.lower() for x in tokens]

    if len(t) < 3 or t[0] not in DIRECTIONAL:
        return True, "Not a directional span expression"

    try:
        count = int(numbers.to_type(t[1], "cardinalNumber"))
    except Exception:
        logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
        return True, "No cardinal span detected"

    raw_unit = t[2]
    try:
        span_unit = normalize_named_unit(raw_unit)
    except ValueError:
        return True, "Cannot normalize span unit"

    # Find the scope after "of", or use the last meaningful token when "of" is omitted.
    if "of" in t:
        idx = t.index("of") + 1
    else:
        idx = 3

    while idx < len(t) and t[idx] in FILLER_WORDS:
        idx += 1

    if idx >= len(t):
        return True, "No container found for range expression"

    try:
        container_unit = normalize_named_unit(t[idx])
    except ValueError:
        return True, "Cannot normalize container unit"

    max_allowed = rangeContextMaxBounds.get((span_unit, container_unit))
    if max_allowed is None:
        return True, "No max span defined for this unit pair"

    if count <= max_allowed:
        return True, f"{count} is within bounds for {span_unit}s of {container_unit} (max {max_allowed})"
    else:
        return False, f"{count} exceeds max span for {span_unit}s of {container_unit} (max {max_allowed})"
