# SPDX-License-Identifier: MIT
"""Everything is in pyproject.toml; this only puts AGENT.md (at the root, where an agent looks for it) inside the
installed package too, for `vfx-sdk init`."""
import os

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildWithGuide(build_py):
    def run(self):
        super().run()
        target = os.path.join(self.build_lib, 'tonefx_vfx')
        if os.path.isdir(target):                       # an editable install reads the file at the root
            self.copy_file('AGENT.md', os.path.join(target, 'AGENT.md'))


setup(cmdclass={'build_py': BuildWithGuide})
