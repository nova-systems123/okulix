# OKULIX language: Turkish (the text in the code) or English (from /usr/share/okulix/dil/en.json).
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os

EN_JSON = "/usr/share/okulix/dil/en.json"


def _sistem():
    v = os.environ.get("LANGUAGE") or os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
    if not v or v in ("C", "C.UTF-8", "POSIX"):
        try:
            with open("/etc/default/locale", encoding="utf-8") as f:
                for line in f:
                    k, _, val = line.strip().partition("=")
                    if k == "LANG":
                        v = val.strip().strip('"')
        except OSError:
            pass
    return "en" if v.startswith("en") else "tr"


DIL = "tr"
_S = {}


def ayarla(dil):
    global DIL, _S
    DIL = "en" if dil == "en" else "tr"
    _S = {}
    if DIL == "en":
        try:
            with open(EN_JSON, encoding="utf-8") as f:
                _S = json.load(f)
        except (OSError, ValueError):
            pass


def _t(s, en=None):
    if en is not None and DIL == "en":
        return en
    return _S.get(s, s)


ayarla(_sistem())
