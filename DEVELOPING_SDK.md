# Developing the ToneFX VFX Effects SDK

To write effects, see the [README](README.md).

## Developing the SDK

```sh
python3 tools/toolchain.py                              # venv with the compiler in .toolchain/venv
. .toolchain/venv/bin/activate && pytest
python tools/sync_spec.py ../vfx-guitar-plugin-spec     # refresh the pinned specification
```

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
