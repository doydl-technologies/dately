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

import importlib
import logging


class proxyObj:
    def __init__(self, module_name, attr_name):
        self._module_name = module_name
        self._attr_name = attr_name
        self._value = None
        self._loaded = False
        self._import_error = None

    def _load(self):
        if not self._loaded:
            try:
                module = importlib.import_module(self._module_name)
                attr = getattr(module, self._attr_name)
                if callable(attr):
                    self._value = attr()
                else:
                    self._value = attr
                self._loaded = True
            except Exception as e:
                logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
                self._import_error = e
        if self._import_error:
            raise ImportError(f"Failed to load {self._attr_name} from {self._module_name}: {self._import_error}")
        return self._value

    def __getattr__(self, name):
        return getattr(self._load(), name)

    def __call__(self, *args, **kwargs):
        return self._load()(*args, **kwargs)

    def __dir__(self):
        try:
            real_obj = self._load()
            return dir(real_obj)
        except Exception:
            logging.getLogger("dately").debug("Recovering from a failed operation", exc_info=True)
            return super().__dir__()

    def __repr__(self):
        return f"<proxyObj {self._module_name}.{self._attr_name}>"
