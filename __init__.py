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
Parse, format, and manipulate dates and times.

parse resolves formatted dates and English temporal expressions. Parser
stores reusable numeric date preferences. BusinessCalendar and FiscalCalendar
configure calendar calculations. Use TimeZoner and Holidate for time zone and
holiday data, and convert_date and detect_date_format for formatted strings.
"""

if __package__ == "dately":
    from . import core as __core
    from ._api import get_fiscal_calendar, set_fiscal_calendar, set_week_start
    from ._parse_settings import AmbiguousDateError, DateParseError, MissingYearError, set, settings
    from ._parser import Parser
    from ._version import __version__
    from .dt_nlp.business_calendar import BusinessCalendar
    from .dt_nlp.fiscal_calendar import FiscalCalendar, RetailFiscalCalendar
else:  # Allows test collectors to import this flat-layout package initializer.
    from dately import core as __core
    from dately._api import get_fiscal_calendar, set_fiscal_calendar, set_week_start
    from dately._parse_settings import AmbiguousDateError, DateParseError, MissingYearError, set, settings
    from dately._parser import Parser
    from dately._version import __version__
    from dately.dt_nlp.business_calendar import BusinessCalendar
    from dately.dt_nlp.fiscal_calendar import FiscalCalendar, RetailFiscalCalendar


__all__ = [
    "AmbiguousDateError",
    "BusinessCalendar",
    "DateParseError",
    "FiscalCalendar",
    "Holidate",
    "HolidayLookupError",
    "MissingYearError",
    "Parser",
    "RetailFiscalCalendar",
    "TimeZoner",
    "__version__",
    "convert_date",
    "detect_date_format",
    "extract_datetime_component",
    "get_fiscal_calendar",
    "parse",
    "replace_datestring",
    "replace_timestring",
    "sequence",
    "set",
    "set_fiscal_calendar",
    "set_week_start",
    "settings",
]

extract_datetime_component = __core.extract_datetime_component
detect_date_format = __core.detect_date_format
convert_date = __core.convert_date
replace_timestring = __core.replace_timestring
replace_datestring = __core.replace_datestring
sequence = __core.sequence
parse = __core.parse

# Remove core to keep namespace clean without relying on import side effects.
globals().pop("core", None)

# Import the real types and their lazy factories. Constructing either feature is
# local-only; network access occurs only when a network-backed method is called.
if __package__ == "dately":
    from ._holiday import HolidayLookupError, HolidayManager
    from ._proxy import proxyObj as _proxyObj
    from ._timezone import ZoneInfoManager
else:
    from dately._holiday import HolidayLookupError, HolidayManager
    from dately._proxy import proxyObj as _proxyObj
    from dately._timezone import ZoneInfoManager


# -----------------------------
# Public documentation stub for TimeZoner.
# -----------------------------
class TimeZonerStub:
    """
    TimeZoner manages all timezone interactions.

    Methods:
        ConvertTimeZone(from_zone, to_zone, year=None, month=None, day=None, hour=None, minute=None, second=None)
        CurrentTimebyZone(zone_name)
        FilterZoneDetail(zone_name)

    Properties:
        Zones, ZonesByCountry, Offsets, ObservesDST, CountryNames, CountryCodes
    """

    def ConvertTimeZone(self, from_zone, to_zone, year=None, month=None, day=None, hour=None, minute=None, second=None):
        pass

    def CurrentTimebyZone(self, zone_name):
        pass

    def FilterZoneDetail(self, zone_name):
        pass

    @property
    def Zones(self):
        pass

    @property
    def ZonesByCountry(self):
        pass

    @property
    def Offsets(self):
        pass

    @property
    def ObservesDST(self):
        pass

    @property
    def CountryNames(self):
        pass

    @property
    def CountryCodes(self):
        pass


TimeZoner: ZoneInfoManager = _proxyObj("dately._timezone", "get_TimeZoner")
TimeZoner.__doc__ = TimeZonerStub.__doc__


# -----------------------------
def timezoner_stub_dir():
    return [
        "ConvertTimeZone",
        "CurrentTimebyZone",
        "FilterZoneDetail",
        "Zones",
        "ZonesByCountry",
        "Offsets",
        "ObservesDST",
        "CountryNames",
        "CountryCodes",
    ]


# --------------------------------------
# Public documentation stub for Holidate.
# --------------------------------------
class HolidateStub:
    """
    Holidate manages holiday data retrieval.

    Methods:
        ListCountries
        Holiday(country_name, year=None, format='list', source='public', subdiv=None, observed=True)
    """

    @property
    def ListCountries(self):
        pass

    def Holiday(self, country_name, year=None, format="list", *, source="public", subdiv=None, observed=True):
        pass


Holidate: HolidayManager = _proxyObj("dately._holiday", "get_Holidate")
Holidate.__doc__ = HolidateStub.__doc__


# -----------------------------
def holidate_stub_dir():
    return ["ListCountries", "Holiday"]


# ------------------------------------------
# ------------------------------------------
def __dir__():
    base_dir = globals().keys()
    base_dir = [f for f in base_dir if f.startswith("__") and f.endswith("__")]
    return sorted(
        set(base_dir).union(
            {
                "extract_datetime_component",
                "detect_date_format",
                "convert_date",
                "replace_timestring",
                "replace_datestring",
                "sequence",
                "parse",
                "set_week_start",
                "__version__",
                "Holidate",
                "TimeZoner",
                "BusinessCalendar",
                "HolidayLookupError",
                "FiscalCalendar",
                "RetailFiscalCalendar",
                "get_fiscal_calendar",
                "set_fiscal_calendar",
            }
        )
    )
