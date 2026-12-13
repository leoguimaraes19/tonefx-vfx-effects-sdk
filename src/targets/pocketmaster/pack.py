# SPDX-License-Identifier: MIT
"""The packer of the pocketmaster target: record(job) -> the record of the effect, ABI 1:

    u32 offset of the metadata, counted from the entry; u32 0
    the entry: 0x24-byte header (header size, code size, microcode offset, microcode size 0, Init, Process, stub), code and constants
    the metadata: u32 identifier, i32 -1, u8 knobs, 3 x 0xff, u16 name, u16 category, 24 bytes per knob, strings

The effect, the adapter and the runtime are linked into the block's one window, which the loader clears: code and constants first, then
the state and the buffer. The profile's "reserved" is the room kept for the code.
"""
import os
import struct
import subprocess

STUB = bytes.fromhex('40f20000c0f2000070470000')
NAME_LEN, CATEGORY_LEN, PARAM_LEN = 14, 11, 11
DISPLAY = {'percent': (163, 30), 'db': (39, 57), 'ms': (25, 63), 'hz': (35, 34), 's': (183, 183)}    # f3 codes, as the GP family's
NUMBER = (21, 138, 71)
LINKER = '''ENTRY(Process)
MEMORY {{ WIN (rwx) : ORIGIN = {origin}, LENGTH = {length} }}
SECTIONS {{
  .text : {{ *(.text.Init) *(.text.Process) *(.text*) *(.rodata*) . = ALIGN(4); }} > WIN
  .data : {{ *(.data*) }} > WIN
  .bss (NOLOAD) : {{ . = ALIGN(8); *(.bss*) *(.sram.bss*) . = ALIGN(8); }} > WIN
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
    origin, length = block['link']['window']
    d = job.descriptor
    spec_root = os.path.dirname(os.path.dirname(os.path.abspath(__import__('vfxhost').__file__)))
    knob_map = ''.join('%d,' % (-1 if k is None else k) for k in job.knobs)
    defines = ['-DVFX_STATE_BYTES=%d' % d['state_size'], '-DVFX_BUFFER_BYTES=%d' % job.memory['buffer_bytes'],
               '-DVFX_NPARAMS=%d' % len(job.knobs), '-DVFX_KNOB_MAP=%s' % knob_map,
               '-DVFX_RATE_HZ=%d.0f' % job.profile['audio']['rate'], '-DVFX_HAS_DRY=0']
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
        f.write(LINKER.format(origin=origin, length=length))
    _run([job.zig, 'ld.lld', '-T', ld, '--gc-sections', '--undefined=Init', '--undefined=Process', '-o', elf, *objects],
         'link (does the effect fit the %s window?)' % block['menu'])
    secs, syms = read_elf(elf)
    if secs.get('.data', (0, 0, b''))[1]:
        raise ValueError('initialised static data: the loader does not copy it')
    at, _, code = secs.get('.text', (None, 0, b''))
    if at != int(origin, 16):
        raise ValueError('the code is not at the block\'s window')
    return code, syms['Init'] | 1, syms['Process'] | 1


def display(p):
    if 'f3' in p:
        return p['f3']
    if p.get('switch') or [o.lower() for o in p.get('options', [])] == ['off', 'on']:
        return 0
    if 'options' in p:
        return NUMBER[0]
    values = [p[k] for k in ('min', 'max', 'step', 'default')]
    decimals = next((n for n in (0, 1) if all(abs(v - round(v, n)) < 1e-6 for v in values)), 2)
    if p.get('unit') in DISPLAY:
        return DISPLAY[p['unit']][bool(decimals)]
    return NUMBER[decimals]


def metadata(manifest):
    params = manifest['params']
    for what, text, limit in ([('name', manifest['name'], NAME_LEN), ('category', manifest.get('category', ''), CATEGORY_LEN)]
                              + [('knob', p['name'], PARAM_LEN) for p in params]):
        if len(text) > limit:
            raise ValueError('%s "%s" is longer than the %d characters this pedal takes' % (what, text, limit))
    strings, seen = bytearray(), {}

    def s(t):
        if t not in seen:
            seen[t] = len(strings)
            strings.extend(t.encode('latin1') + b'\0')
        return seen[t]
    name, category = s(manifest['name']), s(manifest.get('category', 'Effect'))
    out = bytearray(struct.pack('<Ii', int(manifest['id'], 16), -1) + bytes([len(params), 0xff, 0xff, 0xff])
                    + struct.pack('<HH', name, category))
    names = [p['name'] for p in params]
    for p in params:
        f2 = p.get('f2', 0)
        if 'sync' in p:
            f2 = 0x10 | names.index(p['sync'])
        else:
            back = [n for n, q in enumerate(params) if q.get('sync') == p['name']]
            if back:
                f2 = 0x20 | back[0]
        out += struct.pack('<HH4f4B', 0xffff, s(p['name']), p['min'], p['max'], p['step'], p['default'], p['idx'],
                           p.get('f1', 0xff), f2, display(p))
    out += strings
    return bytes(out) + b'\xff' * (-len(out) % 4)


def record(job):
    code, init, process = link(job)
    code += bytes(-len(code) % 4)
    entry = struct.pack('<6I', 0x24, len(code), 0x24 + len(code), 0, init, process) + STUB + code
    return struct.pack('<II', len(entry), 0) + entry + metadata(job.manifest)
