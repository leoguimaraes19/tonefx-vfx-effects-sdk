# SPDX-License-Identifier: MIT
"""The SDK end to end: a workspace, every template built for the full targets and run in their emulators."""
import os

import pytest

from tonefx_vfx import SdkError, build as builds, test as emulate, workspace


@pytest.fixture(scope='module')
def work(tmp_path_factory):
    root = tmp_path_factory.mktemp('ws')
    workspace.init(str(root))
    return workspace.Workspace.find(str(root))


def test_init_writes_the_guide(work):
    assert os.path.isfile(os.path.join(work.root, 'vfx-sdk.json'))
    assert os.path.isfile(os.path.join(work.root, 'CLAUDE.md'))


@pytest.mark.parametrize('template', workspace.templates())
def test_template_builds_and_runs_as_on_this_computer(work, template):
    folder = workspace.new(work, 'fx-' + template, template)
    out = builds.build(folder, work.dist)
    assert out['file'] and all(t['ok'] for t in out['targets']), out
    result = emulate.test(folder)
    assert result['ok'], result


def test_new_refuses_bad_names_and_repeats(work):
    with pytest.raises(SdkError):
        workspace.new(work, '../out')
    workspace.new(work, 'twice')
    with pytest.raises(SdkError):
        workspace.new(work, 'twice')


def test_unknown_target(work):
    folder = workspace.new(work, 'elsewhere')
    with pytest.raises(SdkError):
        builds.build(folder, work.dist, ['nope'])


def test_ids_are_provisional():
    assert all(0x7F000000 <= int(workspace.new_id(), 16) <= 0x7FFFFFFF for _ in range(50))
