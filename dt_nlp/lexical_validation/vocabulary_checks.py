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
Validate temporal tokens against the parser's lexical vocabulary.

Numbers and recognized temporal terms can pass the vocabulary gate before
structural and semantic validation.
"""

from ..string_similarity.spell_correction import LexicalFuzzer


def vocab_validate(expression):
    """
    Validates that every token in the input expression exists in
    the canonical temporal vocabulary.

    Whole numbers (except "0") are considered
    valid even if not present in the canonical vocabulary.
    """

    def _is_cardinal(keyword):
        return keyword.isdigit()

    if isinstance(expression, str):
        keywords = expression.split()
    elif isinstance(expression, list):
        keywords = expression
    else:
        raise TypeError("Input must be a string or a list of keywords.")

    for keyword in keywords:
        if _is_cardinal(keyword):
            if keyword == "0":
                return False
            continue

        if keyword.lower() not in LexicalFuzzer.vocabulary:
            return False
    return True
