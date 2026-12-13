# SPDX-License-Identifier: MIT
"""vfx-sdk: the command line of the SDK. Every command takes --json, for an agent or another program."""
import argparse
import contextlib
import json
import os
import subprocess
import sys

from . import AUDIO, SPEC_TOOLS, SdkError, __version__, build as builds, use_spec, workspace as ws, zig

INSTALL = 'pip install "tonefx-vfx-sdk[%s]"'


def _has(module):
    try:
        __import__(module)
        return True
    except ImportError:
        return False


def cmd_doctor(a):
    checks = []

    def add(name, ok, detail, need='required'):
        checks.append({'name': name, 'ok': ok, 'detail': detail, 'need': need})
    add('Python 3.10+', sys.version_info >= (3, 10), sys.version.split()[0])
    try:
        v = subprocess.run([zig(), 'version'], capture_output=True, text=True).stdout.strip()
        add('Zig 0.14', v.startswith('0.14'), v)
    except (SdkError, OSError) as e:
        add('Zig 0.14', False, str(e))
    for name, module, extra, use in (('unicorn', 'unicorn', 'emu', 'pedal emulators (test, cost of a gp150 effect)'),
                                     ('numpy', 'numpy', 'preview', 'preview'),
                                     ('soundfile', 'soundfile', 'preview', 'preview'),
                                     ('mido', 'mido', 'pedal', 'install on a pedal'),
                                     ('python-rtmidi', 'rtmidi', 'pedal', 'install on a pedal')):
        ok = _has(module)
        add(name, ok, use if ok else '%s: %s' % (use, INSTALL % extra), 'optional')
    for name, profile in builds.targets().items():
        add('target ' + name, True, ', '.join('%s %s' % (p['model'], p['version']) for p in profile['firmware']), 'info')
    ok = all(c['ok'] for c in checks if c['need'] == 'required')
    return {'ok': ok, 'checks': checks}, '\n'.join(
        '  %-4s %-22s %s' % ('ok' if c['ok'] else ('FAIL' if c['need'] == 'required' else '-'), c['name'], c['detail'])
        for c in checks)


def cmd_init(a):
    written = ws.init(a.folder)
    return {'ok': True, 'folder': os.path.abspath(a.folder), 'written': written}, \
        'workspace at %s (%s)' % (os.path.abspath(a.folder), ', '.join(written) or 'nothing new')


def cmd_new(a):
    folder = ws.new(ws.Workspace.find(), a.name, a.template)
    return {'ok': True, 'folder': folder}, 'new effect in %s: edit effect.c, then "vfx-sdk build %s"' % (folder, a.name)


def _effects(work, names):
    found = [work.effect_dir(n) for n in names] if names else work.all_effects()
    if not found:
        raise SdkError('no effect: give a name, or create one with "vfx-sdk new"')
    return found


def cmd_check(a):
    use_spec()
    import tempfile
    import check as conformance
    work = ws.Workspace.find()
    out = []
    for folder in _effects(work, a.effects):
        builds.prebuild(work)
        sources = [os.path.join(folder, s) for s in builds.authoring(folder).get('sources', [])]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            results = [{'name': n, 'ok': ok, 'detail': d} for n, ok, d in conformance.check(sources, tmp)]
        out.append({'effect': os.path.basename(folder), 'ok': all(r['ok'] for r in results), 'checks': results})
    text = []
    for e in out:
        text.append(e['effect'])
        text += ['  %-4s %s  %s' % ('ok' if r['ok'] else 'FAIL', r['name'], r['detail']) for r in e['checks']]
    return {'ok': all(e['ok'] for e in out), 'effects': out}, '\n'.join(text)


def cmd_build(a):
    work = ws.Workspace.find()
    builds.prebuild(work)
    out = []
    for folder in _effects(work, a.effects):
        try:
            out.append(builds.build(folder, a.out or work.dist, a.target, not a.no_check))
        except SdkError as e:                       # one effect failing leaves the others
            out.append({'effect': os.path.basename(folder), 'file': None, 'targets': [], 'error': str(e)})
    text = ['%-24s %-14s %-4s %s' % (e['effect'], t['target'], 'ok' if t['ok'] else 'FAIL', t['message'])
            for e in out for t in e['targets']]
    text += ['error: ' + e['error'] for e in out if 'error' in e]
    text += ['wrote ' + e['file'] for e in out if e['file']]
    # a target that does not take an effect is a fact of that pedal, not a failure of the command
    return {'ok': all(e['file'] for e in out), 'effects': out}, '\n'.join(text)


def cmd_info(a):
    use_spec()
    import vfxfile
    with open(a.file, 'rb') as f:
        doc = vfxfile.load(f.read())
    shown = dict(doc, builds=[{k: v for k, v in b.items() if k != 'binary'} for b in doc['builds']])
    return {'ok': True, 'vfx': shown}, json.dumps(shown, indent=2, ensure_ascii=False)


def cmd_test(a):
    from . import test
    work = ws.Workspace.find()
    builds.prebuild(work)
    out = [test.test(folder, a.target, not a.no_check) for folder in _effects(work, a.effects)]
    text = []
    for e in out:
        for target, results in e['targets'].items():
            text.append('%s on %s' % (e['effect'], target))
            text += ['  %-4s %s  %s' % ('ok' if r['ok'] else 'FAIL', r['name'], r['detail']) for r in results]
        text += ['  skip %s: %s' % (s['target'], s['why']) for s in e['skipped']]
    return {'ok': all(e['ok'] for e in out), 'effects': out}, '\n'.join(text)


def parser():
    ap = argparse.ArgumentParser(prog='vfx-sdk', description=__doc__)
    ap.add_argument('--version', action='version', version=__version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--json', action='store_true', help='print the result as JSON')
    sub = ap.add_subparsers(dest='command', required=True)

    def command(name, fn, help):
        p = sub.add_parser(name, help=help, parents=[common])
        p.set_defaults(fn=fn)
        return p

    command('doctor', cmd_doctor, 'what is installed and what is missing')
    command('init', cmd_init, 'make a folder a workspace of effects').add_argument('folder', nargs='?', default='.')
    p = command('new', cmd_new, 'create an effect from a template')
    p.add_argument('name')
    p.add_argument('--template', default='blank', help='one of: %s' % ', '.join(ws.templates()))
    p = command('check', cmd_check, 'conformance of an effect, on this computer')
    p.add_argument('effects', nargs='*')
    p = command('build', cmd_build, 'effects -> .vfx, for every target of their manifest')
    p.add_argument('effects', nargs='*')
    p.add_argument('--target', action='append')
    p.add_argument('-o', '--out')
    p.add_argument('--no-check', action='store_true', help='skip the conformance check')
    command('info', cmd_info, 'what a .vfx holds').add_argument('file')
    p = command('test', cmd_test, "the pedals' emulators against this computer, bit for bit")
    p.add_argument('effects', nargs='*')
    p.add_argument('--target', action='append')
    p.add_argument('--no-check', action='store_true', help='skip the conformance check')
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        if a.json:                                  # only the result goes to stdout
            with contextlib.redirect_stdout(sys.stderr):
                data, text = a.fn(a)
        else:
            data, text = a.fn(a)
    except (SdkError, OSError) as e:
        if a.json:
            print(json.dumps({'ok': False, 'error': str(e)}))
        else:
            print('error: %s' % e, file=sys.stderr)
        return 1
    print(json.dumps(data, indent=2, ensure_ascii=False) if a.json else text)
    return 0 if data.get('ok') else 1
