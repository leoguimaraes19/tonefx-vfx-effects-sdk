# SPDX-License-Identifier: MIT
"""For maintainers: the block windows of targets/gp150/target.json are the firmware's. Needs the official GP-150 V1.1.1
image ($GP150_FW) and an fx-studio checkout ($FXSTUDIO); neither is distributed here, so it is skipped without them."""
import json
import os
import sys

import pytest

from tonefx_vfx import TARGETS

FW, FXSTUDIO = os.environ.get('GP150_FW'), os.environ.get('FXSTUDIO')


@pytest.mark.skipif(not (FW and FXSTUDIO), reason='needs $GP150_FW and $FXSTUDIO')
def test_windows_are_the_firmware_s():
    sys.path.insert(0, os.path.join(FXSTUDIO, 'devices', 'fx-valeton-gp150'))
    from core.library import MENUS
    from core.project import GP150
    with open(os.path.join(TARGETS, 'gp150', 'target.json')) as f:
        profile = json.load(f)
    pedal = GP150.open(FW)
    for name, b in profile['blocks'].items():
        w = pedal.window(b['index'])
        mine = (b['menu'], int(b['link']['code'][0], 16), b['link']['code'][1], int(b['link']['fast'], 16),
                b['memory']['fast'], b['memory']['large'])
        assert mine == (MENUS[b['index']], w.code, w.code_cap, w.iram, w.iram_size, w.sram_size), name
        assert not b['memory']['large'] or int(b['link']['large'], 16) == w.sram, name
