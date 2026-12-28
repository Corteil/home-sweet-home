"""The app on the badge's own launcher, scheduler and buttons: see badge.py."""
from badge import *                 # noqa: F401,F403

for _n, _c in (("Ace Commander", "Games"), ("Snake", "Games"), ("Tetris", "Games"),
               ("Gallery", "Media"), ("Radio", "Music")):
    put("/apps/" + _n.replace(" ", "_"), _n, _c)
put("/apps/Broken", "Broken", "Games", body="import nothing_here\n")
put("/apps/Stored", "Stored", manifest="Badge")
put("/sdcard/sdcard_apps/Files", "Files", "Apps")
install()
clock_at[0] = 946684800             # the badge's clock before anything sets it
stock, h = start()
from system.launcher.events import (AppDirAddedNotificationEvent,       # noqa: E402
                                    AppDirRemovedNotificationEvent)
from system.hexpansion.events import (HexpansionAppLauncherAddEvent,    # noqa: E402
                                      HexpansionAppRequestStartEvent)


def picked():
    return h.items[h.sel]["name"]


def front():
    a = scheduler.foreground_stack[-1]
    return getattr(a, "real", a)               # ours is behind its loading screen


def close():
    """The app in front closes; back at the home screen."""
    scheduler.foreground_stack[-1].minimise()
    run(800)
    assert front() is h


def test_start():
    assert front() is h and h.cat == "All"
    assert "Home Sweet Home" not in [a["name"] for a in h.items]
    assert h.level == 78 and not h.charging and h.online


def test_loading_screen():
    assert loading.draws >= 4 and loading.done == [0, 1, 2, 3], loading.done
    assert not [a for a in scheduler.apps if type(a).__name__ == "BoopSpinner"]


def test_old_source_goes():
    """After an update from source to compiled files."""
    d = root + "/old"
    os.mkdir(d)
    for n in ("app.py", "home.py", "home.mpy", "model.py", "clock.mpy", "home.json"):
        open(d + "/" + n, "w").close()
    m = sys.modules["apps.home_sweet_home.app"]
    was, m.__file__ = m.__file__, d + "/app.py"
    m._drop_old_source()
    m.__file__ = was
    assert sorted(os.listdir(d)) == ["app.py", "clock.mpy", "home.json", "home.mpy", "model.py"]


def test_clock_is_set_once():
    run(8000)
    assert ntp.calls == 1 and h.now[:5] == (2026, 12, 26, 14, 32), (ntp.calls, h.now)


def test_draws_only_for_a_change():
    run(1000)
    n = frames[0]
    run(20000)
    assert frames[0] - n <= 2, frames[0] - n    # the minute
    tap("JOYDOWN")
    assert frames[0] > n


def test_joystick():
    h.go("Games")
    assert picked() == "Ace Commander"
    tap("JOYUP")
    assert picked() == "Tetris"                 # goes round
    tap("JOYDOWN", 2)
    assert picked() == "Broken"
    tap("JOYRIGHT")
    assert h.cat == "Media"
    tap("JOYLEFT")
    assert h.cat == "Games" and picked() == "Broken"
    tap("F")
    assert h.cat == "All"
    h.pick(0)
    hold("JOYDOWN", 1000)
    assert h.sel >= 3                           # a held direction repeats


def test_open_and_come_back():
    h.go("Games")
    h.pick(0)
    eventbus.emit(ButtonDownEvent(button("C")))
    run(300)
    assert front() is h                         # opens on the release
    eventbus.emit(ButtonUpEvent(button("C")))
    run(600)
    a = front()
    assert type(a).__name__ == "Test" and a.got == []
    assert h.d["recent"][0].endswith("Ace_Commander.app")
    # the F that closes the app is still down as the home screen comes back
    h.go("Media")
    eventbus.emit(ButtonDownEvent(button("F")))
    run(50)
    a.minimise()
    for _ in range(6):
        eventbus.emit(ButtonDownEvent(button("F")))
        run(210)
    eventbus.emit(ButtonUpEvent(button("F")))
    run(100)
    assert front() is h and h.cat == "Media", h.cat
    tap("F")
    assert h.cat == "All"
    h.go("Games")
    h.pick(0)
    tap("JOYFIRE")
    run(600)
    assert front() is a                         # still running: brought back
    close()


def test_broken_app():
    h.go("Games")
    h.pick([i["name"] for i in h.items].index("Broken"))
    tap("C")
    run(600)
    assert front() is h and h.opening is None
    run(5000)
    tap("JOYDOWN")
    assert picked() == "Snake"


def test_shortcut_buttons():
    h.go("Games")
    h.pick(0)
    tap("A")
    assert "Hold A" in h.toast[0] and front() is h
    hold("A", 1000)
    assert h.model.shortcut("A")[1] == "Ace Commander" and front() is h
    h.go("Music")
    hold("E", 1000)
    for a in scheduler.apps:
        getattr(a, "got", []).clear()           # it is still running from before
    tap("A")
    run(600)
    assert type(front()).__name__ == "Test" and front().got == []
    close()
    tap("KEY_4")                                # the keyboard's 4 is E
    run(600)
    assert front() is not h and "radio" in type(front()).__module__.lower()
    close()
    h.d["shortcut_buttons"] = False             # not shown, but they work
    h.go("Games")
    h.pick(1)
    was = picked()
    tap("D")
    assert picked() == was and "Hold D" in h.toast[0] and front() is h
    hold("D", 1000)
    assert h.model.shortcut("D")[1] == was
    h.model.set_shortcut(None, h.items[h.sel])
    tap("A")
    run(600)
    assert type(front()).__name__ == "Test"
    close()
    h.d["shortcut_buttons"] = True


def test_2024_badge():
    h.year = 2024
    h.mode = "settings"
    assert "Shortcuts" not in [r[0] for r in h.rows()]
    h.mode, h.target = "menu", h.items[0]
    assert "Shortcut" not in [r[0] for r in h.rows()]
    h.mode = "home"
    h.go("Games")
    h.pick(0)
    tap("D")
    assert picked() == "Broken" and front() is h
    tap("A")
    assert picked() == "Ace Commander"
    tap("B")
    assert h.cat != "Games"
    h.year = 2026


def test_app_menu():
    h.go("Games")
    h.pick(0)
    hold("C", 1000)
    assert h.mode == "menu" and h.row == 0      # and the release opened nothing
    tap("D")                                    # in a menu the letters move, as ever
    tap("C")
    assert h.model.d["favourites"]
    tap("JOYDOWN", 2)
    tap("JOYRIGHT")
    assert h.model.category(h.target) == "Media"
    tap("JOYLEFT")
    tap("F")
    assert h.mode == "home" and h.cats[0] == "Favourites"
    hold("C", 1000)
    tap("C")                                    # Open
    run(600)
    assert front() is not h
    close()


def test_move():
    h.go("Games")
    h.pick(0)
    for done in ("F", "C"):
        hold("C", 1000)
        tap("JOYDOWN", 4)
        tap("C")
        assert h.mode == "move"
        tap("JOYDOWN", 2)
        tap(done)
        assert h.mode == "home" and picked() == "Ace Commander"
        assert h.sel == (0 if done == "F" else 2)
    assert h.d["order"] == "My order"
    h.d["order"] = "A to Z"


def test_settings():
    h.go("System")
    tap("JOYUP")
    assert picked() == "Home settings"
    tap("C")
    assert h.mode == "settings"
    labels = [r[0] for r in h.rows()]
    before = [r[1] for r in h.rows()]
    for i in range(len(labels)):
        tap("JOYRIGHT")
        assert h.rows()[i][1] != before[i], labels[i]
        tap("JOYLEFT")
        assert h.rows()[i][1] == before[i], labels[i]
        tap("JOYDOWN")
    tap("F")
    assert h.mode == "home"


def test_autostart():
    bat = root + "/autoexec.bat"
    h.go("System")
    h.pick(len(h.items) - 1)
    for n in ("autoexec.bat", "autoexec.off", "autoexec.other"):
        if os.path.exists(root + "/" + n):
            os.remove(root + "/" + n)
    with open(bat, "w") as f:
        f.write("Snake\n")
    tap("C")
    tap("JOYDOWN", [r[0] for r in h.rows()].index("Auto start"))
    tap("C")
    assert h.mode == "ask" and h.other == "Snake" and "Snake" in h.spoken()
    tap("JOYDOWN")
    tap("JOYRIGHT")
    tap("F")                                    # no: nothing changes
    assert h.mode == "settings" and not h.starts and open(bat).read() == "Snake\n"
    tap("C")
    tap("C")                                    # yes
    assert h.mode == "settings" and h.starts and open(bat).read() == "Home Sweet Home\n"
    tap("C")                                    # off doesn't ask, and the old one is back
    assert h.mode == "settings" and not h.starts and open(bat).read() == "Snake\n"
    os.remove(bat)
    tap("C")                                    # nor does on, without one
    assert h.mode == "settings" and h.starts
    tap("F")


def test_badge_settings():
    h.go("System")
    names = [a["name"] for a in h.items]
    assert "Settings" not in names and "Home settings" in names
    a = h.items[names.index("Badge settings")]
    real = [i for i in stock.menu_items if i["name"] == "Settings"][0]
    assert (a["path"], a["callable"]) == (real["path"], real["callable"])
    asked, was = [], stock.launch
    stock.launch = asked.append
    h.pick(names.index("Badge settings"))
    tap("C")
    run(300)
    stock.launch = was
    assert asked == [a]
    run(500)


def test_power():
    h.go("System")
    names = [a["name"] for a in h.items]
    assert "Power Off" not in names
    h.pick(names.index("Power"))
    tap("C")
    assert h.mode == "power" and front() is h and not ends
    tap("JOYRIGHT")
    tap("F")
    assert h.mode == "home" and picked() == "Power" and not ends
    tap("C")
    tap("JOYDOWN")
    tap("C")
    run(300)
    assert ends == ["reset"], ends
    ends.clear()                                # the badge would be starting again now
    tap("JOYUP")
    tap("C")
    run(300)
    assert h.mode == "off" and ends[0] == "off" and len(ends) == 8, ends
    ends.clear()
    eventbus.emit(HexpansionAppLauncherAddEvent(2, "Thing"))    # the list changes: still off
    tap("F")
    tap("JOYDOWN")
    run(300)
    assert h.mode == "off" and not ends
    tap("C")
    run(300)
    assert ends == ["reset"]
    ends.clear()
    h.leave()
    from system.hexpansion.events import HexpansionAppLauncherRemoveEvent
    eventbus.emit(HexpansionAppLauncherRemoveEvent(2))
    run(300)


def test_card_and_hexpansion():
    sys.path.append("/sdcard")
    eventbus.emit(AppDirAddedNotificationEvent("/sdcard/sdcard_apps"))
    run(300)
    assert "SD card" in h.cats
    h.go("SD card")
    assert picked() == "Files"
    sys.path.append(root + "/sdcard")
    hold("C", 1000)
    assert h.mode == "menu"
    eventbus.emit(AppDirRemovedNotificationEvent("/sdcard/sdcard_apps"))
    run(300)                                    # out, while its menu is open
    assert h.mode == "home" and "SD card" not in h.cats
    asked = []
    eventbus.on(HexpansionAppRequestStartEvent, lambda e: asked.append(e.port), stock)
    eventbus.emit(HexpansionAppLauncherAddEvent(3, "SD Card"))
    run(300)
    h.go("Hexpansions")
    tap("C")
    run(600)
    assert asked == [3]


def test_keyboard():
    h.go("All")
    tap("KEY_S")
    assert picked() == "Snake"
    tap("KEY_S")
    assert picked() == "Stored"
    tap("KEY_UP")
    assert picked() == "Snake"
    tap("KEY_ENTER")
    run(600)
    assert front() is not h
    close()


def still():
    """The list isn't moving by itself."""
    at = h.sel
    moves = 0
    for _ in range(10):
        run(100)
        moves += h.sel != at
        at = h.sel
    return moves == 0


def test_missed_release():
    """A direction whose release never came doesn't go on for ever."""
    h.go("All")
    # the badge's own repeat, sent just after the release
    for _ in range(3):
        eventbus.emit(ButtonDownEvent(button("JOYUP")))
        run(210)
    eventbus.emit(ButtonUpEvent(button("JOYUP")))
    eventbus.emit(ButtonDownEvent(button("JOYUP")))
    run(1200)
    assert still(), "a late repeat of the joystick"
    # a keyboard doesn't repeat, so there only the next press can tell
    for other in ("JOYUP", "JOYDOWN", "KEY_DOWN"):
        eventbus.emit(ButtonDownEvent(button("KEY_UP")))
        run(1000)
        assert not still()                      # a held key repeats
        tap(other)
        assert still(), other
    assert not h.held
    hold("KEY_DOWN", 1500, release=False)
    assert not still()                          # and goes on for as long as it is held
    eventbus.emit(ButtonUpEvent(button("KEY_DOWN")))
    run(100)
    assert still()


def test_battery_and_wifi():
    power.level, power.state, wifi.up = 104.0, "Fast Charging", False
    run(31000)
    assert h.level == 100 and h.charging and not h.online
    seen = []
    for _ in range(24):                         # the battery fills and empties
        run(125)
        seen.append(h.pulse)
    assert set(seen) == set(range(7)), seen
    assert all(abs(a - b) <= 1 for a, b in zip(seen, seen[1:])), seen
    power.state = "Not Charging"
    run(3500)                                   # unplugged: seen soon, and it stops
    n = frames[0]
    run(2000)
    assert not h.charging and frames[0] - n <= 1, frames[0] - n
    power.state = "Fast Charging"
    power.BatteryLevel, was = None, power.BatteryLevel
    run(31000)
    assert h.level is None
    power.BatteryLevel = was


def test_to_the_badges_launcher():
    hold("F", 1000)
    assert front() is stock
    stock.launch([i for i in stock.menu_items if i["name"] == "Home Sweet Home"][0])
    run(600)
    assert front() is h


def test_saved():
    from apps.home_sweet_home.model import Model
    assert Model(root + "/apps/home_sweet_home/home.json").d == h.d


for _n, _f in list(globals().items()):
    if _n.startswith("test_"):
        _f()
        print("ok", _n)
shutil.rmtree(root)
