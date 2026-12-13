#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The development environment of the SDK in .toolchain/venv of this folder: the Python packages, the Zig compiler
among them, and the vfx-sdk command. Nothing is installed on the system; the caches of Zig and pip stay the user's
shared ones.

    python3 tools/toolchain.py            then:  . .toolchain/venv/bin/activate
    python3 tools/toolchain.py --extras emu,preview

Delete .toolchain/ to remove it all. Run again to update.
"""
import argparse
import os
import subprocess
import sys
import venv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--extras', default='all,test', help='of pyproject.toml (default: all,test)')
    a = ap.parse_args()
    if sys.version_info < (3, 10):
        return 'Python 3.10 or newer is needed'
    home = os.path.join(ROOT, '.toolchain')
    env_dir = os.path.join(home, 'venv')
    scripts = os.path.join(env_dir, 'Scripts' if os.name == 'nt' else 'bin')
    python = os.path.join(scripts, 'python.exe' if os.name == 'nt' else 'python')
    if not os.path.isfile(python):
        venv.create(env_dir, with_pip=True)
    subprocess.run([python, '-m', 'pip', 'install', '-q', '-e', '%s[%s]' % (ROOT, a.extras)], check=True)
    subprocess.run([os.path.join(scripts, 'vfx-sdk'), 'doctor'], check=True)
    print('\nready. Activate it with:\n    %s' % (os.path.join(scripts, 'activate') if os.name == 'nt'
                                                   else '. %s' % os.path.join(scripts, 'activate')))


if __name__ == '__main__':
    sys.exit(main())
