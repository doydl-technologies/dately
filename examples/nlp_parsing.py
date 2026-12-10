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


import dately as dtly
import numpy as np
import pandas as pd

datestring = "2023-06-21"
datestring_list = [
    "2023-06-21",
    "2024-06-21",
    "2024-07-21",
    "2024-08-20",
    "2024-09-19",
    "2024-10-19",
    "2024-11-18",
    "2024-12-18",
    "2025-01-17",
    "2025-02-16",
    "2025-03-18",
    "2025-04-17",
]
datestring_array = np.array(datestring_list)
datestring_series = pd.Series(datestring_list)


# The parser resolves English date expressions against today or an explicit reference_date.


dtly.parse("first Monday of next month")

# Returns a date whose value depends on the reference date.
dtly.parse("last 5 weekends")
# Returns five weekend ranges.


### Customizing Week Start
dtly.set_week_start("monday")  # Changes week-based expressions for subsequent calls.
