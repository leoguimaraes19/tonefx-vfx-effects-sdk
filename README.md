<p align="center">
  <img src="https://raw.githubusercontent.com/ricardojlrufino/vfx-guitar-plugin-spec/main/assets/vfx-logo.webp" alt="VFX logo" width="420">
</p>

# ToneFX VFX Effects SDK

Write a guitar effect once in C, build it for several multi-effects pedals, hear it, install it and publish it on the
[ToneFX marketplace](https://tonefx-hub.com/), by hand or with an AI agent.

**Alpha.** Formats and commands may change. An effect is native code and pedals need unofficial firmware to load it:
flashing can brick a device and void its warranty. You do it at your own risk.

## Pedals

| Target | Pedal | Level | Proof |
|---|---|---|---|
| [`gp150`](docs/targets/gp150.md) | Valeton GP-150, GP-180 (firmware V1.1.1 with VFX) | full | build, emulator; several blocks on the GP-150 |
| [`matribox2pro`](docs/targets/matribox2pro.md) | Sonicake Matribox II Pro running waveod | full | build, emulator only |
| [`pocketmaster`](docs/targets/pocketmaster.md) | Sonicake Pocket Master (custom firmware) | experimental | build |
| [`gp50`](docs/targets/gp50.md) | Valeton GP-50 | planned | none |

## Start

Python 3.10+. The compiler (Zig 0.14) comes with the package.

```sh
python -m venv .toolchain/venv && . .toolchain/venv/bin/activate      # Windows: .toolchain\venv\Scripts\activate
pip install "tonefx-vfx-sdk[emu,preview] @ git+https://github.com/ricardojlrufino/tonefx-vfx-effects-sdk"
vfx-sdk doctor
vfx-sdk init my-effects && cd my-effects
vfx-sdk new soft-drive --template drive
vfx-sdk build soft-drive && vfx-sdk test soft-drive
vfx-sdk preview soft-drive                             # an MP3 over a guitar clip
```

**With an AI agent:** `vfx-sdk init` puts `AGENT.md` (and `CLAUDE.md`) in the folder; open your agent there and say what
effect you want.

## Another pedal or firmware

Is your pedal not in the list? VFX is open to any firmware that can load an effect. The
[VFX Guitar Plugin Specification](https://github.com/ricardojlrufino/vfx-guitar-plugin-spec) is the contract, and it has
what you need to add it, by hand or with an AI agent:

1. Read its [LESSONS.md](https://github.com/ricardojlrufino/vfx-guitar-plugin-spec/blob/main/LESSONS.md) and follow its
   [AGENT.md](https://github.com/ricardojlrufino/vfx-guitar-plugin-spec/blob/main/AGENT.md), the order of work for adding
   VFX to a firmware ([what the firmware must do](https://github.com/ricardojlrufino/vfx-guitar-plugin-spec/blob/main/spec/10-firmware.md)).
   Have the original firmware and a way to recover the pedal before the first write.
2. Describe the pedal as a target ([target profile](https://github.com/ricardojlrufino/vfx-guitar-plugin-spec/blob/main/spec/09-target-profile.md)):
   a folder `src/targets/<id>/` here, with `target.json`, the packer (`pack.py`) and the adapter it compiles.
   `vfx-sdk build` finds it; [`src/targets/pocketmaster/`](src/targets/pocketmaster/) is the smallest example.
3. To cover it in `vfx-sdk test`, add its emulator and a runner in `src/test.py`, and document it in `docs/targets/<id>.md`
   with the level of proof: build, emulator or device.

A target must not carry the manufacturer's firmware, code or tables. Pull requests are welcome.

## Documentation

- [Getting started](docs/getting-started.md): toolchain and the commands
- [Writing an effect](docs/authoring.md)
- [Publishing, and what the SDK may do in your name](docs/publishing.md)
- [Using the SDK from fx-studio or another program](docs/fx-studio-integration.md)
- [AGENT.md](AGENT.md): the guide for AI agents

The contract behind it is the [VFX specification](https://github.com/ricardojlrufino/vfx-guitar-plugin-spec), pinned in
`src/spec/`. Open effects made with it: [tonefx-vfx-oss-effects](https://github.com/ricardojlrufino/tonefx-vfx-oss-effects).

## Developing the SDK

```sh
python3 tools/toolchain.py                              # venv with the compiler in .toolchain/venv
. .toolchain/venv/bin/activate && pytest
python tools/sync_spec.py ../vfx-guitar-plugin-spec     # refresh the pinned specification
```

[MIT](LICENSE); third-party parts in [NOTICE.md](NOTICE.md). Independent project, not affiliated with any manufacturer.
