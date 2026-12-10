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

"""Configuration for numeric date interpretation."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Optional


class DateParseError(ValueError):
    """An input date did not satisfy the requested parsing policy."""


class AmbiguousDateError(DateParseError):
    """A numeric date has multiple valid interpretations."""

    def __init__(self, text, candidates):
        self.candidates = tuple(candidates)
        alternatives = ", ".join(day.isoformat() for day in self.candidates)
        super().__init__(f"{text!r} could mean {alternatives}. Specify date_order or locale.")


class MissingYearError(DateParseError):
    """A date needs a year or an explicit reference date."""


_LOCALE_ORDERS = {
    "en-us": "MDY",
    "en-gb": "DMY",
    "en-au": "DMY",
    "en-nz": "DMY",
    "de-de": "DMY",
    "fr-fr": "DMY",
    "ja-jp": "YMD",
    "zh-cn": "YMD",
}
_DATE_ORDERS = ("MDY", "DMY", "YMD")


def _year_for_partial_date(options, default_year, text):
    if options.missing_year == "raise":
        raise MissingYearError(f"{text!r} is missing a year. Supply a year in the input.")
    if options.missing_year == "reference":
        if options.reference_date is None:
            raise MissingYearError(f"{text!r} is missing a year. Supply reference_date or include a year.")
        return options.reference_date.year
    return default_year


@dataclass(frozen=True)
class _ParseSettings:
    # Keep annotations evaluable at runtime on Python 3.8.
    date_order: Optional[str] = None  # noqa: FA100
    locale: Optional[str] = None  # noqa: FA100
    missing_year: str = "legacy"
    ambiguity: str = "legacy"
    reference_date: Optional[date] = None  # noqa: FA100

    def __post_init__(self):
        if self.date_order is not None:
            if not isinstance(self.date_order, str):
                raise TypeError("date_order must be a string or None")
            order = self.date_order.strip().upper()
            if order not in _DATE_ORDERS:
                raise ValueError("date_order must be MDY, DMY, or YMD")
            object.__setattr__(self, "date_order", order)
        if self.locale is not None:
            if not isinstance(self.locale, str):
                raise TypeError("locale must be a string or None")
            locale = self.locale.strip().replace("_", "-").lower()
            if locale not in _LOCALE_ORDERS:
                raise ValueError(f"Unsupported locale {self.locale!r}. Specify date_order directly.")
            object.__setattr__(self, "locale", locale)
        if self.missing_year not in ("legacy", "raise", "reference"):
            raise ValueError("missing_year must be 'legacy', 'raise', or 'reference'")
        if self.ambiguity not in ("legacy", "raise"):
            raise ValueError("ambiguity must be 'legacy' or 'raise'")
        if self.reference_date is not None and not isinstance(self.reference_date, date):
            raise TypeError("reference_date must be a date or None")
        if isinstance(self.reference_date, datetime):
            object.__setattr__(self, "reference_date", self.reference_date.date())

    @property
    def order(self):
        return self.date_order or _LOCALE_ORDERS.get(self.locale)

    @property
    def numeric_policy(self):
        return self.order is not None or self.ambiguity != "legacy" or self.missing_year != "legacy"


_DEFAULT_SETTINGS = _ParseSettings()
_current_settings = ContextVar("dately_parse_settings", default=_DEFAULT_SETTINGS)
_UNSET = object()


def _resolve_settings(date_order=_UNSET, locale=_UNSET, missing_year=_UNSET, ambiguity=_UNSET, reference_date=_UNSET):
    base = _current_settings.get()
    changes = {
        name: value
        for name, value in (
            ("date_order", date_order),
            ("locale", locale),
            ("missing_year", missing_year),
            ("ambiguity", ambiguity),
            ("reference_date", reference_date),
        )
        if value is not _UNSET
    }
    if locale is not _UNSET and locale is not None and date_order is _UNSET:
        changes["date_order"] = None
    return replace(base, **changes) if changes else base


def set(*, date_order=_UNSET, locale=_UNSET, missing_year=_UNSET, ambiguity=_UNSET, reference_date=_UNSET):
    """Update the settings in the current execution context. With no options, reset them."""
    options = (date_order, locale, missing_year, ambiguity, reference_date)
    _current_settings.set(
        _DEFAULT_SETTINGS if all(value is _UNSET for value in options) else _resolve_settings(*options)
    )


@contextmanager
def _using_settings(options):
    token = _current_settings.set(options)
    try:
        yield
    finally:
        _current_settings.reset(token)


@contextmanager
def settings(*, date_order=_UNSET, locale=_UNSET, missing_year=_UNSET, ambiguity=_UNSET, reference_date=_UNSET):
    """Temporarily override date parsing settings in the current context."""
    with _using_settings(_resolve_settings(date_order, locale, missing_year, ambiguity, reference_date)):
        yield
