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
from copy import deepcopy
from datetime import date as d
from datetime import datetime as dt
from datetime import timedelta as td

import numpy as np
import pandas as pd

from ._datetime_scan import DateTimeScan, _parse_input_date
from ._holiday import HolidayLookupError
from ._log import logger
from ._parse_settings import _UNSET, DateParseError, _resolve_settings
from ._temporal_scan import _parse_reference, parse_temporal
from ._timeutils import (
    _stripTimeIndicator,
    coerce_timezone,
    exist_meridiem,
    make_datetime_string,
    remove_marker,
    replace_time_by_position,
    strTime,
    validate_date,
    validate_timezone,
)
from .dt_nlp.business_calendar import BusinessCalendar
from .dt_nlp.fiscal_calendar import FiscalCalendar, get_fiscal_calendar
from .mold.pyd.cdatetime.iso8601T import isISOT as is_iso_date
from .mold.pyd.cdatetime.iso8601Z import replaceZ
from .mold.pyd.cdatetime.UniversalDateFormatter import (
    date_format_leading_zero,
    has_leading_zero,
    zero_handling_date_formats,
)
from .mold.pyd.clean_str import cleanstr
from .mold.pyd.Compiled import (
    anytime_regex,
)
from .mold.pyd.Compiled import (
    datetime_regex as datetime_pattern_search,
)

DEBUG_MODE = False


def _apply_to_data(data, func, vectorize_excluded=None, *func_args, **func_kwargs):
    """
    A single helper to apply `func` to `data`, where `data` can be
    str, list, np.ndarray, or pd.Series.
    """
    if vectorize_excluded is None:
        vectorize_excluded = []

    if isinstance(data, str):
        return func(data, *func_args, **func_kwargs)

    elif isinstance(data, list):
        return [func(item, *func_args, **func_kwargs) for item in data]

    elif isinstance(data, np.ndarray):
        # Vectorize the scalar callback while preserving Python-object results.
        vec_func = np.vectorize(
            lambda x: func(x, *func_args, **func_kwargs), excluded=vectorize_excluded, otypes=[object]
        )
        return vec_func(data)

    elif isinstance(data, pd.Series):
        data = data.astype(str)
        return data.apply(lambda x: func(x, *func_args, **func_kwargs))

    else:
        raise ValueError("Unsupported data type. Must be str, list, np.ndarray, or pd.Series.")  # noqa: TRY004 - Preserve the existing ValueError API.


# ────────────────────────────────────────────────────────────────────────────
# ────────────────────────────────────────────────────────────────────────────
def _get_detected_format(date_string):
    """
    Returns the detected format for the date string.
    (This helper always calls DateTimeScan.search() internally.)
    """
    return DateTimeScan.search(date_string)


# ────────────────────────────────────────────────────────────────────────────
# ────────────────────────────────────────────────────────────────────────────
def _is_datetime(dt_input):
    """
    Checks if the input `dt_input` is a datetime object or an iterable of datetime objects.

    Parameters:
        dt_input (any): The object to check.

    Returns:
        bool: True if `dt_input` is a datetime object or an iterable of datetime objects, False otherwise.
    """
    if isinstance(dt_input, (dt, d)):
        return True

    if np.isscalar(dt_input):
        return False

    if isinstance(dt_input, (list, tuple)):
        return all(isinstance(x, (dt, d)) for x in dt_input)

    if (
        isinstance(dt_input, pd.Series)
        and dt_input.ndim == 1
        and (
            pd.api.types.is_datetime64_any_dtype(dt_input)
            or (pd.api.types.is_object_dtype(dt_input) and dt_input.apply(lambda x: isinstance(x, (dt, d))).all())
        )
    ):
        return True

    return bool(
        isinstance(dt_input, np.ndarray)
        and dt_input.ndim == 1
        and (
            np.issubdtype(dt_input.dtype, np.datetime64)
            or np.issubdtype(dt_input.dtype, np.object_)
            and np.all([isinstance(x, (dt, d)) for x in dt_input])
        )
    )


# ────────────────────────────────────────────────────────────────────────────
# ────────────────────────────────────────────────────────────────────────────
def _repl_timestring(
    datetime_strings, hour=None, minute=None, second=None, microsecond=None, tzinfo=None, time_indicator=None
):
    """
    Handles non-ISO datetime strings. Applies changes to hour, minute, second, microsecond, tzinfo,
    and optionally inserts an AM/PM indicator if not already present.
    """

    def process(dt_str):
        # Add a default time when the ISO input has no recognized time component.
        dt_str = make_datetime_string(dt_str)

        if hour is not None:
            dt_str = replace_time_by_position(dt_str, "hour", hour)
        if minute is not None:
            dt_str = replace_time_by_position(dt_str, "minute", minute)
        if second is not None:
            dt_str = replace_time_by_position(dt_str, "second", second)
        if microsecond is not None:
            dt_str = replace_time_by_position(dt_str, "microsecond", microsecond)
        if tzinfo is not None:
            dt_str = replace_time_by_position(dt_str, "tzinfo", tzinfo)

        if time_indicator == "":
            return remove_marker(_stripTimeIndicator(dt_str))
        elif time_indicator is not None and time_indicator.upper() in ["AM", "PM"]:
            timematch = anytime_regex.search(dt_str)
            if timematch:
                time_fragment_str = timematch.group()
                if not exist_meridiem(time_fragment_str):
                    dt_str = dt_str[: timematch.end()] + f" {time_indicator.upper()}" + dt_str[timematch.end() :]

        valid, msg = validate_timezone(dt_str)
        if not valid:
            raise ValueError(f"Invalid time string: {msg}")
        return remove_marker(dt_str)

    return _apply_to_data(datetime_strings, process)


# ────────────────────────────────────────────────────────────────────────────
# ────────────────────────────────────────────────────────────────────────────
def _repl_iso_timestring(datetime_strings, hour=None, minute=None, second=None, microsecond=None, tzinfo=None):
    """
    Handles ISO8601-like strings using dt.fromisoformat, adjusting hour, minute, second, microsecond,
    tzinfo, then returning the new ISO8601 string.
    """

    def process(dt_str):
        dt_str = replaceZ(dt_str)
        dt_obj = dt.fromisoformat(dt_str)

        replacement_timezone = coerce_timezone(tzinfo) if tzinfo is not None else dt_obj.tzinfo
        replacement_values = {
            "hour": hour if hour is not None else dt_obj.hour,
            "minute": minute if minute is not None else dt_obj.minute,
            "second": second if second is not None else dt_obj.second,
            "microsecond": microsecond if microsecond is not None else dt_obj.microsecond,
        }
        if hasattr(replacement_timezone, "localize"):
            naive_dt = dt_obj.replace(tzinfo=None, **replacement_values)
            new_dt = replacement_timezone.localize(naive_dt)
        else:
            new_dt = dt_obj.replace(tzinfo=replacement_timezone, **replacement_values)
        return new_dt.isoformat()

    return _apply_to_data(datetime_strings, process)


# ────────────────────────────────────────────────────────────────────────────
# 1) EXTRACT DATETIME COMPONENT
# ────────────────────────────────────────────────────────────────────────────
def extract_datetime_component(date_strings, component, ret_format=False):
    """
    Extract a date or time field as text.

    Args:
        date_strings: A string, list, NumPy array, or pandas Series.
        component (str): year, month, day, weekday, hour24, hour12,
            minute, second, or microsecond.
        ret_format (bool): Return (format, value) when true.

    Returns:
        The field as text, or None when the value cannot be extracted.
        Collection inputs return the corresponding collection of results.
    """

    def process(date_string, comp, ret_fmt):
        try:
            used_format = _get_detected_format(date_string)
            pattern = datetime_pattern_search(used_format)
            match = pattern.match(date_string)
            if match and comp in match.groupdict():
                value = match.group(comp)
                if comp == "hour12" and "am_pm" in match.groupdict():
                    am_pm = match.group("am_pm")
                    if am_pm == "PM" and value != "12":
                        value = str(int(value) + 12)
                    elif am_pm == "AM" and value == "12":
                        value = "00"
                if ret_fmt:
                    return (used_format, value)
                return value
        except ValueError:
            return None
        return None

    return _apply_to_data(
        data=date_strings,
        func=process,
        comp=component,
        ret_fmt=ret_format,
    )


# ────────────────────────────────────────────────────────────────────────────
# 2) DETECT DATE FORMAT
# ────────────────────────────────────────────────────────────────────────────
def detect_date_format(
    date_strings, *, date_order=_UNSET, locale=_UNSET, missing_year=_UNSET, ambiguity=_UNSET, reference_date=_UNSET
):
    """
    Detect the format of a date string or collection of date strings.

    The returned format reflects whether the input fields are zero-padded.
    Accepts a string, list, NumPy array, or pandas Series. Date parsing
    options follow parse(). Unrecognized input raises ValueError.
    """

    options = _resolve_settings(date_order, locale, missing_year, ambiguity, reference_date)

    def process(date_string):
        fmt = DateTimeScan.search(date_string, options)
        if options.missing_year != "legacy" or options.reference_date is not None:
            _parse_input_date(date_string, fmt, options)
        if options.numeric_policy or options.reference_date is not None:
            date_string = " ".join(date_string.split())
        try:
            match = datetime_pattern_search(fmt).match(date_string)
            components = match.groupdict() if match else {}
            for comp_key, comp_details in zero_handling_date_formats().items():
                component_value = components.get(comp_key)
                if has_leading_zero(component_value) is False:
                    fmt = fmt.replace(comp_details["zero_padded"]["format"], comp_details["no_leading_zero"]["format"])
            return fmt
        except (ValueError, TypeError):
            raise ValueError("No matching format found for the given date string.")

    return _apply_to_data(date_strings, process)


def _convert_date_text(text, options, default_year=None):
    return _parse_input_date(text, DateTimeScan.search(text, options), options, default_year)


# ────────────────────────────────────────────────────────────────────────────
# 3) CONVERT DATE
# ────────────────────────────────────────────────────────────────────────────
def convert_date(
    dates,
    to_format=None,
    delta=0,
    dict_keys=None,
    dict_inplace=False,
    *,
    date_order=_UNSET,
    locale=_UNSET,
    missing_year=_UNSET,
    ambiguity=_UNSET,
    reference_date=_UNSET,
):
    """
    Convert dates to another format and optionally shift them by whole days.

    Args:
        dates: Date text, date or datetime objects, or collections of them.
        to_format (str, optional): Output format. With no format, return date
            or datetime values.
        delta (int): Days to add. A negative value subtracts days.
        dict_keys (list, optional): Required for dictionaries. Convert values
            under these keys, including matching keys in nested dictionaries.
        dict_inplace (bool): Update dictionaries in place and return None.
            The default returns a converted copy.

    Date parsing options follow parse(). An unrecognized format or missing
    dict_keys for a dictionary input raises ValueError.
    """

    options = _resolve_settings(date_order, locale, missing_year, ambiguity, reference_date)

    def process(date, to_format, delta):
        try:
            if isinstance(date, (dt, d)):
                parsed_date = date + td(days=int(delta))
            else:
                parsed_date = _convert_date_text(date, options) + td(days=int(delta))

            if to_format:
                if isinstance(parsed_date, d) and not isinstance(parsed_date, dt):
                    parsed_date = dt.combine(parsed_date, dt.min.time())
                return date_format_leading_zero(parsed_date, to_format)
            else:
                return parsed_date
        except DateParseError:
            raise
        except Exception as e:
            raise ValueError(f"Error processing date: {date}. {e!s}") from e

    def recursive_convert(data, keys):
        if isinstance(data, dict):
            for key, value in data.items():
                if key in keys:
                    if isinstance(value, list):
                        data[key] = [
                            process(item, to_format, delta)
                            if not isinstance(item, (dict, list))
                            else recursive_convert(item, keys)
                            for item in value
                        ]
                    else:
                        data[key] = process(value, to_format, delta)
                elif isinstance(value, dict):
                    recursive_convert(value, keys)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict):
                            recursive_convert(item, keys)
        elif isinstance(data, list):
            for i, item in enumerate(data):
                if isinstance(item, dict):
                    data[i] = recursive_convert(item, keys)
        return data

    if isinstance(dates, dict):
        if dict_keys is None:
            raise ValueError("dict_keys must be provided when dates is a dictionary")
        if not dict_inplace:
            dates = deepcopy(dates)
        processed_data = recursive_convert(dates, dict_keys)
        if dict_inplace:
            return
        else:
            return processed_data

    elif isinstance(dates, (dt, d)):
        return process(dates, to_format=to_format, delta=delta)
    else:
        return _apply_to_data(dates, process, to_format=to_format, delta=delta)


# ────────────────────────────────────────────────────────────────────────────
# 4) REPLACE TIMESTRING
# ────────────────────────────────────────────────────────────────────────────
def replace_timestring(datetime_strings, *args, **kwargs):
    """
    Replace selected clock or time-zone fields in datetime text.

    Accepts a string, list, NumPy array, or pandas Series and returns the
    corresponding type. Supply hour, minute, second, microsecond, or tzinfo
    as needed. A zone may be given as a name, timezone object, or numeric
    offset in hours. The time_indicator argument sets AM or PM for non-ISO
    text. Invalid input can raise ValueError.
    """
    filtered_kwargs = {k: v for k, v in kwargs.items() if k != "time_indicator"}

    def transform(dt_str):
        if is_iso_date(dt_str):
            return _repl_iso_timestring(dt_str, *args, **filtered_kwargs)
        else:
            return _repl_timestring(dt_str, *args, **kwargs)

    return _apply_to_data(datetime_strings, transform)


# ────────────────────────────────────────────────────────────────────────────
# 5) REPLACE DATESTRING
# ────────────────────────────────────────────────────────────────────────────
def replace_datestring(date_strings, year=None, month=None, day=None):
    """
    Replace the supplied year, month, or day in each date string.

    Accepts a string, list, NumPy array, or pandas Series and returns the
    corresponding type. A recognized time portion is preserved. A replacement
    that creates an invalid calendar date raises ValueError.
    """

    def process(date_string):
        result = strTime(date_string)
        time_match = None
        time_separator = " "
        if result:
            time_match = result["full_time_details"]["full_time_string"]
            fulltime_start = result["full_time_details"]["start"]
            datestr = date_string[:fulltime_start]
            if datestr.endswith("T"):
                time_separator = "T"
                datestr = datestr[:-1]
            date_string = cleanstr(datestr)
        used_format = _get_detected_format(date_string)
        pattern = datetime_pattern_search(used_format)
        match = pattern.match(date_string)
        components = {"year": (year, None), "month": (month, None), "day": (day, None)}
        if match:
            for key in components:
                if key in match.groupdict():
                    components[key] = (components[key][0], match.span(key))
        # Replace fields right to left so earlier character offsets remain valid.
        for key, (new_value, span) in sorted(
            components.items(), key=lambda item: item[1][1] if item[1][1] else (0, 0), reverse=True
        ):
            if new_value is not None and span:
                start, end = span
                date_string = date_string[:start] + str(new_value) + date_string[end:]
        if not validate_date(date_string, date_format=used_format):
            raise ValueError("Invalid date string after replacement.")
        if time_match:
            date_string += f"{time_separator}{time_match}"
        return date_string

    return _apply_to_data(date_strings, process)


# ────────────────────────────────────────────────────────────────────────────
# 6) SEQUENCE
# ────────────────────────────────────────────────────────────────────────────
def sequence(start_date, end_date, to_format=None):
    """
    Return the inclusive daily sequence between two dates or date strings.

    With to_format set, return formatted strings. Otherwise, return date
    or datetime values. Invalid date text raises ValueError.
    """
    if not _is_datetime(start_date):
        start_date = convert_date(start_date)

    if not _is_datetime(end_date):
        end_date = convert_date(end_date)

    delta = end_date - start_date

    date_list = [convert_date(start_date + td(days=i), to_format=to_format) for i in range(delta.days + 1)]

    return date_list


# ────────────────────────────────────────────────────────────────────────────
# 7) PARSE
# ────────────────────────────────────────────────────────────────────────────
def parse(
    input_str,
    *,
    business_calendar=None,
    country=None,
    subdiv=None,
    observed=True,
    fiscal_calendar=None,
    date_order=_UNSET,
    locale=_UNSET,
    missing_year=_UNSET,
    ambiguity=_UNSET,
    reference_date=_UNSET,
):
    """
    Parse a formatted date or an English temporal expression.

    Args:
        input_str (str): Date text or a natural-language expression.
        business_calendar (BusinessCalendar, optional): Working weekdays and
            closures. The default is Monday through Friday without holiday
            exclusions. Ordinary weekday expressions always use Monday through Friday.
        country (str, optional): Holiday country name, alias, or ISO alpha-2 code.
            Supply either country or business_calendar.
        subdiv (str, optional): Subdivision code for the selected country.
        observed (bool): Include observed holidays when supported. Defaults to True.
        fiscal_calendar (FiscalCalendar, optional): Override the context default
            for fiscal expressions such as Q1 FY2027.
        date_order (str, optional): MDY, DMY, or YMD for numeric dates.
            ISO dates retain their order.
        locale (str, optional): Supported regional locale supplying a date order.
        missing_year (str): Use "raise", "reference", or "legacy".
        ambiguity (str): Use "raise" for competing interpretations or "legacy"
            for automatic detection.
        reference_date (date, optional): Anchor relative dates and year inference.

    Returns:
        A datetime for formatted dates or a date, date range, or list of dates
        and ranges for calendar expressions. Unrecognized input may return None.

    Raises:
        DateParseError: The input violates the selected parsing policy.
        HolidayLookupError: Holiday data could not be loaded.
        TypeError or ValueError: A calendar option is invalid.
    """
    if business_calendar is not None and not isinstance(business_calendar, BusinessCalendar):
        raise TypeError("business_calendar must be a BusinessCalendar")
    if type(observed) is not bool:
        raise TypeError("observed must be a boolean")
    if country is not None:
        if business_calendar is not None:
            raise ValueError("Specify country or business_calendar, not both")
        business_calendar = BusinessCalendar(country=country, subdiv=subdiv, observed=observed)
    elif subdiv is not None or observed is not True:
        raise ValueError("subdiv and observed options require country; configure a supplied calendar directly")
    if fiscal_calendar is None:
        fiscal_calendar = get_fiscal_calendar()
    if not isinstance(fiscal_calendar, FiscalCalendar):
        raise TypeError("fiscal_calendar must be a FiscalCalendar")
    options = _resolve_settings(date_order, locale, missing_year, ambiguity, reference_date)
    try:
        with _parse_reference(options.reference_date):
            result = parse_temporal(
                input_str, business_calendar=business_calendar, fiscal_calendar=fiscal_calendar, options=options
            )
        if isinstance(result, tuple) and result and result[0] == "datetime":
            return _convert_date_text(result[1], options, d.today().year)
        if result is not None:
            return result
        return _convert_date_text(input_str, options, d.today().year)
    except (HolidayLookupError, DateParseError):
        raise
    except Exception as e:
        logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
        msg = f"[dately:parse] NLP parsing failed for input: '{input_str}'.\n{type(e).__name__}: {e}"
        if DEBUG_MODE:
            print(msg)
        else:
            logger.warning(msg)
        logger.warning(
            "To help improve NLP parsing, please report this issue:\n"
            "→ https://github.com/doydl-technologies/dately/issues/new?title=NLP%20parse%20error"
        )
        # Fallback to deterministic parser
        try:
            return _convert_date_text(input_str, options, d.today().year)
        except DateParseError:
            raise
        except Exception:
            logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
            return None


__all__ = [
    "convert_date",
    "detect_date_format",
    "extract_datetime_component",
    "parse",
    "replace_datestring",
    "replace_timestring",
    "sequence",
]
