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
Correct temporal vocabulary using edit distance and prefix-weighted similarity.

Normalize compound number words before matching. Configuration controls
whether recognized ordinals and bare numerals can be corrected.
"""

import re

import numbr

# ──────────────────────────────────────────────────────────────────────────────────────
# ──────────────────────────────────────────────────────────────────────────────────────
CANONICAL_TEMPORAL_TERMS = {
    # ─ Absolute time units ─
    "day",
    "days",
    "day's",
    "days'",
    "week",
    "weeks",
    "week's",
    "weeks'",
    "month",
    "months",
    "month's",
    "months'",
    "quarter",
    "quarters",
    "quarter's",
    "quarters'",
    "season",
    "seasons",
    "season's",
    "seasons'",
    "year",
    "years",
    "year's",
    "years'",
    "half",
    # ─ Weekdays ─
    "sunday",
    "mondays",
    "monday",
    "sundays",
    "tuesday",
    "tuesdays",
    "wednesday",
    "wednesdays",
    "thursday",
    "thursdays",
    "friday",
    "fridays",
    "saturday",
    "saturdays",
    "weekday",
    "weekdays",
    "weekday's",
    "weekdays'",
    "weekend",
    "weekends",
    "weekend's",
    "weekends'",
    # ─ Months ─
    "january",
    "januarys",
    "januaries",
    "january's",
    "januarys'",
    "januaries'",
    "february",
    "februarys",
    "februaries",
    "february's",
    "februarys'",
    "februaries'",
    "march",
    "marches",
    "march's",
    "marches'",
    "april",
    "aprils",
    "april's",
    "aprils'",
    "may",
    "mays",
    "may's",
    "mays'",
    "june",
    "junes",
    "june's",
    "junes'",
    "july",
    "julys",
    "julies",
    "july's",
    "julys'",
    "august",
    "augusts",
    "august's",
    "augusts'",
    "september",
    "septembers",
    "september's",
    "septembers'",
    "october",
    "octobers",
    "october's",
    "octobers'",
    "november",
    "novembers",
    "november's",
    "novembers'",
    "december",
    "decembers",
    "december's",
    "decembers'",
    # ─ Quarters ─
    "q1",
    "q2",
    "q3",
    "q4",
    # ─ Seasons ─
    "spring",
    "springs",
    "spring's",
    "springs'",
    "summer",
    "summers",
    "summer's",
    "summers'",
    "fall",
    "falls",
    "fall's",
    "falls'",
    "winter",
    "winters",
    "winter's",
    "winters'",
    "autumn",
    "autumns",
    "autumn's",
    "autumns'",
    # ─ Relative day references ─
    "today",
    "todays",
    "today's",
    "tomorrow",
    "tomorrows",
    "tomorrow's",
    "yesterday",
    "yesterdays",
    "yesterday's",
    # ─ Temporal modifiers ─
    "start",
    "starting",
    "middle",
    "end",
    "of",
    "this",
    "next",
    "last",
    "from",
    "previous",
    "in",
    "on",
    # ─ Durational markers ─
    "ago",
}


def _to_ordinal_words(day):
    """
    Converts a numeric day value into its corresponding ordinal word form (e.g., 1 -> "first").
    """
    try:
        day_int = int(day)
    except (ValueError, TypeError):
        return None

    word = numbr.intToOrdinalWords(day_int)
    if not word:
        return None

    return word


def _to_ordinal_number(day):
    """
    Converts a numeric day value into its ordinal number form (e.g., 1 -> "1st").
    """
    try:
        day_int = int(day)
    except (ValueError, TypeError):
        return None

    suffix = numbr.ordinalSuffix(day_int)
    if not suffix:
        return None

    return f"{day_int}{suffix}"


def _hyphenate_word_numbers(text):
    """
    Converts compound cardinal number phrases into hyphenated form.
    """
    # Hyphenate compound number words so they match the vocabulary.
    pattern = (
        r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\s(one|two|three|four|five|six|seven|eight|nine)\b"
    )
    return re.sub(pattern, r"\1-\2", text, flags=re.IGNORECASE)


def _is_cardinal(token):
    """
    Checks whether a token is a cardinal number (i.e. an integer).

    Used to identify tokens like "1", "12", or "365"
    that represent whole numeric quantities in temporal expressions.
    """
    return token.isdigit()


def expand_dates(monthnames, terms):
    """
    Expands date expressions in the form of "<month> <day>" (e.g., "apr 05") into
    both ordinal number (e.g., "apr 5th") and ordinal word (e.g., "apr fifth") forms.
    """

    def _extract_mmdd(terms):
        month_pattern = r"\b(" + "|".join(monthnames.keys()) + r")\s0*(\d{1,2})\b"

        # Match month name or abbreviation followed by space and a day (with or without leading zero)
        raw_date_terms = sorted([term for term in terms if re.fullmatch(month_pattern, term, re.IGNORECASE)])
        return raw_date_terms

    date_terms = _extract_mmdd(terms)
    transformed_dates = []

    for date in date_terms:
        parts = date.split()
        if len(parts) != 2:
            continue

        month = parts[0]
        day_part = parts[1]

        ordinal_number = _to_ordinal_number(day_part)
        if ordinal_number:
            transformed_dates.append(f"{month} {ordinal_number}")

        ordinal_words = _to_ordinal_words(day_part)
        if ordinal_words:
            transformed_dates.append(f"{month} {ordinal_words}")

    return transformed_dates


# ───────────────────────────────────────────────────────────────────────────────────────────
# Store canonical partial dates as lowercase month names and two-digit days.
# ───────────────────────────────────────────────────────────────────────────────────────────

# Days in each month (leap year variant for February)
_MONTH_DAYS = {
    "january": 31,
    "jan": 31,
    "february": 29,
    "feb": 29,
    "march": 31,
    "mar": 31,
    "april": 30,
    "apr": 30,
    "may": 31,
    "june": 30,
    "jun": 30,
    "july": 31,
    "jul": 31,
    "august": 31,
    "aug": 31,
    "september": 30,
    "sep": 30,
    "october": 31,
    "oct": 31,
    "november": 30,
    "nov": 30,
    "december": 31,
    "dec": 31,
}

PARTIAL_DATES = set()
for month, days in _MONTH_DAYS.items():
    for day in range(1, days + 1):
        PARTIAL_DATES.add(f"{month} {day}")
        PARTIAL_DATES.add(f"{month} {day:02}")

CANONICAL_TEMPORAL_TERMS.update(PARTIAL_DATES)
ORDINAL_DATE_TERMS = expand_dates(_MONTH_DAYS, CANONICAL_TEMPORAL_TERMS)

# ────────────────────────────────────────────────────────────────────────────────
# Ordinal vocabulary includes digit suffixes, words, and compounds.
# ────────────────────────────────────────────────────────────────────────────────

NUMERIC_ORDINALS = {f"{i}{numbr.ordinalSuffix(i)}" for i in range(1, 367)}

LEXICAL_ORDINALS = {
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
    "thirteenth",
    "fourteenth",
    "fifteenth",
    "sixteenth",
    "seventeenth",
    "eighteenth",
    "nineteenth",
    "twentieth",
    "thirtieth",
    "fortieth",
    "fiftieth",
    "sixtieth",
    "seventieth",
    "eightieth",
    "ninetieth",
    "hundredth",
    "thousandth",
}

COMPOUND_ORDINAL_WORDS = {
    "twenty-first",
    "twenty-second",
    "twenty-third",
    "twenty-fourth",
    "twenty-fifth",
    "twenty-sixth",
    "twenty-seventh",
    "twenty-eighth",
    "twenty-ninth",
    "thirty-first",
}

ORDINAL_SUFFIX_PATTERN = (
    "first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|"
    "eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|"
    "eighteenth|nineteenth|twentieth|thirtieth|thirty-first"
)

HYPHENATED_ORDINAL_RE = re.compile(
    rf"^(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
    rf"-(?:{ORDINAL_SUFFIX_PATTERN})$"
)

ALL_ORDINALS = NUMERIC_ORDINALS | LEXICAL_ORDINALS | COMPOUND_ORDINAL_WORDS

_SKIP_ORDINAL_CORRECTION = False

if not _SKIP_ORDINAL_CORRECTION:
    CANONICAL_TEMPORAL_TERMS.update(LEXICAL_ORDINALS)
    CANONICAL_TEMPORAL_TERMS.update(COMPOUND_ORDINAL_WORDS)
    CANONICAL_TEMPORAL_TERMS.update(NUMERIC_ORDINALS)
    CANONICAL_TEMPORAL_TERMS.update(ORDINAL_DATE_TERMS)


# ──────────────────────────────────────────────────────────────────────────────
class Levenshtein:
    """
    Compute character edit distance using unit-cost insertions, deletions,
    and substitutions. A transposition counts as multiple edits.
    """

    def __init__(self):
        pass

    def distance(self, a, b):
        # Each cell stores the minimum edits between prefixes using unit costs.
        dp = [[i + j if i * j == 0 else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]

        for i in range(1, len(a) + 1):
            for j in range(1, len(b) + 1):
                cost = 0 if a[i - 1] == b[j - 1] else 1

                # Compare deletion, insertion, and substitution or match.
                dp[i][j] = min(
                    dp[i - 1][j] + 1,
                    dp[i][j - 1] + 1,
                    dp[i - 1][j - 1] + cost,
                )

        return dp[-1][-1]


# ──────────────────────────────────────────────────────────────────────────────
class JaroWinkler:
    """
    Score character similarity from 0 to 1, with 1 for a perfect match.

    The Jaro score uses nearby matches and transpositions. The Winkler
    adjustment gives extra weight to shared leading characters.
    """

    def __init__(self, scaling=0.1):
        # Larger scaling values give more weight to shared prefixes.
        self.scaling = scaling

    def jaro_distance(self, s1, s2):
        # Compare characters within a local window and penalize out-of-order matches.

        if not s1 and not s2:
            return 1.0  # Both empty — perfect match (no information to differentiate)

        s1 = s1.lower()
        s2 = s2.lower()

        if s1 == s2:
            return 1.0

        len1, len2 = len(s1), len(s2)

        # Limit matches to the Jaro window based on the longer string.
        match_distance = (max(len1, len2) // 2) - 1
        match_distance = max(match_distance, 0)  # Edge case for very short strings

        s1_matches = [False] * len1
        s2_matches = [False] * len2

        matches = 0
        transpositions = 0

        for i in range(len1):
            start = max(0, i - match_distance)
            end = min(i + match_distance + 1, len2)

            for j in range(start, end):
                if s2_matches[j]:
                    continue
                if s1[i] == s2[j]:
                    s1_matches[i] = True
                    s2_matches[j] = True
                    matches += 1
                    break

        if matches == 0:
            return 0.0

        s2_match_index = 0
        for i in range(len1):
            if s1_matches[i]:
                while not s2_matches[s2_match_index]:
                    s2_match_index += 1
                if s1[i] != s2[s2_match_index]:
                    transpositions += 1
                s2_match_index += 1

        transpositions /= 2  # Each transposition involves two characters

        return ((matches / len1) + (matches / len2) + ((matches - transpositions) / matches)) / 3.0

    def jaro_winkler_distance(self, s1, s2):

        jaro_dist = self.jaro_distance(s1, s2)

        prefix_length = 0
        max_prefix = 4  # The prefix bonus uses at most four matching characters.

        for c1, c2 in zip(s1.lower(), s2.lower()):
            if c1 == c2:
                prefix_length += 1
            else:
                break
            if prefix_length == max_prefix:
                break

        # Scale the prefix bonus by the remaining distance from a perfect match.
        winkler_bonus = prefix_length * self.scaling * (1.0 - jaro_dist)

        return jaro_dist + winkler_bonus


class LexicalFuzzyMatcher:
    def __init__(
        self,
        vocabulary,
        ignore_ordinals=_SKIP_ORDINAL_CORRECTION,
        ignore_numerals=True,
        levenshtein_threshold=1,
        jaro_winkler_threshold=0.88,
        jaro_winkler_scaling=0.1,
    ):
        self.vocabulary = set(vocabulary) if isinstance(vocabulary, list) else vocabulary

        self.ignore_ordinals = ignore_ordinals
        self.ignore_numerals = ignore_numerals

        self.levenshtein_threshold = levenshtein_threshold

        self.jaro_winkler_threshold = jaro_winkler_threshold

        # Similarity metrics are stateless and reused across tokens.
        self.lev = Levenshtein()
        self.jw = JaroWinkler(scaling=jaro_winkler_scaling)

        self._default_config = {
            "vocabulary": vocabulary,
            "ignore_ordinals": ignore_ordinals,
            "ignore_numerals": ignore_numerals,
            "levenshtein_threshold": levenshtein_threshold,
            "jaro_winkler_threshold": jaro_winkler_threshold,
            "jaro_winkler_scaling": jaro_winkler_scaling,
        }

    # ─────────────────────────────────────
    def configure(
        self,
        vocabulary=None,
        ignore_ordinals=None,
        ignore_numerals=None,
        levenshtein_threshold=None,
        jaro_winkler_threshold=None,
        jaro_winkler_scaling=None,
    ):
        """
        Dynamically updates the configuration of the LexicalFuzzyMatcher instance.

        This method allows runtime adjustments of matching behavior by selectively
        overriding internal parameters without reinstantiating the matcher. Useful
        for fine-tuning fuzzy matching sensitivity or switching vocabularies on the fly.

        Only parameters explicitly provided will be changed; others will retain
        their current values.

        Args:
            vocabulary (set[str], optional): The updated vocabulary set to match against.
            ignore_ordinals (bool, optional): Whether to skip fuzzy-matching known ordinal expressions.
            ignore_numerals (bool, optional): Whether to skip bare numeral correction (e.g., "1", "42").
            levenshtein_threshold (int, optional): Maximum allowed Levenshtein edit distance.
            jaro_winkler_threshold (float, optional): Minimum similarity score for accepting a Jaro-Winkler match.
            jaro_winkler_scaling (float, optional): Scaling factor for Jaro-Winkler prefix bonus (typically 0.1).
        """
        if vocabulary is not None:
            self.vocabulary = set(vocabulary) if isinstance(vocabulary, list) else vocabulary
        if ignore_ordinals is not None:
            self.ignore_ordinals = ignore_ordinals
        if ignore_numerals is not None:
            self.ignore_numerals = ignore_numerals
        if levenshtein_threshold is not None:
            self.levenshtein_threshold = levenshtein_threshold
        if jaro_winkler_threshold is not None:
            self.jaro_winkler_threshold = jaro_winkler_threshold
        if jaro_winkler_scaling is not None:
            self.jaro_winkler_scaling = jaro_winkler_scaling
            self.jw.scaling = jaro_winkler_scaling

    def reset_configuration(self):
        """
        Restores the LexicalFuzzyMatcher's configuration to its original default values.

        This is useful for reverting any customizations made via `configure()`
        and returning the matcher to a clean, stable state — especially during
        iterative experimentation or when reusing the matcher across contexts.

        All tunable attributes including vocabulary, thresholds, and ignore flags
        are restored to their original values defined at initialization.
        """
        defaults = self._default_config
        self.vocabulary = defaults["vocabulary"]
        self.ignore_ordinals = defaults["ignore_ordinals"]
        self.ignore_numerals = defaults["ignore_numerals"]
        self.levenshtein_threshold = defaults["levenshtein_threshold"]
        self.jaro_winkler_threshold = defaults["jaro_winkler_threshold"]
        self.jaro_winkler_scaling = defaults["jaro_winkler_scaling"]
        self.jw.scaling = defaults["jaro_winkler_scaling"]

    def _levenshtein(self, token, vocabulary=None):
        token = token.lower()
        vocab = vocabulary if vocabulary is not None else self.vocabulary

        if self.ignore_ordinals and token in ALL_ORDINALS:
            return token

        if self.ignore_numerals and _is_cardinal(token):
            return token

        # Set
        # -----------------------------------------
        if isinstance(vocab, set):
            if token in vocab:
                return token

            closest = min(vocab, key=lambda w: self.lev.distance(token, w))
            if self.lev.distance(token, closest) <= self.levenshtein_threshold:
                return closest
            return token

        # Dict
        # -----------------------------------------
        elif isinstance(vocab, dict):
            if token in vocab:
                return vocab[token]

            closest = min(vocab.keys(), key=lambda w: self.lev.distance(token, w))
            if self.lev.distance(token, closest) <= self.levenshtein_threshold:
                return vocab[closest]
            return token

    def _jaro_winkler(self, token, vocabulary=None):
        token = token.lower()
        vocab = vocabulary if vocabulary is not None else self.vocabulary

        if self.ignore_ordinals and token in ALL_ORDINALS:
            return token

        if self.ignore_numerals and _is_cardinal(token):
            return token

        # Set
        # -----------------------------------------
        if isinstance(vocab, set):
            if token in vocab:
                return token

            best_match = None
            best_score = 0
            for word in vocab:
                score = self.jw.jaro_winkler_distance(token, word)
                if score > best_score:
                    best_score = score
                    best_match = word
            return best_match if best_score >= self.jaro_winkler_threshold else token

        # Dict
        # -----------------------------------------
        elif isinstance(vocab, dict):
            if token in vocab:
                return vocab[token]

            best_match = None
            best_score = 0
            for word in vocab:
                score = self.jw.jaro_winkler_distance(token, word)
                if score > best_score:
                    best_score = score
                    best_match = word
            return best_match if best_score >= self.jaro_winkler_threshold else token

    def match_token(self, token, vocabulary=None):
        # Try edit distance first, then fall back to prefix-weighted similarity.
        token = token.lower()
        vocab = vocabulary if vocabulary is not None else self.vocabulary

        if self.ignore_ordinals and token in ALL_ORDINALS:
            return token

        if self.ignore_numerals and _is_cardinal(token):
            return token

        # Set
        # -----------------------------------------
        if isinstance(vocab, set):
            if token in vocab:
                return token

            closest_lev = min(vocab, key=lambda w: self.lev.distance(token, w))
            if self.lev.distance(token, closest_lev) <= self.levenshtein_threshold:
                return closest_lev

            best_match = None
            best_score = 0
            for word in vocab:
                score = self.jw.jaro_winkler_distance(token, word)
                if score > best_score:
                    best_score = score
                    best_match = word
            return best_match if best_score >= self.jaro_winkler_threshold else token

        # Dict
        # -----------------------------------------
        elif isinstance(vocab, dict):
            if token in vocab:
                return vocab[token]

            closest_lev = min(vocab.keys(), key=lambda w: self.lev.distance(token, w))
            if self.lev.distance(token, closest_lev) <= self.levenshtein_threshold:
                return vocab[closest_lev]

            best_match = None
            best_score = 0
            for word in vocab:
                score = self.jw.jaro_winkler_distance(token, word)
                if score > best_score:
                    best_score = score
                    best_match = word
            return vocab[best_match] if best_score >= self.jaro_winkler_threshold else token

    # ─────────────────────────────────────
    def levenshtein_correction(self, phrase):
        """Correct each token using Levenshtein edit distance."""
        pattern = r"\w+"
        if not self.ignore_ordinals:
            phrase = _hyphenate_word_numbers(phrase)
            pattern = r"\w+(?:-\w+)*"  # Allow hyphenated forms
        raw_tokens = re.findall(pattern, phrase.lower())
        return [self._levenshtein(tok) for tok in raw_tokens]

    def jaro_winkler_correction(self, phrase):
        """Correct each token using Jaro-Winkler similarity."""
        pattern = r"\w+"
        if not self.ignore_ordinals:
            phrase = _hyphenate_word_numbers(phrase)
            pattern = r"\w+(?:-\w+)*"  # Allow hyphenated forms
        raw_tokens = re.findall(pattern, phrase.lower())
        return [self._jaro_winkler(tok) for tok in raw_tokens]

    def hybrid_correction(self, phrase):
        # Apply the combined correction strategy to each token.
        pattern = r"\w+"
        if not self.ignore_ordinals:
            phrase = _hyphenate_word_numbers(phrase)
            pattern = r"\w+(?:-\w+)*"  # Allow hyphenated forms
        raw_tokens = re.findall(pattern, phrase.lower())
        return [self.match_token(tok) for tok in raw_tokens]

    def __dir__(self):
        default_attrs = [f for f in super().__dir__() if f.startswith("__") and f.endswith("__")]
        public_attrs = [
            "hybrid_correction",
            "levenshtein_correction",
            "jaro_winkler_correction",
            "vocabulary",
            "configure",
            "reset_configuration",
            "match_token",
        ]
        return sorted(set(default_attrs + public_attrs))


LexicalFuzzer = LexicalFuzzyMatcher(
    vocabulary=CANONICAL_TEMPORAL_TERMS,
    ignore_ordinals=_SKIP_ORDINAL_CORRECTION,
    ignore_numerals=True,
    levenshtein_threshold=1,  # Allow one edit for simple typos such as "dy" to "day".
    jaro_winkler_threshold=0.88,  # Require high Jaro-Winkler similarity before correcting a token.
    jaro_winkler_scaling=0.1,
)


__all__ = ["LexicalFuzzer"]
