# matribox2pro: Sonicake Matribox II Pro (QME-200) running waveod

The target is [waveod](https://github.com/zxmarcos/waveod), the open firmware, not the factory firmware.

| | |
|---|---|
| Processor, audio | Cortex-M7, 44.1 kHz, blocks of up to 64 frames |
| Knobs | 15 |
| Record | a module of waveod's library (an ELF in its loader's form) |
| Memory | state in the pedal's state pool, buffer in the shared SDRAM pool |

**Toolchain:** Zig only (waveod's own build uses the Arm Toolchain for Embedded, not needed here). The block headers and
the block emulator of waveod are inside the SDK. **Emulator:** `[emu]`; it runs the module placed as the loader places it.

**Proof: build and emulator only. Nothing was written to a pedal,** and you cannot install these effects on one yet: the
VFX protocol for waveod is not part of a published waveod release. `vfx-sdk install` does not cover this target, and the
marketplace does not distribute it yet.

## Tempo sync

See [authoring](../authoring.md#tempo-sync) for the general rule. The index of the figure is the convention of waveod's
own blocks. Not checked on a pedal with an effect built by this SDK.
