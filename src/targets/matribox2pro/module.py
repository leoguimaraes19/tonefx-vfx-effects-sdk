# SPDX-License-Identifier: MIT
"""A linked ELF of a waveod block -> the form the loader of waveod takes (engine/module_loader.h).

Adapted from convert() of waveod's tools/wvfx.py (MIT, Copyright (c) 2026 Marcos Medeiros, waveod v0.2.1 commit
731a8ec): that file imports waveod's Studio and its toolchain finder, so it cannot be imported here. The logic is the
same; the errors are ValueError instead of exit.
"""
import struct

REGIONS = ['ER_IROM', 'ER_SROM', 'ER_IRAM', 'ER_SRAM']
FLAGS = {'ER_IROM': 6, 'ER_SROM': 2, 'ER_IRAM': 3, 'ER_SRAM': 3}
ABS32 = {2, 38}                                  # R_ARM_ABS32, R_ARM_TARGET1
PC_REL = {3, 4, 5, 6, 7, 8, 9, 10, 11, 25, 26, 27, 28, 29, 30, 41, 42, 49, 50, 51, 52, 53, 54, 55, 56, 57, 81,
          82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 102, 103}
WVFX_MAGIC, MODULE_MAGIC = 0x58465657, 0xFFAA55AA


def fail(message):
    raise ValueError(message)


class Elf:
    def __init__(self, b):
        self.b = b
        shoff, = struct.unpack_from('<I', b, 32)
        shnum, shstrndx = struct.unpack_from('<HH', b, 48)
        self.secs = [list(struct.unpack_from('<10I', b, shoff + 40 * i)) for i in range(shnum)]
        so = self.secs[shstrndx][4]
        self.names = [b[so + s[0]:b.index(b'\0', so + s[0])].decode() for s in self.secs]
        self.index = {n: i for i, n in enumerate(self.names)}
        self.syms = []
        if '.symtab' in self.index:
            st = self.secs[self.index['.symtab']]
            strs = self.secs[st[6]]
            for j in range(st[5] // 16):
                nm, val, size, info, other, shndx = struct.unpack_from('<IIIBBH', b, st[4] + 16 * j)
                self.syms.append((b[strs[4] + nm:b.index(b'\0', strs[4] + nm)].decode(), val, shndx))

    def data(self, i):
        s = self.secs[i]
        return None if s[1] == 8 else bytearray(self.b[s[4]:s[4] + s[5]])


# ---------------------------------------------------------------- build

def convert(raw):
    """the linked ELF -> the loader's form; (bytes, region sizes, relocations kept)"""
    e = Elf(raw)
    for name, _, shndx in e.syms[1:]:
        if shndx == 0 and name:
            fail('undefined symbol %r: a block has no library (sdk/wvfx.h helpers, or write it)' % name)
    regions = {}
    for n in REGIONS:
        if n in e.index and e.secs[e.index[n]][5]:
            regions[n] = (e.index[n], e.secs[e.index[n]], e.data(e.index[n]))
    for n in ('ER_IRAM', 'ER_SRAM'):
        if n in regions:
            fail('%s has %d bytes: mutable statics; a block keeps its state in state / buffer (sdk/wvfx.h)'
                     % (n, regions[n][1][5]))
    kept = {e.index[n] for n in REGIONS if n in e.index}
    for i, (n, s) in enumerate(zip(e.names, e.secs)):
        if s[1] in (1, 8) and s[2] & 2 and s[5] and i not in kept:
            fail('allocated section %s outside the regions of src/sdk/wvfx.ld' % n)
    if 'ER_IROM' not in regions:
        fail('no code')
    hdr = regions['ER_IROM'][2]
    if struct.unpack_from('<I', hdr, 4)[0] != WVFX_MAGIC or struct.unpack_from('<I', hdr, 0x24)[0] != MODULE_MAGIC:
        fail('the header (sdk/wvfx_module.c) is not first in ER_IROM')

    def region_of(addr):
        n = REGIONS[addr >> 28] if addr >> 28 < 4 else None
        if n not in regions:
            return None
        s = regions[n][1]
        return n if s[3] <= addr <= s[3] + s[5] else None

    rels = []
    for n, s in zip(e.names, e.secs):
        if s[1] == 4:
            fail('RELA relocations (%s) are not taken' % n)
        if s[1] != 9 or e.names[s[7]] not in regions:
            continue
        _, tsec, tdata = regions[e.names[s[7]]]
        for j in range(s[5] // 8):
            P, info = struct.unpack_from('<II', e.b, s[4] + 8 * j)
            t, sym = info & 0xff, e.syms[info >> 8]
            if t in (0, 40):
                continue
            if t in ABS32:
                o = P - tsec[3]
                T = struct.unpack_from('<I', tdata, o)[0]
                r = region_of(T & ~1)
                if r is None:
                    if sym[2] == 0xfff1:
                        continue
                    fail('an address at %#x points outside the module (%#x, %s)' % (P, T, sym[0]))
                struct.pack_into('<I', tdata, o, T - (regions[r][1][3] & 0xf0000000))
                rels.append((P, REGIONS.index(r)))
            elif t in PC_REL:
                src = region_of(P)
                dst = region_of(sym[1] & ~1) if sym[2] not in (0, 0xfff1) else src
                if dst != src:
                    fail('a PC-relative reference from %s to %s (%s): the loader cannot place it' % (src, dst, sym[0]))
            else:
                fail('relocation type %d at %#x (%s): build without movw / movt and PIC' % (t, P, sym[0]))

    order = [n for n in REGIONS if n in regions]
    shstr = bytearray(b'\0')

    def sname(t):
        o = len(shstr)
        shstr.extend(t.encode() + b'\0')
        return o
    ehsize, phsize = 52, 32
    start = ehsize + phsize * len(order)
    body, sh, ph, index = bytearray(), [[0] * 10], [], {}
    for n in order:
        _, s, d = regions[n]
        while (start + len(body)) % 8:
            body.append(0)
        off = start + len(body)
        if d is not None:
            body += d
        index[n] = len(sh)
        sh.append([sname(n), 1 if d is not None else 8, FLAGS[n], s[3], off, s[5], 0, 0, 8, 0])
        ph.append((1, off, s[3], s[3], s[5] if d is not None else 0, s[5], {6: 5, 2: 4, 3: 6}[FLAGS[n]], 8))
    symtab, region_sym = bytearray(16), {}
    for n in order:
        region_sym[REGIONS.index(n)] = len(symtab) // 16
        symtab += struct.pack('<IIIBBH', 0, regions[n][1][3], 0, 3, 0, index[n])
    rel = b''.join(struct.pack('<II', P, region_sym[r] << 8 | 2) for P, r in sorted(rels))

    def add(name, typ, data, link=0, info=0, align=4, entsize=0):
        while (start + len(body)) % 4:
            body.append(0)
        off = start + len(body)
        body.extend(data)
        sh.append([sname(name), typ, 0, 0, off, len(data), link, info, align, entsize])
        return len(sh) - 1
    symi = add('.symtab', 2, symtab, 0, len(symtab) // 16, 4, 16)
    sh[symi][6] = add('.strtab', 3, b'\0', align=1)
    add('.rel.dyn', 9, rel, symi, 0, 4, 8)
    name_at = sname('.shstrtab')
    shi = add('.shstrtab', 3, bytes(shstr), align=1)
    sh[shi][0], sh[shi][5] = name_at, len(shstr)
    body[sh[shi][4] - start:] = bytes(shstr)
    while (start + len(body)) % 4:
        body.append(0)
    shoff = start + len(body)
    out = bytearray(b'\x7fELF\x01\x01\x01' + b'\0' * 9 + struct.pack(
        '<HHIIIIIHHHHHH', 2, 40, 1, 0, ehsize, shoff, 0x05000400, ehsize, phsize, len(ph), 40, len(sh), shi))
    for p in ph:
        out += struct.pack('<8I', *p)
    out += body
    for s in sh:
        out += struct.pack('<10I', *s)
    return bytes(out), {n: regions[n][1][5] for n in order}, len(rels)
