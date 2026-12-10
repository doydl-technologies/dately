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

"""Reusable, immutable date parser configuration."""

from dataclasses import dataclass

from . import core
from ._parse_settings import _UNSET, _ParseSettings, _resolve_settings, _using_settings


@dataclass(frozen=True, init=False)
class Parser:
    """Capture date parsing settings for reuse across calls.

    Unspecified options inherit the current context's settings at construction.
    Each method also accepts the corresponding function's per-call overrides.
    """

    _options: _ParseSettings

    def __init__(
        self, *, date_order=_UNSET, locale=_UNSET, missing_year=_UNSET, ambiguity=_UNSET, reference_date=_UNSET
    ):
        options = _resolve_settings(date_order, locale, missing_year, ambiguity, reference_date)
        object.__setattr__(self, "_options", options)

    @property
    def date_order(self):
        """Effective numeric date order, or None for automatic detection."""
        return self._options.order

    @property
    def locale(self):
        """Configured locale, if any."""
        return self._options.locale

    def parse(self, input_str, **options):
        """Parse a date or temporal expression using this parser's defaults."""
        with _using_settings(self._options):
            return core.parse(input_str, **options)

    def convert_date(self, dates, *args, **options):
        """Convert dates or collections of dates using this parser's defaults."""
        with _using_settings(self._options):
            return core.convert_date(dates, *args, **options)

    def detect_date_format(self, date_strings, **options):
        """Detect date formats using this parser's defaults."""
        with _using_settings(self._options):
            return core.detect_date_format(date_strings, **options)
