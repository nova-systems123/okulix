#!/bin/sh
# OKULIX: /usr/bin/konsole -> terminal lock first (real binary: /usr/bin/konsole.real)
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

exec /usr/bin/python3 /usr/lib/okulix/terminal-kilidi.py "$@"
