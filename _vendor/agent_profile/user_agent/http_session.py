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

"""Requests session that generates a coherent user agent for every request."""

import requests
from requests.structures import CaseInsensitiveDict

from .headers import HeaderProfile

_ROTATING_HEADER_NAMES = (
    "User-Agent",
    "Sec-CH-UA",
    "Sec-CH-UA-Mobile",
    "Sec-CH-UA-Platform",
)


class RotatingUserAgentSession(requests.Session):
    """Generate new user-agent headers for each explicit HTTP request."""

    def __init__(
        self,
        header_profile=None,
        force_distinct=True,
        generation_options=None,
    ):
        super().__init__()
        self.header_profile = header_profile or HeaderProfile()
        self.force_distinct = force_distinct
        self.generation_options = dict(generation_options or {})
        self.request_count = 0
        self.last_user_agent = None

    def request(self, method, url, **kwargs):
        """Apply a newly generated profile, then make and count the request."""
        generated = self.header_profile.random_headers(
            force_distinct=self.force_distinct,
            **self.generation_options,
        )
        headers = CaseInsensitiveDict(kwargs.pop("headers", {}) or {})
        for name in _ROTATING_HEADER_NAMES:
            headers.pop(name, None)
            if name in generated:
                headers[name] = generated[name]
        self.last_user_agent = generated["User-Agent"]
        kwargs["headers"] = headers
        self.request_count += 1
        return super().request(method, url, **kwargs)


__all__ = ["RotatingUserAgentSession"]
