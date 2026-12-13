# SPDX-License-Identifier: MIT
"""The tests of the pinned specification find the compiler the same way the SDK does."""
import os

import tonefx_vfx

os.environ.setdefault('ZIG', tonefx_vfx.zig())
