# SPDX-License-Identifier: MIT
"""A workspace is a folder of effects with a vfx-sdk.json:

    {"effects": "effects", "dist": "dist", "build": "build", "prebuild": null}
"""
import json
import os
import random
import re
import shutil

from . import ROOT, TEMPLATES, SdkError

FILE = 'vfx-sdk.json'
DEFAULTS = {'effects': 'effects', 'dist': 'dist', 'build': 'build', 'prebuild': None}
NAME = re.compile(r'^[a-z0-9][a-z0-9-]{0,39}$')
# the agent guide: in the repository it is at the root; an installed package carries a copy (pyproject.toml)
AGENT_GUIDE = [os.path.join(ROOT, 'AGENT.md'), os.path.join(os.path.dirname(ROOT), 'AGENT.md')]


class Workspace:
    def __init__(self, root, config):
        self.root = root
        c = dict(DEFAULTS, **config)
        self.effects, self.dist, self.build = (os.path.join(root, c[k]) for k in ('effects', 'dist', 'build'))
        self.prebuild = os.path.join(root, c['prebuild']) if c['prebuild'] else None

    @classmethod
    def find(cls, start='.'):
        """the workspace `start` is in; a folder with no vfx-sdk.json above it gets the defaults"""
        at = os.path.abspath(start)
        while True:
            path = os.path.join(at, FILE)
            if os.path.isfile(path):
                with open(path, encoding='utf-8') as f:
                    return cls(at, json.load(f))
            if os.path.dirname(at) == at:
                return cls(os.path.abspath(start), {})
            at = os.path.dirname(at)

    def effect_dir(self, name):
        """an effect by name (of the effects folder) or by path"""
        for path in (os.path.join(self.effects, name), name):
            if os.path.isfile(os.path.join(path, 'manifest.json')):
                return os.path.abspath(path)
        raise SdkError('no effect %r: give a folder with a manifest.json, or a name under %s' % (name, self.effects))

    def all_effects(self):
        if not os.path.isdir(self.effects):
            return []
        return sorted(os.path.join(self.effects, n) for n in os.listdir(self.effects)
                      if os.path.isfile(os.path.join(self.effects, n, 'manifest.json')))


def init(folder):
    """-> the files written; what exists is left alone"""
    folder = os.path.abspath(folder)
    os.makedirs(os.path.join(folder, 'effects'), exist_ok=True)
    guide = next((p for p in AGENT_GUIDE if os.path.isfile(p)), None)
    files = {FILE: json.dumps({k: v for k, v in DEFAULTS.items() if v}, indent=2) + '\n',
             'CLAUDE.md': '@AGENT.md\n',
             '.gitignore': 'build/\ndist/\n.toolchain/\n'}
    if guide:
        with open(guide, encoding='utf-8') as f:
            files['AGENT.md'] = f.read()
    written = []
    for name, text in files.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            written.append(name)
    return written


def templates():
    return sorted(os.listdir(TEMPLATES))


def new_id():
    """a provisional identifier (spec/04-manifest.md): random, so two authors rarely meet; publishing checks it"""
    return '0x%08X' % (0x7F000000 | random.SystemRandom().randrange(1, 0x1000000))


def new(workspace, name, template='blank'):
    """-> the folder of the new effect"""
    if not NAME.match(name):
        raise SdkError('a name is up to 40 of a-z, 0-9 and "-", for example soft-drive')
    if template not in templates():
        raise SdkError('unknown template %r (one of %s)' % (template, ', '.join(templates())))
    folder = os.path.join(workspace.effects, name)
    if os.path.exists(folder):
        raise SdkError('%s already exists' % folder)
    shutil.copytree(os.path.join(TEMPLATES, template), folder)
    path = os.path.join(folder, 'manifest.json')
    with open(path, encoding='utf-8') as f:
        manifest = json.load(f)
    manifest['id'] = new_id()
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)
        f.write('\n')
    return folder
