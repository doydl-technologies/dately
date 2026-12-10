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

from .arithmetic import timeline
from .temporal_preprocessing import PhraseEngine


def _parse_quantified_time_expression(phrase):
    """
    Processes temporal expressions that include a quantifiable numeric component
    (e.g., "3 days ago", "2 weeks ago"). It extracts the numeric value and verifies
    that the phrase refers to a valid time unit.

    If the phrase is correctly structured, the function returns a list containing
    the extracted number and the associated time unit. Otherwise, it returns None.
    """

    # Strip possessive endings before matching unit names, as in "last year’s events".
    phrase = PhraseEngine.temporal_inflect.remove_possessive_ownership(phrase)

    # Normalize supported units without a quantity, such as "week ago", to a count of one.
    _patterns = (
        [[unit, "ago"] for unit in sorted({unit for unit in timeline.time_units if unit != "half"}.union({"weekend"}))]
        + [
            [unit, "ago"]
            for unit in [str(f) for f in list(timeline.days) if f not in ["day", "days"] and not str(f).isdigit()]
        ]
        +
        # Seasons use the same implicit count as weekdays.
        [[unit, "ago"] for unit in list(set(timeline.seasons.list))]
        + [[unit, "ago"] for unit in ["q1", "q2", "q3", "q4"]]
    )
    if PhraseEngine.match.lexical(phrase, lexical_match=_patterns, token_index=[0, 1], exact=True):
        phrase = PhraseEngine.sub.any(
            phrase, replacements={" ".join(p): f"1 {' '.join(p)}" for p in _patterns}, prefix=False, return_tokens=False
        )

    # Treat the indefinite article in "a month ago" as a count of one.
    _updated_patterns = [["a"] + x[:] for x in _patterns]
    if PhraseEngine.match.lexical(phrase, lexical_match=_updated_patterns, token_index=[0, 1], exact=True):
        phrase = PhraseEngine.sub.any(
            phrase,
            replacements={
                " ".join(p): "1 " + " ".join(p[1:]) if p[0] == "a" else " ".join(p) for p in _updated_patterns
            },
            prefix=True,
            return_tokens=False,
        )

    # Discard precision modifiers such as "roughly" and "exactly" before parsing the quantity.
    if PhraseEngine.match.lexical(
        phrase, lexical_match=[["roughly"], ["about"], ["exactly"]], token_index=0, exact=False
    ):
        phrase = PhraseEngine.sub.any(
            phrase, replacements={"exactly": "", "about": "", "roughly": ""}, prefix=True, return_tokens=False
        )

    phrase_tokenized = PhraseEngine.normalize(
        phrase,
        prefix_replace=None,
        remove_article=["a", "the"],
        singularize=True,
        replacements={"couple of": "couple", "a couple": "couple"},
    )

    if not phrase_tokenized:
        return None

    # Reserve this parser for offsets using "ago".
    if "ago" not in phrase_tokenized:
        return None

    if len(phrase_tokenized) == 1 and phrase_tokenized[0] in ["today", "yesterday", "tomorrow"]:
        return phrase_tokenized

    # Sample a concrete count from the configured range for a vague quantifier.
    phrase_tokenized = PhraseEngine.sub.approximate_words(phrase_tokenized, 0, return_tokens=True)

    if not PhraseEngine.numbers.num_type(phrase_tokenized[0]) and phrase_tokenized[0] not in timeline.quarters.list:
        return None

    quantifiable_number = (
        PhraseEngine.numbers.to_type(phrase_tokenized[0], target="cardinalNumber", as_str=True)
        if PhraseEngine.numbers.num_type(phrase_tokenized[0])
        else None
    )
    if quantifiable_number:
        phrase_tokenized[0] = quantifiable_number

    if not quantifiable_number and phrase_tokenized[0] not in timeline.quarters.list:
        return None

    if phrase_tokenized and phrase_tokenized[-1].lower() == "ago" and phrase_tokenized == ["1", "day", "ago"]:
        return ["yesterday"]

    tokens = [token.lower() for token in phrase_tokenized]
    return tokens if tokens else None


__all__ = ["_parse_quantified_time_expression"]
