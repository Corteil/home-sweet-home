# Home Sweet Home

An unofficial home screen for the [Tildagon](https://tildagon.badge.emfcamp.org/) badge. It runs on top of
the badge's own launcher and doesn't replace the firmware, so no custom firmware is needed.

![The screens](docs/screens.png)

**Status:** version 0.2.1. Used on 2024 and 2026 badges, the 2026 ones with ordinary firmware (v2.2.1-rc1) too.

- Date, time, Wi-Fi and battery
- Apps in categories: the app store's, Utilities, Sideloaded (not from the store), SD card, hexpansions and the
  badge's own
- Order: A to Z, most recent, most used, or your own
- Four shortcut buttons on the 2026 badge

## Install

1. Copy `__init__.py`, `app.py`, `home.py`, `model.py`, `clock.py` and `metadata.json` to `/apps/home_sweet_home/`:

   ```
   mpremote connect auto fs mkdir :/apps/home_sweet_home
   mpremote connect auto fs cp __init__.py app.py home.py model.py clock.py metadata.json :/apps/home_sweet_home/
   ```

2. Restart the badge and open **Home Sweet Home** from its menu.
3. To have it open by itself, turn on **Auto start** in Home settings.
   Turn it off there to go back.

Keep it on the badge, not on an SD card: a card is mounted too late.

## Controls

| Control | 2026 badge | 2024 badge |
|---|---|---|
| Joystick | Up / down: pick an app. Left / right: category | The same |
| C, or joystick press | Open. Hold: the app's menu | The same |
| F | Back to the first category. Hold: the badge's own launcher | The same |
| A, B, D, E | Open their app. Hold: give the button the picked app | Up, right, down, left |

The four shortcuts are named on the screen; **Shortcuts: Hidden** in Home settings leaves more room for the list, and
the buttons still work. On a keyboard, 1 to 4 are the shortcuts A, B, D and E, and a letter jumps to the next app starting with it.

An app's menu has Favourite, Shortcut, Category, Change order and Hidden. **Home settings** is the last thing in System;
**Badge settings**, also there, is the badge's own Settings. **Power** turns the badge off or restarts it.

**Auto start**, in Home settings, opens Home Sweet Home as the badge starts. It is the badge's own `/autoexec.bat`;
Off renames that to `autoexec.off`. If it already names another app, it asks first; that is kept as `autoexec.other` and comes back with Off.

## Good to know

- It sets the badge's clock from the internet when there is Wi-Fi, once each time it starts.
- A shortcut to an app on a card or hexpansion is kept, dimmed, while that isn't plugged in.
- Its settings are in `home.json` in its folder.
- Two SD cards: apps on the second may not start, as both folders are called `sdcard_apps`.

## Tests

```
python3 tests/test_rules.py             # also runs in MicroPython
pip install pygame-ce wasmtime requests pillow
export BADGE_FIRMWARE=~/badge-2024-software     # a checkout of the firmware
python3 tests/test_app.py               # on the firmware's own launcher and buttons
python3 tests/render.py                 # draws docs/screens.png
```

`model.py` has the rules, `clock.py` the time, `app.py` the screen and buttons. What is left to do is in
[PLAN.md](PLAN.md).

## Licence

MIT, see [LICENSE](LICENSE).
