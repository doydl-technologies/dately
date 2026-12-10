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

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from datetime import date, datetime
from threading import Barrier

import dately as dtly
import pytest

INVOICE_DATE = "10/6/2026"
OCTOBER_6 = datetime(2026, 10, 6)
JUNE_10 = datetime(2026, 6, 10)


@pytest.mark.parametrize(
    ("text", "order", "expected"),
    [
        (INVOICE_DATE, "MDY", OCTOBER_6),
        (INVOICE_DATE, "dmy", JUNE_10),
        ("2026/6/10", "YMD", JUNE_10),
        ("10-6-2026", "DMY", JUNE_10),
        ("10.6.2026", "DMY", JUNE_10),
        ("10-6/2026", "DMY", JUNE_10),
        ("10 6 2026", "DMY", JUNE_10),
        ("10/6/26", "DMY", JUNE_10),
        ("10/6/2026 14:30", "DMY", datetime(2026, 6, 10, 14, 30)),
    ],
)
def test_parse_and_convert_agree_on_explicit_order(text, order, expected):
    assert dtly.parse(text, date_order=order) == expected
    assert dtly.convert_date(text, date_order=order) == expected
    fmt = dtly.detect_date_format(text, date_order=order)
    assert datetime.strptime(text, fmt.replace("%-", "%").replace("%#", "%")) == expected


def test_collection_conversion_uses_one_policy():
    original = {"due": [INVOICE_DATE, "2026-06-11"]}
    parser = dtly.Parser(date_order="DMY")
    assert parser.convert_date(original, "%Y-%m-%d", dict_keys=["due"]) == {"due": ["2026-06-10", "2026-06-11"]}
    assert original["due"][0] == INVOICE_DATE
    assert parser.convert_date([INVOICE_DATE, "2026-06-11"], "%Y-%m-%d") == ["2026-06-10", "2026-06-11"]


def test_unconfigured_dates_and_holiday_country_keep_legacy_behavior():
    assert dtly.parse(INVOICE_DATE) == OCTOBER_6
    assert dtly.parse(INVOICE_DATE, country="GB") == OCTOBER_6
    assert dtly.parse("13/6/2026") == datetime(2026, 6, 13)
    assert dtly.parse("10/6") == datetime(2010, 6, 1)
    assert dtly.parse("not a date") is None


@pytest.mark.filterwarnings("error:Parsing dates involving a day of month without a year:DeprecationWarning")
def test_legacy_month_and_day_do_not_rely_on_strptime_default_year():
    from dately.mold.pyd.cdatetime.whichformat import DateFormatFinder

    assert DateFormatFinder().search("April 3") == "%B %d"
    fmt = dtly.detect_date_format("April 3")
    assert fmt.replace("%-", "%").replace("%#", "%") == "%B %d"
    assert dtly.convert_date("April 3") == datetime(1900, 4, 3)
    assert dtly.parse("April 3") == datetime(date.today().year, 4, 3)


@pytest.mark.parametrize("function", [dtly.parse, dtly.convert_date, dtly.detect_date_format])
def test_strict_order_rejects_dates_that_only_fit_a_different_order(function):
    with pytest.raises(dtly.DateParseError, match="MDY"):
        function("13/6/2026", date_order="MDY")
    with pytest.raises(dtly.DateParseError, match="MDY"):
        function("10/2026-6", date_order="MDY")


def test_locale_and_override_precedence():
    parser = dtly.Parser(date_order="MDY")
    assert parser.parse(INVOICE_DATE, locale="en_GB") == JUNE_10
    assert parser.parse(INVOICE_DATE, locale="en-GB", date_order="MDY") == OCTOBER_6
    assert dtly.parse(INVOICE_DATE, locale="en-US", date_order="DMY") == JUNE_10
    assert dtly.Parser(locale="en-gb").date_order == "DMY"
    with pytest.raises(FrozenInstanceError):
        parser.date_order = "DMY"
    with pytest.raises(ValueError, match="Unsupported locale"):
        dtly.Parser(locale="en")
    with pytest.raises(ValueError, match="MDY, DMY, or YMD"):
        dtly.parse(INVOICE_DATE, date_order="MD")


@pytest.mark.parametrize("order", ["MDY", "DMY", "YMD"])
def test_complete_iso_dates_keep_their_order_and_year(order):
    parser = dtly.Parser(date_order=order, missing_year="raise")
    assert parser.parse("2026-10-06") == OCTOBER_6
    assert parser.parse("20261006") == OCTOBER_6
    assert parser.parse("2026-10-06T14:30:00Z") == datetime(2026, 10, 6, 14, 30)
    assert parser.parse("1900-10-06") == datetime(1900, 10, 6)
    assert dtly.parse("1900-10-06") == datetime(1900, 10, 6)
    with pytest.raises(dtly.DateParseError, match="Invalid ISO date"):
        parser.parse("2026-02-30")
    with pytest.raises(dtly.DateParseError, match="Invalid ISO date"):
        parser.parse("2026-02-30T14:30:00Z")


@pytest.mark.parametrize("function", [dtly.parse, dtly.convert_date, dtly.detect_date_format])
def test_ambiguity_reports_distinct_candidate_dates(function):
    with pytest.raises(dtly.AmbiguousDateError) as caught:
        function(INVOICE_DATE, ambiguity="raise")
    assert caught.value.candidates == (OCTOBER_6.date(), JUNE_10.date())
    assert "2026-10-06" in str(caught.value) and "2026-06-10" in str(caught.value)


def test_ambiguity_allows_one_distinct_date_or_a_preference():
    parser = dtly.Parser(ambiguity="raise")
    assert parser.parse("6/6/2026") == datetime(2026, 6, 6)
    assert parser.parse("13/6/2026") == datetime(2026, 6, 13)
    assert parser.parse(INVOICE_DATE, date_order="DMY") == JUNE_10


@pytest.mark.parametrize("text", ["29/2", "February 29", "29 February"])
def test_missing_year_is_applied_before_leap_day_validation(text):
    parser = dtly.Parser(date_order="DMY", missing_year="reference", reference_date=date(2024, 1, 1))
    assert parser.parse(text) == datetime(2024, 2, 29)
    assert parser.convert_date(text) == datetime(2024, 2, 29)
    with pytest.raises(dtly.DateParseError):
        parser.parse(text, reference_date=date(2025, 1, 1))
    with pytest.raises(dtly.MissingYearError):
        parser.parse(text, reference_date=None)
    with pytest.raises(dtly.MissingYearError):
        parser.parse(text, missing_year="raise")


def test_settings_restore_and_parser_captures_defaults():
    with dtly.settings(date_order="DMY"):
        saved = dtly.Parser()
        dtly.set(date_order="MDY")
        assert dtly.parse(INVOICE_DATE) == OCTOBER_6
        assert saved.parse(INVOICE_DATE) == JUNE_10
        with pytest.raises(RuntimeError), dtly.settings(locale="en-GB"):
            assert dtly.parse(INVOICE_DATE) == JUNE_10
            raise RuntimeError
        assert dtly.parse(INVOICE_DATE) == OCTOBER_6
        dtly.set()
        assert dtly.Parser().date_order is None
    assert dtly.Parser().date_order is None
    assert saved.parse(INVOICE_DATE) == JUNE_10


def test_anchors_use_the_same_policy_and_keep_calendar_settings():
    parser = dtly.Parser(date_order="DMY")
    assert parser.parse(f"in 1 day starting from {INVOICE_DATE}") == date(2026, 6, 11)
    assert parser.parse(f"3 days ago starting from {INVOICE_DATE}") == date(2026, 6, 7)
    assert parser.parse(f"next 3 days starting from {INVOICE_DATE}") == (date(2026, 6, 10), date(2026, 6, 12))
    assert parser.parse(f"3 days after {INVOICE_DATE}") == date(2026, 6, 13)
    assert parser.parse(f"3 days before {INVOICE_DATE}") == date(2026, 6, 7)
    assert parser.parse(f"1 business day after 1 day after {INVOICE_DATE}") == date(2026, 6, 12)
    assert parser.parse("1 business day after 25/11/2026", country="US") == date(2026, 11, 27)
    assert parser.parse("1 business day after 2026-11-25", country="US") == date(2026, 11, 27)
    assert parser.parse("1 business day after 2026-11-25T14:30:00Z", country="US") == date(2026, 11, 27)
    with pytest.raises(dtly.DateParseError, match="DMY"):
        parser.parse("in 1 day starting from 6/13/2026")
    with pytest.raises(dtly.AmbiguousDateError):
        dtly.parse(f"3 days ago starting from {INVOICE_DATE}", ambiguity="raise")
    with pytest.raises(dtly.MissingYearError):
        parser.parse("in 1 business day starting from June 10", missing_year="raise")


def test_module_defaults_are_isolated_across_async_tasks():
    async def worker(order, expected):
        with dtly.settings(date_order=order):
            await asyncio.sleep(0)
            assert dtly.parse(INVOICE_DATE) == expected

    async def run():
        await asyncio.gather(worker("MDY", OCTOBER_6), worker("DMY", JUNE_10))

    asyncio.run(run())
    assert dtly.Parser().date_order is None


def test_concurrent_parsers_isolate_reference_dates(monkeypatch):
    from dately import _temporal_scan

    original_compute = _temporal_scan.resolver.compute
    barrier = Barrier(2, timeout=5)

    def synchronized_compute(tokens):
        barrier.wait()
        return original_compute(tokens)

    monkeypatch.setattr(_temporal_scan.resolver, "compute", synchronized_compute)

    def worker(order, reference):
        parser = dtly.Parser(date_order=order, reference_date=reference)
        return parser.parse("today"), parser.parse(INVOICE_DATE)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(worker, "MDY", date(2024, 1, 1))
        second = executor.submit(worker, "DMY", date(2025, 1, 1))
        assert first.result() == (date(2024, 1, 1), OCTOBER_6)
        assert second.result() == (date(2025, 1, 1), JUNE_10)
