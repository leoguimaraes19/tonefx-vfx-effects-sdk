# Using the SDK from another program (fx-studio)

The command line with `--json`, or the Python package:

```python
from tonefx_vfx import build, preview, package, workspace

build.targets()                                   # {id: profile}
build.build(effect_dir, 'dist', ['gp150'])        # {'effect', 'file', 'targets': [{'target', 'ok', 'message'}]}
build.container('dist/x.vfx', 'gp150')            # (resolved manifest, container bytes)
```

Building and testing **run the effect's native code on this computer**: a server must call them in its sandbox, as
fx-studio's builder does.

## What changing fx-studio's build would take (not done yet)

fx-studio's editor writes effects in the GP-150's own interface (`Init` / `Process`, `vfx1_module.h`, compiled by
`devices/fx-valeton-gp150/core/sdk.py`). The SDK builds the portable interface (`vfx_effect.h`). To move effect creation:

1. templates, the AI guide (`aiguide.py`) and the MCP's `get_sdk` describe the portable interface;
2. a project keeps a `"manifest": 2` with `targets`; `projects.py` builds through `tonefx_vfx.build` in the sandbox;
3. the test tab plays the result of the SDK's emulator (`targets/gp150/emulator.py`);
4. projects in the old interface keep building with the old path: there is no automatic translation.

Firmware export and flashing stay in fx-studio.
