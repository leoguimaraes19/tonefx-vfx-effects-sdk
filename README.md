# ToneFX VFX Effects SDK

Write a guitar effect once in C, build it for several multi-effects pedals, hear it, install it and publish it on the
[ToneFX marketplace](https://tonefx-marketplace.web.app), by hand or with an AI agent.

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
