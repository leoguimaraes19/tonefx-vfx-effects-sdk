# pocketmaster: Sonicake Pocket Master, custom firmware CFW1.1 (base V1.3.3)

Experimental. Add `"pocketmaster": {}` to a manifest's `targets` to build for it.

| | |
|---|---|
| Processor, audio | Cortex-M4 (the DSP), 44.1 kHz, up to 64 stereo frames |
| Knobs | 8 |
| Blocks | GATE, FX1 (pre), MOD, DLY |
| Memory | one window per block for code, state and buffer; containers up to 2696 bytes |

**Toolchain:** Zig. **No emulator in the SDK yet** (the checks against the firmware need the manufacturer's image, which
is not distributed). Needs the custom firmware on the pedal.
