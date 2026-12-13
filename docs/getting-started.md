# Getting started

## Toolchain

| What | Needed for | How |
|---|---|---|
| Python 3.10+ | everything | python.org, or your system's package |
| Zig 0.14 | compiling, for every pedal and for this computer | installed by pip (`ziglang`); `$ZIG` overrides it |
| unicorn | `test`, and the DSP cost of a gp150 effect | extra `[emu]` |
| numpy, soundfile | `preview` | extra `[preview]` |
| mido, python-rtmidi | `install` | extra `[pedal]` (Linux also needs ALSA headers) |

**Where it all goes:** Python packages and the Zig compiler live in the virtual environment (suggested:
`.toolchain/venv`; in a checkout of the SDK, `python3 tools/toolchain.py` creates it). What Zig compiles once is cached in
your user's cache (`~/.cache/zig` on Linux), shared by all your projects. The marketplace authorization is kept in
`~/.config/tonefx-vfx/`, so it never ends up in a project folder.

No ARM toolchain, no firmware image and no other repository is needed. `vfx-sdk doctor` says what is missing.
Developed and tested on Linux; Windows and macOS are not verified yet.

## A workspace

`vfx-sdk init` creates:

```
vfx-sdk.json     {"effects": "effects", "dist": "dist", "build": "build"}; "prebuild" may name a Python script
AGENT.md         the guide for AI agents (CLAUDE.md points to it)
effects/<name>/  manifest.json, effect.c, and optionally test.json, publish.json, cover.webp
```

`dist/<name>.vfx` is the file a pedal's installer reads; it holds one build per pedal.

## Commands

| Command | What it does |
|---|---|
| `doctor` | what is installed and what is missing |
| `init [folder]`, `new NAME --template T` | a workspace, an effect |
| `check [effect]` | the rules of a portable effect, run on this computer |
| `build [effect] [--target T]` | the `.vfx`; per pedal, the size or why it does not fit |
| `test [effect] [--target T]` | the pedal's emulator against this computer, bit for bit |
| `info FILE.vfx` | what a file holds |
| `preview EFFECT [--clip C] [--set KNOB=V]` | an MP3 over a guitar clip |
| `install EFFECT --slot N`, `install --list` | a pedal over USB-MIDI (asks first) |
| `login`, `whoami`, `logout`, `publish`, `status`, `withdraw` | the marketplace ([publishing](publishing.md)) |

Every command takes `--json`.

A `test.json` chooses which knobs move during `test`: `{"changes": {"100": {"Drive": 90}}, "blocks": 900}` (block
number to knob values). Without it every knob sweeps its range.
