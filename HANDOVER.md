# Handover

Written 2026-12-26 in a cloud session, for picking this up on the development Pi with a badge plugged in.

## Where it is

Version 0.2.0 passes its tests on a PC. Brian has been through all the checks in part 2 on a 2026 badge with
ordinary firmware (2026-12-27). Changed since then: the category is under the list, the battery fills and empties
while it charges, and its % holds steady under a heavy load.

It starts by itself on both of Brian's 2026 badges (`/autoexec.bat`, part 3). `app.py` is now a small loading screen,
which stops the badge's spinning logo, and the app itself is `home.py`. Timed on the dev badge from a reset, one run
each: the home screen showed after 16 s before; now the loading screen shows after 8.7 s and the home screen is ready
after 11.

**Releases:** `tools/make_release.py`, in three steps: build, `--commit` (tag, here only), then `--push` once the files have
been tried on a badge. The GitHub release is made with gh. 0.2.0 was the first, on 2026-12-27.

**To put it on a badge now:** `python3 tools/build.py`, then copy the files in `build/home_sweet_home`, and remove
`home.py`, `model.py` and `clock.py` from the badge if they are there. The file list in part 1 is the old one.

What it does and its controls: [README.md](README.md). Choices made and what to check: [PLAN.md](PLAN.md).

## Rules

- Ask Brian before copying to a badge, resetting it or opening a REPL on it.
- Work goes straight to `main`. The repository is public.
- Python / MicroPython only, and no custom firmware.
- Say plainly what was tested only on a PC.

## 1. Put it on the badge

```
git clone https://github.com/Corteil/home-sweet-home ~/Code/home-sweet-home    # or git pull
cd ~/Code/home-sweet-home
ls -l /dev/serial/by-id/                # which badge, and which port
mpremote connect PORT fs ls :/          # is there an autoexec.bat already? If so, keep a copy
mpremote connect PORT fs mkdir :/apps/home_sweet_home
mpremote connect PORT fs cp __init__.py app.py model.py clock.py metadata.json :/apps/home_sweet_home/
mpremote connect PORT reset
mpremote connect PORT                   # watch for errors; Ctrl-] leaves
```

Open **Home Sweet Home** from the badge's menu. No autostart yet.

## 2. Check, in this order (all passed 2026-12-27)

1. It opens, and the screen looks like [docs/screens.png](docs/screens.png).
2. The shortcut names are big enough to read.
3. Joystick, C, F and the four shortcut buttons. Hold a shortcut button to set it.
4. Holding for 0.7 s feels right (`HOLD` in `app.py`).
5. Open an app, close it with F: the home screen should stay where it was, and nothing else should open.
6. The clock sets itself over Wi-Fi without freezing the menu for long.
7. Battery % and charging, on and off USB.
8. Restart: shortcuts and settings are still there.
9. An SD card and a hexpansion, in and out.
10. How quick a move feels, and free memory (`gc.mem_free()`).

## 3. Then autostart

```
echo "Home Sweet Home" > /tmp/autoexec.bat
mpremote connect PORT fs cp /tmp/autoexec.bat :/autoexec.bat
mpremote connect PORT reset
```

The badge's own launcher reads the first line and opens the first app whose name contains it, capitals and all. If
there is none, or it won't start, the badge stays on its own menu. To undo:
`mpremote connect PORT fs rm :/autoexec.bat`. Holding F also gives the badge's own menu.

**Don't switch profiles in Badge Profiles** unless the profile was saved with Home Sweet Home loaded: the switch
would unload it.

## 4. After that: profiles (suggested, Brian hasn't agreed to it yet)

Brian likes profiles but doesn't want a big app. The suggestion:

- **Here, light ones.** Four fixed names (Home, Camp, Work, Play) and a Profile line at the top of Home settings.
  Each keeps its own shortcuts, favourites, hidden apps, order and starting category. Clock, time zone, battery,
  recent / most used and the apps' categories are shared. No restart, no files moved. A guess: 1-2 KB more compiled
  (it is about 15 KB now). It belongs in `model.py`; today's `home.json` must load as the first profile.
- **[Badge Profiles](https://github.com/Corteil/tildagon-badge-profiles) stays a separate app** for loading apps,
  the badge's settings and Wi-Fi (about 28 KB compiled).
- **A fix there:** it should never unload Home Sweet Home. In its `badge.py`, only `self.me` (its own folder) is
  left alone now, in `places()` and `loaded()`. A profile that already lists `home_sweet_home` must still work.
- Later, perhaps: the home screen follows Badge Profiles' current profile, by name.

Also offered and not answered: the setting "Hidden apps: Hidden" could read "Show hidden: No".

## Tests on the Pi

```
git clone --depth 1 -b v2.2.1-rc1 https://github.com/emfcamp/badge-2024-software ~/Code/badge-fw-2.2.1-rc1
python3 -m venv ~/.local/share/venvs/hsh
~/.local/share/venvs/hsh/bin/pip install pygame-ce wasmtime requests pillow
export BADGE_FIRMWARE=~/Code/badge-fw-2.2.1-rc1
python3 tests/test_rules.py
~/.local/share/venvs/hsh/bin/python tests/test_app.py
~/.local/share/venvs/hsh/bin/python tests/render.py     # draws docs/screens.png: look at it
```

Not tried on a Pi yet. `test_app.py` prints an error about `nothing_here`: that is its deliberately broken app.
To check it compiles, use the badge's own mpy-cross (1.28): `mpy-cross -march=xtensawin -o /tmp/x.mpy app.py`.

## Things that aren't obvious

- Apps open when a button is **released**, so the app never sees the press.
- 2026 badge buttons repeat their "down" event while held; the joystick doesn't. Hence `Held` in `app.py`.
- Coming back from an app, buttons still down are ignored (`back()`), or the F that closed it would act here too.
- It redraws only for a change, except when the HDMI mirror or the badge's moving background is on.
- The badge works out its battery % from the voltage alone, which drops under a load: 0.1 V is 16%. `Battery` in
  `model.py` gives the highest reading of the last 5 minutes.
- **Power** is our own page in place of the badge's Power Off (`end()` in `home.py`, tried on both badges). On USB the
  badge can't turn itself off, so it says "Safe to unplug". There is no Sleep: apps can't turn the screen's light off.
- The app store takes only Badge, Music, Media, Apps, Games, Background and Pattern (what it refuses, and why:
  https://apps.badge.emfcamp.org/v1/failures). So **Utilities** is ours: `TOOLS` in `model.py` names the apps.
- **Sideloaded**: an app the store installed has a `tildagon.json`, and a `metadata.json` with only a name, hidden and
  version. Any other app was put there by hand.
- `model.py` avoids `str.capitalize` and doesn't rely on sorting being stable: MicroPython has neither.
- "Badge settings" is the badge's own Settings, renamed on a copy, so the stock menu still says Settings.
- `tests/badge.py` runs the firmware's real launcher and scheduler on a pretend clock.

## To start the session

> Read HANDOVER.md in ~/Code/home-sweet-home. The badge is plugged in. Put Home Sweet Home on it and go through
> the checks with me.
