"""model.py and clock.py. Runs in Python and in MicroPython: from the repository's folder,
python3 tests/test_rules.py"""
import os
import sys

sys.path.insert(0, ".")
import clock
import model as M

SAVE = "/tmp/hsh_test.json"


def app(name, cat=None, where="/apps", folder=None):
    folder = folder or name.lower().replace(" ", "_")
    a = {"name": name, "path": where[1:].replace("/", ".") + "." + folder + ".app",
         "callable": "__app_export__", "folder": folder, "app_dir": where}
    if cat:
        a["category"] = cat
    return a


def names(apps):
    return [a["name"] for a in apps]


def wipe():
    try:
        os.remove(SAVE)
    except OSError:
        pass


CORE = [{"name": "Settings", "path": "fw.settings", "callable": "SettingsApp"},
        {"name": "Update", "path": "system.ota", "callable": "OtaUpdate"}]
ME = app("Home Sweet Home", "Apps")
SNAKE, ACE, CHESS = app("snake", "Games"), app("Ace", "Games"), app("Chess", "games")
RADIO, ODD, STORE = app("Radio", ["Music", "x"]), app("Odd"), app("Stored")
CARD = app("Files", "Apps", "/sdcard/sdcard_apps")
HEX = {"name": "* SD Card", "port": 2, "callable": "hexpansion_app"}
EVERY = CORE + [SNAKE, ACE, CHESS, RADIO, ODD, STORE, CARD, ME, HEX]


def make(items=EVERY):
    m = M.Model(SAVE, lambda a: {"app": {"category": "Media"}} if a is STORE else {})
    m.set_apps(items, ME["path"])
    return m


def test_categories():
    wipe()
    m = make()
    assert m.categories() == ["All", "Apps", "Games", "Media", "Music", "Other",
                              "Sideloaded", "SD card", "Hexpansions", "System"], m.categories()
    assert names(m.items("Games")) == ["Ace", "Chess", "snake"]
    assert names(m.items("SD card")) == ["Files"] == names(m.items("Apps"))
    assert names(m.items("System")) == ["Settings", "Update", "Home settings"]
    assert "Settings" not in names(m.items("All")) and "* SD Card" in names(m.items("All"))
    m = make([])
    assert m.categories() == ["System"] and names(m.items("System")) == ["Home settings"]


def test_order():
    wipe()
    m = make()
    for a in (SNAKE, CHESS, SNAKE, ACE):
        m.opened(a)
    m.d["order"] = "Most recent"
    assert names(m.items("Games")) == ["Ace", "snake", "Chess"]
    assert names(m.items("All"))[3:] == ["* SD Card", "Files", "Odd", "Radio", "Stored"]
    m.d["order"] = "Most used"
    assert names(m.items("Games")) == ["snake", "Ace", "Chess"]
    m = make()
    m.set_mine([CHESS, SNAKE, ACE])
    m = make()                                  # saved
    assert m.d["order"] == "My order"
    assert names(m.items("Games")) == ["Chess", "snake", "Ace"]
    m.set_mine([a for a in reversed(m.items("All"))])
    assert names(m.items("Games")) == ["Ace", "snake", "Chess"]
    m.set_apps([a for a in EVERY if a is not CARD], ME["path"])     # its card comes out
    m.set_mine([SNAKE, ACE, CHESS])
    assert M.key(CARD) in m.d["mine"]


def test_app_menu():
    wipe()
    m = make()
    m.flip("favourites", RADIO)
    assert m.categories()[0] == "Favourites"
    m.flip("hidden", RADIO)
    assert "Favourites" not in m.categories() and "Music" not in m.categories()
    m.d["show_hidden"] = True
    assert m.categories()[-1] == "Hidden" and m.items("Hidden") == [RADIO]
    m.step_category(ACE, 1)
    assert m.category(ACE) == "Media"
    m.step_category(ACE, -1)
    assert m.category(ACE) == "Games" and m.d["category"] == {}
    assert not m.can_file(HEX) and not m.can_file(CORE[0])


def test_shortcuts():
    wipe()
    m = make()
    m.set_shortcut("A", ACE)
    m.set_shortcut("B", CARD)
    m.set_shortcut("D", ACE)                    # moves: one button an app
    assert m.shortcut("A") == (None, None) and m.shortcut("D") == (ACE, "Ace")
    m.set_apps([ACE], ME["path"])
    assert m.shortcut("B") == (None, "Files")   # remembered while its card is out
    m = make()
    assert m.shortcut("B")[0] is CARD
    seen = []
    for _ in range(4):
        m.step_shortcut(SNAKE, 1)
        seen.append(m.shortcut_of(SNAKE))
    assert seen == ["A", "E", None, "A"], seen
    m.set_shortcut("E", HEX)
    assert m.step_shortcut(CHESS, 1) is False
    moved = dict(HEX, name="* SD Card".replace("*", "#5"), port=5)
    m.set_apps([moved], None)
    assert m.shortcut("E")[0] is moved          # in another port


def test_damaged_save():
    for text in ("", "{", "[1]", '{"order": "x", "uses": 3, "favourites": null}'):
        with open(SAVE, "w") as f:
            f.write(text)
        m = make()
        assert m.d["order"] == "A to Z" and m.d["uses"] == {} and m.d["favourites"] == []
    assert M.DEFAULTS["uses"] == {} and M.DEFAULTS["mine"] == []


def test_clock():
    def summer(*t):                             # month, day, hour, weekday (Monday 0)
        return clock.uk_summer((2026, t[0], t[1], t[2], 0, 0, t[3], 0))
    assert not summer(3, 29, 0, 6) and summer(3, 29, 1, 6)      # 29 March 2026, a Sunday
    assert summer(10, 25, 0, 6) and not summer(10, 25, 1, 6)
    assert not summer(3, 28, 12, 5) and summer(3, 30, 0, 0) and summer(7, 1, 0, 2)
    assert summer(10, 24, 23, 5) and not summer(10, 31, 0, 5) and not summer(12, 26, 14, 5)
    t = (2026, 12, 26, 0, 5, 0, 5, 360)
    assert clock.time_text(t) == "00:05" and clock.time_text(t, True) == "12:05 am"
    assert clock.time_text((0, 0, 0, 13, 0), True) == "1:00 pm"
    assert clock.date_text(t) == "Sat 26 Dec" and clock.date_text(None) == "Clock not set"
    assert clock.zone_name(-570) == "UTC-9:30" and clock.zone_name(60) == "UTC+1"
    assert len(set(clock.ZONES)) == len(clock.ZONES)


def test_utilities_and_sideloaded():
    stores = {"pin": "Apps", "radio": "Music", "clock": "Apps"}

    def manifest(a):
        c = stores.get(a["folder"])
        return {"app": {"category": [c]}} if c else {}

    def store(name, folder):                    # as the store installs one
        return dict(app(name, folder=folder), hidden=False, version="1")

    m = M.Model(None, manifest)
    m.set_apps([store("Pin Tester", "pin"), store("BadgeRadio", "radio"), store("Clock", "clock"),
                app("File Explorer", "Apps"), app("TildaText", "Apps"), app("USB Drive", "Games"),
                dict(store("Bare", "bare"))] + CORE)
    assert names(m.items("Utilities")) == ["File Explorer", "Pin Tester"]
    assert names(m.items("Apps")) == ["Clock", "TildaText"]
    assert "USB Drive" in names(m.items("Games"))       # it says something else: left alone
    assert names(m.items("Sideloaded")) == ["Bare", "File Explorer", "TildaText", "USB Drive"]
    c = m.categories()
    assert c.index("Utilities") < c.index("Other") < c.index("Sideloaded") < c.index("System"), c
    pin = m.find("apps.pin.app")
    m.step_category(pin, 1)                     # your own choice wins
    assert m.category(pin) != "Utilities" and pin not in m.items("Utilities")
    m.step_category(pin, -1)
    assert m.category(pin) == "Utilities" and m.d["category"] == {}
    m.set_apps([store("Clock", "clock")] + CORE)
    assert "Sideloaded" not in m.categories()


def test_autostart():
    d = "/tmp/hsh_auto/"
    try:
        os.mkdir(d)
    except OSError:
        pass
    for n in os.listdir(d):
        os.remove(d + n)

    def put(n, text):
        with open(d + n, "w") as f:
            f.write(text)

    def files():
        out = {}
        for n in os.listdir(d):
            with open(d + n) as f:
                out[n] = f.read()
        return out

    a = M.Autostart(d)
    us = "Home Sweet Home\n"
    assert not a.on() and a.other() is None and a.set(False) and files() == {}
    assert a.set(True) and a.on() and files() == {"autoexec.bat": us}
    assert a.set(True) and files() == {"autoexec.bat": us}
    assert a.set(False) and not a.on() and files() == {"autoexec.off": us}
    assert a.set(True) and files() == {"autoexec.bat": us}
    put("autoexec.off", us)                     # one left over
    assert a.set(False) and files() == {"autoexec.off": us}
    put("autoexec.bat", "Name Badge\n")         # another app's: kept, and it comes back
    assert not a.on() and a.other() == "Name Badge" and a.set(True) and a.on()
    assert a.other() is None
    assert files() == {"autoexec.bat": us, "autoexec.other": "Name Badge\n"}
    assert a.set(False) and not a.on()
    assert files() == {"autoexec.off": us, "autoexec.bat": "Name Badge\n"}
    put("autoexec.other", "Old\n")              # no room to keep it: nothing changes
    was = files()
    assert not a.set(True) and files() == was
    put("autoexec.bat", "\n")
    assert not a.on() and a.other() == ""
    for n in os.listdir(d):
        os.remove(d + n)
    os.rmdir(d)


def test_battery():
    from model import Battery
    b = Battery()
    assert b.level(80, False, 100) == 80
    assert b.level(60, False, 100) == 80        # a heavy load
    assert b.level(62, False, 104) == 80
    assert b.level(78, False, 105) == 78        # the load gone, and 80 is too old
    assert b.level(70, True, 105) == 70         # plugged in: start again
    assert b.level(74, True, 106) == 74
    assert b.level(71, False, 106) == 71        # and out
    assert b.level(50, False, 9000) == 50       # an hour in an app, or the clock was set
    assert b.level(49, False, 100) == 49
    assert len(b.best) == 1


for _n, _f in list(globals().items()):
    if _n.startswith("test_"):
        _f()
        print("ok", _n)
wipe()
