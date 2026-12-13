# SPDX-License-Identifier: MIT
"""The packer of the gp150 target: record(job) -> the firmware's library entry of the effect (record format, ABI 1).

The effect, the adapter and the runtime are compiled and linked at the block's windows (target.json, "link"); the entry
holds the name, the knobs, the code and its constants, as the factory entries do.
"""
import importlib.util
import os
import struct
import subprocess

HEADER = 0x34                               # the entry's header; the metadata follows
MAGIC = 0xFFAA55AA
STUB = bytes.fromhex('40f20000c0f2000070470000')
NAME_LEN, CATEGORY_LEN, PARAM_LEN = 15, 11, 11
# the firmware's display codes (f3) for the units of a manifest: (unit) -> (no decimals, with decimals)
DISPLAY = {'percent': (163, 30), 'db': (39, 57), 'ms': (25, 63), 'hz': (35, 34), 's': (183, 183)}
NUMBER = (21, 138, 71)                      # %.0f, %.1f, %.2f
ON_OFF = 0

LINKER = '''ENTRY(Process)
MEMORY {{
  CODE (rx) : ORIGIN = {code[0]}, LENGTH = {code[1]}
  FAST (rw) : ORIGIN = {fast}, LENGTH = {fast_size}
  LARGE (rw) : ORIGIN = {large}, LENGTH = {large_size}
}}
SECTIONS {{
  .text : {{ *(.text.Init) *(.text.Process) *(.text*) *(.rodata*) . = ALIGN(4); }} > CODE
  .data : {{ *(.data*) }} > FAST
  .bss (NOLOAD) : {{ *(.bss*) . = ALIGN(8); }} > FAST
  .large (NOLOAD) : {{ *(.sram.bss*) }} > LARGE
  /DISCARD/ : {{ *(.ARM.exidx*) *(.ARM.extab*) *(.init_array*) *(.fini_array*) *(.comment) *(.note*) }}
}}
'''


def _run(cmd, what):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise ValueError('%s failed:\n%s' % (what, r.stderr))


def read_elf(path):
    """ELF32 -> ({section: (address, size, bytes)}, {symbol: value})"""
    with open(path, 'rb') as f:
        e = f.read()
    shoff, = struct.unpack_from('<I', e, 32)
    shnum, shstr = struct.unpack_from('<HH', e, 48)
    secs = [struct.unpack_from('<10I', e, shoff + 40 * i) for i in range(shnum)]

    def text(table, o):
        at = secs[table][4] + o
        return e[at:e.index(b'\0', at)].decode()
    out, syms = {}, {}
    for s in secs:
        out[text(shstr, s[0])] = (s[3], s[5], e[s[4]:s[4] + s[5]] if s[1] != 8 else b'')
        if s[1] == 2:
            for k in range(1, s[5] // 16):
                name, value = struct.unpack_from('<II', e, s[4] + 16 * k)
                if name:
                    syms[text(s[6], name)] = value
    return out, syms


def link(job):
    """-> (code and constants, address of Init, address of Process)"""
    block = job.profile['blocks'][job.block]
    d = job.descriptor
    spec_root = os.path.dirname(os.path.dirname(os.path.abspath(__import__('vfxhost').__file__)))
    knob_map = ''.join('%d,' % (-1 if k is None else k) for k in job.knobs)
    defines = ['-DVFX_STATE_BYTES=%d' % d['state_size'], '-DVFX_BUFFER_BYTES=%d' % job.memory['buffer_bytes'],
               '-DVFX_NPARAMS=%d' % len(job.knobs), '-DVFX_KNOB_MAP=%s' % knob_map,
               '-DVFX_RATE_HZ=%d.0f' % job.profile['audio']['rate'], '-DVFX_HAS_DRY=%d' % bool(d['needs'] & 1)]
    if job.memory['state'] == 'large':
        defines.append('-DVFX_STATE_LARGE')
    flags = job.profile['cpu']['flags'] + ['-I', os.path.join(spec_root, 'include')] + defines + job.cflags
    sources = [*job.sources, os.path.join(job.target_dir, job.profile['binding']['adapter']),
               os.path.join(spec_root, 'runtime', 'vfx_rt.c')]
    objects = []
    for n, s in enumerate(sources):
        o = os.path.join(job.outdir, '%d.o' % n)
        _run([job.zig, 'cc', *flags, '-c', s, '-o', o], 'compile of ' + s)
        objects.append(o)
    ld, elf = os.path.join(job.outdir, 'module.ld'), os.path.join(job.outdir, 'module.elf')
    with open(ld, 'w') as f:
        f.write(LINKER.format(code=block['link']['code'], fast=block['link']['fast'], large=block['link']['large'],
                              fast_size=block['memory']['fast'], large_size=block['memory']['large']))
    _run([job.zig, 'ld.lld', '-T', ld, '--gc-sections', '--undefined=Init', '--undefined=Process', '-o', elf, *objects],
         'link (does the effect fit the %s windows?)' % block['menu'])
    secs, syms = read_elf(elf)
    if secs.get('.data', (0, 0, b''))[1]:
        raise ValueError('initialised static data: the loader does not copy it')
    at, _, code = secs.get('.text', (None, 0, b''))
    if at != int(block['link']['code'][0], 16):
        raise ValueError('the code is not at the block\'s window')
    return code, syms['Init'] | 1, syms['Process'] | 1


def display(p):
    """the firmware's f3 for a knob: its own, a switch, or one made for the unit and the decimals the range needs"""
    if 'f3' in p:
        return p['f3']
    if p.get('switch') or [o.lower() for o in p.get('options', [])] == ['off', 'on']:
        return ON_OFF
    if 'options' in p:
        return NUMBER[0]                    # option names cannot be stored: the value shows as a number
    values = [p[k] for k in ('min', 'max', 'step', 'default')]
    decimals = next((n for n in (0, 1) if all(abs(v - round(v, n)) < 1e-6 for v in values)), 2)
    if p.get('unit') in DISPLAY:
        return DISPLAY[p['unit']][bool(decimals)]
    return NUMBER[decimals]


def entry(manifest, code, init, process, base):
    """the library entry (offsets relative to its start)"""
    params = manifest['params']
    name = manifest['name']
    if not name.startswith('@'):            # the mark that tells a VFX apart in the pedal's lists
        name = '@' + name
    for what, text, limit in ([('name', name, NAME_LEN), ('category', manifest.get('category', ''), CATEGORY_LEN)]
                              + [('knob', p['name'], PARAM_LEN) for p in params]):
        if len(text) > limit:
            raise ValueError('%s "%s" is longer than the %d characters this pedal shows' % (what, text, limit))
    strings, seen = bytearray(), {}

    def add(t):
        if t not in seen:
            seen[t] = len(strings)
            strings.extend(t.encode('latin1') + b'\0')
        return seen[t]
    params_at = HEADER + 0x18
    strings_at = params_at + 24 * len(params)
    offsets = [add(name), add(manifest.get('category', 'Effect'))] + [add(p['name']) for p in params]
    offsets = [strings_at + o for o in offsets]
    names = [p['name'] for p in params]
    records = b''
    for i, p in enumerate(params):
        f2 = p.get('f2', 0)
        if 'sync' in p:                     # a synced knob names its switch, the switch names the knob back
            f2 = 0x10 | names.index(p['sync'])
        else:
            back = [n for n, q in enumerate(params) if q.get('sync') == p['name']]
            if back:
                f2 = 0x20 | back[0]
        records += struct.pack('<I4f4B', offsets[2 + i], p['min'], p['max'], p['step'], p['default'], p['idx'],
                               p.get('f1', 0xFF), f2, display(p))
    body = bytearray(records + strings)
    while (params_at + len(body)) % 4:
        body.append(0)
    code_at = params_at + len(body)
    fxid = int(manifest['id'], 16)
    header = struct.pack('<5I', 0, code_at + len(code), code_at, len(code), HEADER)
    header += struct.pack('<5I', fxid, base, init, process, MAGIC) + STUB
    meta = struct.pack('<IIIiHHI', fxid, offsets[0], offsets[1], -1, manifest['cost'], len(params), params_at)
    return header + meta + bytes(body) + code


def _emulator(target_dir):
    spec = importlib.util.spec_from_file_location('vfx_gp150_emulator', os.path.join(target_dir, 'emulator.py'))
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except ImportError:
        raise ValueError('measuring the cost needs unicorn (pip install "tonefx-vfx-sdk[emu]"), or give this target a "cost"')
    return module


def record(job):
    """with no "cost" (or "auto") in the manifest, the cost is measured in the emulator and written to the manifest"""
    code, init, process = link(job)
    base = int(job.profile['blocks'][job.block]['link']['code'][0], 16)
    if not isinstance(job.manifest.get('cost'), int):
        emu = _emulator(job.target_dir)
        probe = entry(dict(job.manifest, cost=1), code, init, process, base)
        job.manifest['cost'] = emu.estimate_cost(emu.Entry(probe), emu.Window(job.profile['blocks'][job.block]))[1]
        if job.manifest['cost'] > 100:
            raise ValueError('the effect costs %d; the pedal refuses a preset above 100' % job.manifest['cost'])
    return entry(job.manifest, code, init, process, base)
