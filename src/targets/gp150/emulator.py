# SPDX-License-Identifier: MIT
"""The gp150 record in an emulator (unicorn), run the way the pedal's loader and audio loop do, and its DSP cost.

No firmware image is needed: an effect built by this target calls nothing of the pedal's application. The loader copies
the code to its menu's ITCM window and the constants to the SDRAM window, then the audio loop calls

    void Init(const float *knobs, const uint32_t *beat_ms);
    void Process(float *io, uint16_t nframes, const float *knobs, float *aux,
                 const uint8_t *enabled, const uint32_t *beat_ms, void *extra);

io is `nframes` stereo frames interleaved, 64 per block, at 48 kHz.
"""
import math
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UcError
from unicorn import arm_const as A

BLOCK = 64
RATE = 48000
SENTINEL = 0xA5

MAP = [(0x00000000, 0x00080000),      # ITCM (app + effect code windows)
       (0x1FFF0000, 0x00010000),      # stack below DTCM
       (0x20000000, 0x00020000),      # DTCM
       (0x20200000, 0x00080000),      # OCRAM (app data + effect state windows)
       (0x80000000, 0x04000000),      # SDRAM 64 MB (app, assets, effect buffers)
       (0xE000E000, 0x00001000)]      # SCS (SysTick), for modules that time themselves
STACK_TOP = 0x20000000
SCRATCH = 0x20010000                  # io / aux / knobs / args, in DTCM
STOP = 0x00000FF0                     # 'b .' — return address for every call


class ModuleEmu:
    def __init__(self, entry, window, app=None, measure=True):
        self.entry, self.w = entry, window
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.ctl_set_cpu_model(A.UC_CPU_ARM_MAX)          # Thumb-2 + VFPv5 (vminnm/vrint/vcvt) like the M7
        for base, size in MAP:
            uc.mem_map(base, size)
        if app is not None:
            for va, d in app.segments:
                uc.mem_write(va, d)
        uc.mem_write(STOP, b'\xfe\xe7')
        uc.reg_write(A.UC_ARM_REG_C1_C0_2, uc.reg_read(A.UC_ARM_REG_C1_C0_2) | (0xF << 20))
        uc.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
        self.faults = []
        uc.hook_add(UC_HOOK_MEM_INVALID, self._fault)
        w = window
        if measure:
            if w.iram_size:
                uc.mem_write(w.iram, bytes([SENTINEL]) * w.iram_size)
            if w.sram_size:
                uc.mem_write(w.sram, bytes([SENTINEL]) * w.sram_size)
        uc.mem_write(w.code, entry.code)
        if entry.const:
            uc.mem_write(w.sram, entry.const)
        self.knobs = [p.default for p in entry.params]
        self.slots = [0.0] * 15
        for p in entry.params:
            self.slots[p.idx] = p.default
        self.beat_ms = 500
        self.instructions = 0
        # an instruction budget makes unicorn count every instruction (2-3x slower); live play turns
        # it off (measure=False) - those modules already ran under the budget in check / selftest
        self.budget = 20_000_000 if measure else 0
        # Init's second argument: &beat_ms for ordinary effects; the CAB IR and NS ClONE engines
        # read it as a pointer to their data instead (see core.cab), and set this to override it
        self.init_arg = None

    def _fault(self, uc, access, addr, size, value, data):
        self.faults.append((access, addr, size, uc.reg_read(A.UC_ARM_REG_PC)))
        return False

    def set(self, name, value):
        for p in self.entry.params:
            if p.name.lower() == name.lower():
                self.slots[p.idx] = float(value)
                return
        raise KeyError(name)

    def _call(self, fn, args, stack_args=(), budget=None):
        uc = self.uc
        budget = self.budget if budget is None else budget
        sp = STACK_TOP - 0x100
        for i, v in enumerate(stack_args):
            uc.mem_write(sp + 4 * i, struct.pack('<I', v))
        for r, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), args):
            uc.reg_write(r, v)
        uc.reg_write(A.UC_ARM_REG_SP, sp)
        uc.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        try:
            uc.emu_start(fn | 1, STOP, count=budget)
        except UcError as e:
            raise RuntimeError('module faulted at pc=%#x: %s %s' % (uc.reg_read(A.UC_ARM_REG_PC), e,
                                                                   ['%#x' % f[1] for f in self.faults[:4]]))
        if budget and uc.reg_read(A.UC_ARM_REG_PC) & ~1 != STOP:
            raise RuntimeError('module did not return within %d instructions' % budget)

    def _write_args(self):
        uc = self.uc
        uc.mem_write(SCRATCH + 0x1000, struct.pack('<15f', *self.slots))                 # knobs
        uc.mem_write(SCRATCH + 0x1100, struct.pack('<IIII', self.beat_ms, 0, 0, 0))     # beat, extra
        return SCRATCH + 0x1000, SCRATCH + 0x1100

    def init(self):
        knobs, beat = self._write_args()
        self._call(self.entry.init, (knobs, beat if self.init_arg is None else self.init_arg))

    def process(self, left, right=None, enabled=True, aux=None):
        """one block (up to 64 frames); returns (left, right) lists of floats"""
        right = left if right is None else right
        n = len(left)
        uc = self.uc
        knobs, beat = self._write_args()
        io, auxp, en = SCRATCH, SCRATCH + 0x400, SCRATCH + 0x1200
        inter = [v for pair in zip(left, right) for v in pair]
        uc.mem_write(io, struct.pack('<%df' % (2 * n), *inter))
        a = aux if aux is not None else inter
        uc.mem_write(auxp, struct.pack('<%df' % len(a), *a))
        uc.mem_write(en, bytes([1 if enabled else 0, 0, 0, 0]))
        self._call(self.entry.process, (io, n, knobs, auxp), (en, beat, beat + 4))
        out = struct.unpack('<%df' % (2 * n), uc.mem_read(io, 8 * n))
        return list(out[0::2]), list(out[1::2])

    def process_raw(self, inter, enabled=True):
        """one block as raw bytes (interleaved little-endian float32 L/R, up to 64 frames) -> bytes;
        what the live chain uses, so samples go from one module to the next without Python floats"""
        n = len(inter) // 8
        uc = self.uc
        knobs, beat = self._write_args()
        io, auxp, en = SCRATCH, SCRATCH + 0x400, SCRATCH + 0x1200
        uc.mem_write(io, inter)
        uc.mem_write(auxp, inter)
        uc.mem_write(en, b'\x01\0\0\0' if enabled else b'\0\0\0\0')
        self._call(self.entry.process, (io, n, knobs, auxp), (en, beat, beat + 4))
        return bytes(uc.mem_read(io, 8 * n))

    def ram_used(self):
        """(ocram bytes, sdram bytes): highest offset in each window the module changed"""
        def high(base, size, skip=0):
            if not size:
                return 0
            d = bytes(self.uc.mem_read(base, size))
            for i in range(size - 1, skip - 1, -1):
                if d[i] != SENTINEL:
                    return i + 1
            return skip
        return high(self.w.iram, self.w.iram_size), high(self.w.sram, self.w.sram_size, len(self.entry.const))


def sine(freq, n, amp=0.5, phase=0):
    return [amp * math.sin(2 * math.pi * freq * (phase + i) / RATE) for i in range(n)]

# emulated instructions per block of one unit of DSP cost: the 10th percentile of 143 factory effects (median 4029,
# p10 3055, p90 4646), so that the estimate of a new effect is on the safe side. A preset above 100 is refused.
INSTR_PER_COST = 3000


class Window:
    """one block of the profile (target.json)"""

    def __init__(self, block):
        link = block['link']
        self.code = int(link['code'][0], 16)
        self.iram, self.iram_size = int(link['fast'], 16), block['memory']['fast']
        self.sram, self.sram_size = int(link['large'], 16), block['memory']['large']


class Param:
    def __init__(self, name, min, max, step, default, idx):
        self.name, self.min, self.max, self.step, self.default, self.idx = name, min, max, step, default, idx


class Entry:
    """the record, as far as running it needs"""

    def __init__(self, raw):
        total, code_off, code_size, meta = struct.unpack_from('<4I', raw, 4)
        self.hid, _, self.init, self.process, magic = struct.unpack_from('<5I', raw, 0x14)
        if magic != 0xFFAA55AA or total != len(raw) or meta != 0x34:
            raise ValueError('not a gp150 record')
        self.id, name, _, _, self.cost, count, at = struct.unpack_from('<IIIiHHI', raw, meta)
        self.name = self._text(raw, name)
        self.params = []
        for i in range(count):
            label, lo, hi, step, default, idx = struct.unpack_from('<I4fB', raw, at + 24 * i)
            self.params.append(Param(self._text(raw, label), lo, hi, step, default, idx))
        self.code, self.const = raw[code_off:code_off + code_size], raw[code_off + code_size:]

    @staticmethod
    def _text(raw, o):
        return raw[o:raw.index(b'\0', o)].decode('latin1')


def estimate_cost(entry, window, blocks=48):
    """(emulated instructions per block, cost units): the worst of the knobs at default, maximum and minimum. 48 blocks,
    because an effect with a long analysis window only reaches its full load after several"""
    worst = 0
    for setting in ('default', 'max', 'min'):
        m = ModuleEmu(entry, window, measure=False)
        count = [False, 0]

        def hook(uc, address, size, data, count=count):
            if count[0]:
                count[1] += 1
        m.uc.hook_add(UC_HOOK_CODE, hook)
        if setting != 'default':
            for p in entry.params:
                m.set(p.name, getattr(p, setting))
        m.init()
        for b in range(blocks):
            count[0] = b >= blocks // 2
            m.process(sine(220.0, BLOCK, 0.5, b * BLOCK))
        worst = max(worst, count[1] / (blocks - blocks // 2))
    return worst, max(1, math.ceil(worst / INSTR_PER_COST))
