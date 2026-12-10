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
Recognize the grammatical structures used by temporal expressions.

These classifiers identify containment, anchoring, intersection, compound,
and relative forms. Semantic validation checks calendar bounds separately.
"""

import logging

from ..arithmetic import numbers
from ..temporal_core.temporal_units import (
    _unit_map,
    base_unit_map,
    global_rank,
    is_valid_containment_with_partial,
    named_units,
    normalize_named_unit,
)
from ..temporal_preprocessing import PhraseEngine

# Containment nests a finer unit within a coarser one, as in "week of April".

temporal_units = {
    "day_of_month": {"dimension": "monthly_position", "rank": 1},
    "day_of_week": {"dimension": "weekly_cycle", "rank": 1},
    "week_of_month": {"dimension": "monthly_cycle", "rank": 2},
    "week_of_year": {"dimension": "annual_week", "rank": 3},
    "month": {"dimension": "annual_structure", "rank": 4},
    "quarter": {"dimension": "annual_structure", "rank": 5},
    "season": {"dimension": "annual_structure", "rank": 6},
    "half_year": {"dimension": "multiannual", "rank": 7},
    "year": {"dimension": "chronological", "rank": 8},
}


def extract_containment_parts(tokens):
    """
    Extracts (contained, container) from a containment phrase like:
    ['9th', 'day', 'of', 'week'] → ('day', 'week')
    """
    if "of" not in tokens:
        return None

    idx = tokens.index("of")
    if idx < 1 or idx >= len(tokens) - 1:
        return None

    contained = tokens[idx - 1]
    container = tokens[idx + 1]
    return contained, container


def _is_hierarchy_correct(smaller, larger):
    """
    Returns True if `smaller` is strictly finer‐grained than `larger`,
    i.e. rank(smaller) < rank(larger).
    """

    def normalize(token):
        """
        Turn any string like "day", "march", "friday", "month" into one of
        the base units: "day", "week", "month", "quarter", or "year".
        """
        t = token.strip().lower()
        if t in global_rank:
            return t
        if t in named_units:
            unit_key, _ = named_units[t]
            return base_unit_map[unit_key]
        if t in temporal_units:
            return base_unit_map[t]
        raise ValueError(f"Unknown time unit: {token!r}")

    b1 = normalize(smaller)
    b2 = normalize(larger)
    return global_rank[b1] < global_rank[b2]


def is_containment_structure(tokens):
    """
    Returns True if `tokens` form a pure containment phrase:
      <smaller_unit> of <larger_unit>
    """
    if "of" not in tokens:
        return False

    idx = tokens.index("of")
    if idx < 1 or idx >= len(tokens) - 1:
        return False

    # Avoid misclassifying compound phrases ("... of next month")
    if tokens[idx + 1] in {"from", "starting from", "next", "last", "this"}:
        return False

    contained_tok = tokens[idx - 1]
    container_tok = tokens[idx + 1]

    try:
        contained_base = normalize_named_unit(contained_tok)
        container_base = normalize_named_unit(container_tok)
    except ValueError:
        return False

    return _is_hierarchy_correct(contained_base, container_base)


# Anchoring pairs a modifier with an allowed unit, as in "next week".

anchor_modifier_valid_units = {
    "next": {"day", "week", "month", "quarter", "year"},
    "last": {"day", "week", "month", "quarter", "year"},
    "this": {"day", "week", "month", "quarter", "year", "season"},
    "from": {"month", "quarter", "year"},  # often used in ranges
    "starting from": {"month", "quarter", "year"},  # range anchor
}


def _normalize_anchor(token):
    """
    Take either:
      - A raw named unit ("march", "q2", "friday", "summer")
      - A base unit       ("day", "week", "month", "quarter", "year")
    Return the normalized base unit.
    """
    t = token.strip().lower()
    if (
        t
        in anchor_modifier_valid_units["next"]
        | anchor_modifier_valid_units["last"]
        | anchor_modifier_valid_units["this"]
        | anchor_modifier_valid_units["from"]
        | anchor_modifier_valid_units["starting from"]
    ):
        return t
    if t in named_units:
        unit_key, _ = named_units[t]
        return base_unit_map[unit_key]
    raise ValueError(f"Cannot normalize anchor token: {token!r}")


def is_valid_anchor(modifier, token):
    """
    Accepts either a named unit ("march") *or* a full partial date ("april 2023")
    and decides if the modifier can apply.
    """
    mod = modifier.lower()

    if PhraseEngine.is_partial_date([token], include_year=True, return_val=False):
        parts = PhraseEngine.is_partial_date([token], include_year=True, return_val=True)
        if "day" in parts:
            base = "day"
        elif "month" in parts and "year" in parts:
            base = "month"
        else:
            base = "year"

        valid_targets = anchor_modifier_valid_units.get(mod, set())
        return base in valid_targets

    base = _normalize_anchor(token)
    valid_units = anchor_modifier_valid_units.get(mod, set())
    return base in valid_units


def parse_anchoring_range(phrase):
    def normalize_unit(token):
        t = token.strip().lower()
        if t in _unit_map:
            return _unit_map[t]
        raise ValueError(f"Unknown unit: {token!r}")

    tokens = phrase.strip().lower().split()

    if not tokens or tokens[0] not in set(anchor_modifier_valid_units.keys()):
        return None

    modifier = tokens[0]
    count = 1
    unit_token = None

    if len(tokens) >= 3 and numbers.num_type(tokens[1]) in {"cardinalNumber", "cardinalWord"}:
        count = int(numbers.to_type(tokens[1], target="cardinalNumber"))
        unit_token = tokens[2]
    elif len(tokens) >= 2:
        unit_token = tokens[1]
    else:
        return None

    try:
        unit = normalize_unit(unit_token)
    except ValueError:
        return None

    return {"structure": "anchoring_range", "modifier": modifier, "count": count, "unit": unit}


def is_anchoring_structure(tokens):
    return tokens and tokens[0] in set(anchor_modifier_valid_units.keys())


# Intersection combines compatible units, as in "April 5" or "Q2 2023".

intersection_pairs = {
    "day": {"week", "month", "quarter", "year"},
    "week": {"month", "quarter", "year"},
    "month": {"quarter", "year"},
    "quarter": {"year"},
    # Direct season and half-year support before normalization to broader units:
    "season": {"month", "quarter", "year"},
    "half_year": {"month", "quarter", "year"},
}


illegal_intersection_pairs = {
    # same-level units
    ("day", "day"),
    ("week", "week"),
    ("month", "month"),
    ("quarter", "quarter"),
    ("year", "year"),
    # fuzzy or redundant overlaps
    ("season", "season"),
    ("half_year", "half_year"),
    ("quarter", "season"),
    ("week", "week_of_month"),
    ("week", "week_of_year"),
}


def _can_intersect_units(token_a, token_b, include_illegal=True):
    """
    True if their normalized base units are allowed to intersect.
    Same-unit intersections (e.g. "Tuesday and Friday") are allowed too.
    """
    ua = normalize_named_unit(token_a)
    ub = normalize_named_unit(token_b)
    if include_illegal and ((ua, ub) in illegal_intersection_pairs or (ub, ua) in illegal_intersection_pairs):
        return False
    if ua == ub:
        return True
    return ub in intersection_pairs.get(ua, set()) or ua in intersection_pairs.get(ub, set())


def _parse_intersection_structure(token_a, token_b):
    """
    If token_a and token_b form a valid intersection, return a dict,
    otherwise return None.
    """
    try:
        if _can_intersect_units(token_a, token_b):
            return {
                "structure": "intersection",
                "token_1": token_a,
                "token_2": token_b,
                "normalized": (normalize_named_unit(token_a), normalize_named_unit(token_b)),
            }
    except ValueError:
        pass
    return None


def _parse_intersection_phrase(phrase):
    """
    Parses a phrase and returns intersection structure if valid,
    otherwise None.
    """
    phrase = phrase.strip().lower().replace(",", "")
    if " in " in phrase:
        a, b = phrase.split(" in ", 1)
    else:
        parts = phrase.split()
        if len(parts) == 2:
            a, b = parts
        else:
            return None
    return _parse_intersection_structure(a, b)


def is_intersection_structure(tokens):
    if len(tokens) == 2:
        return _parse_intersection_structure(tokens[0], tokens[1]) is not None
    if "in" in tokens and len(tokens) == 3:
        idx = tokens.index("in")
        return _parse_intersection_structure(tokens[idx - 1], tokens[idx + 1]) is not None
    return False


# Compound expressions combine containment and anchoring, as in "second Friday of next month".


def extract_compound_parts(tokens):
    if "of" not in tokens:
        return None

    idx = tokens.index("of")
    left = tokens[:idx]
    right = tokens[idx + 1 :]

    if not left or not right:
        return None

    modifier = None
    if right[0] in {"from", "starting from", "next", "last", "this"}:
        modifier = right[0]
        anchor_token = right[1] if len(right) > 1 else None
    else:
        anchor_token = right[0]

    contained_token = left[-1]
    return contained_token, anchor_token, modifier


def validate_compound_structure(contained_token, anchor_token, modifier=None):
    """
    Validates a compound structure like:
        <contained> of <modifier> <anchor>
    Includes support for partial date containers.
    """
    try:
        contained_unit = normalize_named_unit(contained_token)

        if PhraseEngine.is_partial_date([anchor_token], include_year=True, return_val=False):
            if not is_valid_containment_with_partial([anchor_token]):
                return False, "Partial date not a valid container"
            parts = PhraseEngine.is_partial_date([anchor_token], include_year=True, return_val=True)
            container_unit = "day" if parts.get("day") else "month"
        else:
            container_unit = _normalize_anchor(anchor_token)

        if not _is_hierarchy_correct(contained_unit, container_unit):
            return False, "Invalid containment: unit does not fit in anchor"

        if modifier and not is_valid_anchor(modifier, anchor_token):
            return False, "Invalid modifier for this anchor"

        return True, "Valid compound structure"

    except Exception as e:
        logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
        return False, f"Validation error: {e}"


def is_compound_structure(tokens):
    if "of" not in tokens:
        return False
    idx = tokens.index("of")
    right = tokens[idx + 1 :] if idx + 1 < len(tokens) else []
    return bool(right and right[0] in set(anchor_modifier_valid_units.keys()))


# Relative expressions describe offsets or spans, as in "2 days ago" and "next 5 weeks".

relative_modifiers = {"ago", "from now", "before", "after", "prior to"}


def parse_relative_structure(tokens):
    """
    Parse relative expressions like:
      - "3 days ago"
      - "2 weeks from now"
      - "5 months before March"

    Returns:
      {
        "unit": "day",
        "offset": -3
      }
    """
    joined = " ".join(tokens).lower()
    unit = None
    count = 1
    direction = 1

    if "ago" in joined:
        direction = -1
    elif "from now" in joined or "after" in joined:
        direction = 1
    elif "before" in joined or "prior to" in joined:
        direction = -1

    for i, tok in enumerate(tokens):
        try:
            if numbers.num_type(tok) in {"cardinalNumber", "cardinalWord"}:
                count = int(numbers.to_type(tok, "cardinalNumber"))
                if i + 1 < len(tokens):
                    unit_candidate = tokens[i + 1].lower()
                    unit = normalize_named_unit(unit_candidate)
                    break
        except Exception:
            logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
            continue

    if not unit:
        return None

    return {"unit": unit, "offset": direction * count}


def is_relative_structure(tokens):
    joined = " ".join(tokens).lower()
    return any(mod in joined for mod in relative_modifiers)
