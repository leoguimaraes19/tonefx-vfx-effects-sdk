# Writing an effect

An effect is one C source that defines a descriptor (name, block, knobs, memory) and two functions, `init` and `process`.
The complete reference is [`src/spec/include/vfx_effect.h`](../src/spec/include/vfx_effect.h); start from a template
(`src/templates/`).

## The rules (`vfx-sdk check` verifies them)

1. Use the rate you are given (`env->rate`), never a fixed one: pedals run at 44.1 or 48 kHz.
2. Keep everything in the `state` and `buffer` you receive: no static variables that change. Both arrive with any content.
3. No `double` (unless declared with `VFX_NEEDS_DOUBLE`, which some pedals refuse). Write `1.0f`.
4. Only the math of `vfx_math.h`: there is no libc and no libm.
5. Bypass (`io->enabled == 0`) must give the input back, after at most one block. Fade, do not jump. A delay or a reverb
   that keeps sounding declares `VFX_HAS_TAIL` and follows [the tail rules](https://github.com/ricardojlrufino/vfx-guitar-plugin-spec/blob/main/spec/03-tail.md).
6. Order knobs by importance: a pedal with fewer keeps the first ones and holds the rest at the default.

Audio is stereo, interleaved, full scale 1.0, processed in place, at most 64 frames per call. Smooth the knobs over the
block, or turning them clicks. Names: effect up to 15 characters (what pedals show), knob and category up to 11.

## The manifest

```json
{"manifest": 2, "sources": ["effect.c"], "id": "0x7F12AB34",
 "targets": {"gp150": {}, "matribox2pro": {}}}
```

- `id`: what presets store. `vfx-sdk new` draws one in the provisional range; never change it after publishing.
- `targets`: only these are built. Per pedal you may give `"cost"` (gp150: measured when absent), `"blocks"` (alternative
  blocks, in order), and `"params"` (changes by knob name, `{"Time": {"default": 200}}`, `"hidden": true`).
- `cflags`: for example `["-Os"]` when the effect is too big for a slot.

The fields are described in the [specification](https://github.com/ricardojlrufino/vfx-guitar-plugin-spec/blob/main/spec/04-manifest.md).

## Memory and cost

`state_size` goes to fast memory, `buffer_size` to large memory, and both depend on the block and the pedal
([targets](targets/)). `buffer_min` with `VFX_BUFFER_LIMITED` on a knob lets a delay shorten instead of being refused.
A pedal refuses a preset whose effects cost more than 100 together: keep a drive or a modulation under 20.
