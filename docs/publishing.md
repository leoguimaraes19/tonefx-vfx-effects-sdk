# Publishing

```sh
vfx-sdk preview soft-drive                   # listen first: what you heard is what the listing plays
vfx-sdk login                                # once per computer, for 30 days
vfx-sdk publish soft-drive --description "..." --price 0 --license MIT
vfx-sdk status
```

You need an account on the [marketplace](https://tonefx-hub.com/) with publishing access ("Solicitar Acesso"). What you send goes to a **review queue**; an
administrator tests it and approves or refuses it. The marketplace distributes the gp150 build today.

`--license` publishes the source under that licence; without it the source stays private (the reviewer reads it either
way). `--tested-on-device` records that you heard this build on the pedal; without it the submission says it was not.
`publication.json`, written in the effect folder, keeps the listing: commit it with the effect.

## What this tool may do in your name

You never give the SDK your password or your sign-in. `login` works like this:

1. the SDK creates an **identity of its own**, anonymous, which on its own can do nothing;
2. you open the address it shows, sign in to the marketplace **in your browser**, type the code from your terminal and
   authorize it;
3. for 30 days that identity may **send effects for review in your name, and withdraw a pending one**. Nothing else.

It cannot use your credits, buy, download a `.vfx`, take an effect off the shelf, change your account or publish for
anybody else, even if your account is an administrator's. The marketplace's security rules enforce this, not this code.

- **Revoke** with `vfx-sdk logout`, or on `https://tonefx-marketplace.web.app/#/authorize-agent`.
- **Never authorize a link or a code somebody sent you.** Only the one your own `vfx-sdk login` just printed.
- The identity is kept in `~/.config/tonefx-vfx/credentials.json` (readable only by you). Code you build and run (an
  effect from somebody else) could read it, and with it send submissions in your name until you revoke it.
- The Firebase configuration inside the SDK is the public one of the website; it grants nothing. No key of the
  marketplace is in this repository (a test checks).

## Automation

An account dedicated to an automation, with only `publish`, may be used with `VFX_SDK_REFRESH_TOKEN`. That token is a
full sign-in of that account: keep it in your CI's secrets, never in a file of the repository.

## Testing against the emulators

With fx-studio's `firebase/` emulators (auth, firestore, storage; project `demo-fxstudio`):

```sh
VFX_SDK_EMULATOR=1 VFX_SDK_PROJECT=demo-fxstudio pytest tests/test_marketplace.py
```
