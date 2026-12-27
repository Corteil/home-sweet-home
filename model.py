"""Which apps there are, their categories and order, and what is saved. No badge imports.

An app is the dict the badge's own launcher keeps for it (its menu_items):
  name, path, callable, and for one in a folder also folder and app_dir.
"""
import json
import os

FAVOURITES = "Favourites"
ALL = "All"
SD = "SD card"
HEX = "Hexpansions"
SIDE = "Sideloaded"
SYSTEM = "System"
HIDDEN = "Hidden"
OTHER = "Other"
UTILITIES = "Utilities"
STORE = ["Apps", "Badge", "Games", "Media", "Music", OTHER, UTILITIES]    # to choose from in an app's menu

# The app store takes no such category, so these are known by name. Only one that says it is
# in Apps, as they do, is moved.
TOOLS = ("Badge Profiles", "Dev Screen", "ESP-NOW Echo", "ESP-NOW Link", "File Explorer",
         "HDMI Manager", "Pin Tester", "SD Card Test", "SWD Programmer", "SWD-Probe",
         "Serial link", "USB Drive", "USB gamepad", "USB keyboard")

# what the launcher's dict holds for an app the store installed, and nothing more
STORE_KEYS = ("name", "path", "callable", "folder", "app_dir", "hidden", "version")

ORDERS = ["A to Z", "Most recent", "Most used", "My order"]
BUTTONS = "ABDE"        # the shortcut buttons; C and F keep their own jobs
RECENT_MAX = 60

# this app's own settings page, the last thing in System
SETTINGS = {"name": "Home settings", "path": "home", "callable": "_home_settings"}

# the badge's own Settings, named so the two can't be mixed up (short: on a shortcut)
BADGE_SETTINGS = "firmware_apps.settings_app"
# the badge's own Power Off: home.py has a page for that, with Restart as well
POWER = "firmware_apps.poweroff"
BADGE_NAMES = {BADGE_SETTINGS: {"name": "Badge settings", "short": "Settings"},
               POWER: {"name": "Power"}}

DEFAULTS = {
    "shortcut_buttons": True,       # shown on the screen: they work either way
    "order": ORDERS[0],
    "start": FAVOURITES,
    "hour12": False,
    "zone": "UK",
    "percent": True,
    "show_hidden": False,
    "shortcuts": {},        # "A": [key, name]
    "favourites": [],
    "hidden": [],
    "category": {},         # key: the category chosen for it here
    "recent": [],           # keys, the newest first
    "uses": {},             # key: times opened
    "mine": [],             # keys, in My order
}


def is_hex(app):
    return app["callable"] == "hexpansion_app"


def key(app):
    """What an app is saved under. A hexpansion's leaves out its port."""
    if is_hex(app):
        return "hex:" + app["name"].split(" ", 1)[-1]
    return app["path"] + ("" if "folder" in app else ":" + app["callable"])


def _name(app):
    return app["name"].lower()


def _step(items, now, by):
    """The next of items after now, going round. If now isn't there, the first."""
    if now not in items:
        return items[0]
    return items[(items.index(now) + by) % len(items)]


class Battery:
    """The battery's level, steadied.

    The badge works it out from the voltage alone, which drops under a heavy load: 0.1 V
    is 16%. A load only makes it read low, so this gives the highest of the last minutes.
    """
    MINUTES = 5

    def __init__(self):
        self.best = {}          # minute: the highest reading in it
        self.charging = None

    def level(self, reading, charging, minute):
        if charging != self.charging:   # the badge works it out another way then
            self.charging = charging
            self.best = {}
        # both ways, as setting the clock can move it
        self.best = {m: v for m, v in self.best.items() if abs(minute - m) < self.MINUTES}
        self.best[minute] = max(reading, self.best.get(minute, reading))
        return max(self.best.values())


class Autostart:
    """Opening this app as the badge starts: its launcher opens the app that the first
    line of /autoexec.bat names. Off just renames the file. One that names another app
    is put aside, not lost, and comes back with Off.
    """
    NAME = "Home Sweet Home"

    def __init__(self, root="/"):
        self.root = root

    def _line(self, file):
        """The file's first line, or None without one."""
        try:
            with open(self.root + file) as f:
                return f.readline().strip()
        except OSError:
            return None
        except ValueError:                          # not text
            return ""

    def _names_us(self, file):
        line = self._line(file)
        return bool(line) and line in self.NAME     # part of a name will do for the badge

    def other(self):
        """What the badge opens now, if that isn't this app ("" if it doesn't say), or None."""
        return None if self.on() else self._line("autoexec.bat")

    def _rename(self, old, new):
        """Whether it did. Never over a file that is there."""
        names = os.listdir(self.root)
        if old not in names or new in names:
            return False
        os.rename(self.root + old, self.root + new)
        return True

    def on(self):
        return self._names_us("autoexec.bat")

    def set(self, on):
        """Whether it worked."""
        try:
            if on == self.on():
                return True
            if not on:
                if not self._rename("autoexec.bat", "autoexec.off"):
                    os.remove(self.root + "autoexec.bat")       # ours, and off is there already
                self._rename("autoexec.other", "autoexec.bat")
            else:
                if "autoexec.bat" in os.listdir(self.root) and not self._rename(
                        "autoexec.bat", "autoexec.other"):
                    return False
                if not (self._names_us("autoexec.off") and self._rename("autoexec.off", "autoexec.bat")):
                    with open(self.root + "autoexec.bat", "w") as f:
                        f.write(self.NAME + "\n")
        except OSError as e:
            print("Home Sweet Home: autoexec.bat:", e)
        return on == self.on()


class Model:
    def __init__(self, path=None, manifest=None):
        self.path = path                # the file it is saved in
        self.manifest = manifest        # f(app): its tildagon.json as a dict
        self.apps = []
        self._own = {}                  # key: the category the app itself gives
        self._side = {}                 # key: not from the app store?
        self.d = {}
        for k, v in DEFAULTS.items():   # copies, so the defaults never change
            self.d[k] = type(v)(v) if isinstance(v, (list, dict)) else v
        self._load()

    # ---- saving ----
    def _load(self):
        try:
            with open(self.path) as f:
                saved = json.load(f)
        except (OSError, ValueError, TypeError):
            return                      # none yet, or damaged: the defaults
        if not isinstance(saved, dict):
            return
        for k, v in DEFAULTS.items():
            if k in saved and (k == "zone" or type(saved[k]) == type(v)):
                self.d[k] = saved[k]
        if self.d["order"] not in ORDERS:
            self.d["order"] = ORDERS[0]

    def save(self):
        if not self.path:
            return
        new = self.path + ".new"
        try:                            # whole or not at all, if the power goes
            with open(new, "w") as f:
                json.dump(self.d, f)
            try:
                os.rename(new, self.path)
            except OSError:             # a filesystem that won't rename over a file
                os.remove(self.path)
                os.rename(new, self.path)
        except OSError as e:
            print("Home Sweet Home: not saved:", e)

    # ---- the apps ----
    def set_apps(self, items, me=None):
        """items: the launcher's list. me: this app's own path, left out."""
        self.apps = [a for a in items if me is None or a.get("path") != me]
        for i, a in enumerate(self.apps):
            if a.get("path") in BADGE_NAMES:
                self.apps[i] = dict(a)          # a copy: the launcher's keeps its name
                self.apps[i].update(BADGE_NAMES[a["path"]])
        self.apps.append(SETTINGS)
        for a in self.apps:
            k = key(a)
            if k not in self._own:
                self._own[k], self._side[k] = self._look(a)

    def _look(self, app):
        """(its category, whether it was sideloaded)"""
        if is_hex(app):
            return HEX, False
        if "folder" not in app:
            return SYSTEM, False
        # The store writes a metadata.json of its own, with just the name, hidden and
        # version, and sees to it that there is a tildagon.json
        side = any(k not in STORE_KEYS for k in app)
        m = self.manifest(app) if self.manifest and not (side and app.get("category")) else None
        c = self._category(app, m)
        if c == "Apps" and app["name"] in TOOLS:
            c = UTILITIES
        return c, side or not m

    def _category(self, app, m):
        c = app.get("category")
        if not c:
            c = m.get("app") if isinstance(m, dict) else None
            c = c.get("category") if isinstance(c, dict) else None
        if isinstance(c, list):
            c = c[0] if c else None
        if not c or not isinstance(c, str):
            return OTHER
        return c[:1].upper() + c[1:]

    def find(self, k):
        for a in self.apps:
            if key(a) == k:
                return a
        return None

    def category(self, app):
        k = key(app)
        return self.d["category"].get(k) or self._own.get(k, OTHER)

    def can_file(self, app):
        """Can its category be changed? Not a hexpansion's or the badge's own."""
        return "folder" in app

    def on_card(self, app):
        return "folder" in app and app.get("app_dir", "/apps") != "/apps"

    def _in(self, app, cat):
        k = key(app)
        if cat == HIDDEN:
            return k in self.d["hidden"]
        if k in self.d["hidden"]:
            return False
        if cat == FAVOURITES:
            return k in self.d["favourites"]
        if cat == ALL:
            return self.category(app) != SYSTEM
        if cat == SD:
            return self.on_card(app)
        if cat == SIDE:
            return self._side.get(k, False)
        return self.category(app) == cat

    def categories(self):
        """The ones with something in them. System is always there."""
        own = []
        for a in self.apps:
            c = self.category(a)
            if c not in own and c not in (SIDE, HEX, SYSTEM):
                own.append(c)
        own.sort()
        if OTHER in own:
            own.remove(OTHER)
            own.append(OTHER)
        out = [FAVOURITES, ALL] + own + [SIDE, SD, HEX, SYSTEM]
        if self.d["show_hidden"]:
            out.append(HIDDEN)
        return [c for c in out if any(self._in(a, c) for a in self.apps)]

    def items(self, cat):
        got = [a for a in self.apps if a is not SETTINGS and self._in(a, cat)]
        got.sort(key=_name)
        by = self.d["order"]
        # each of these keeps A to Z where two are equal, so number them first
        if by == "Most used":
            uses = self.d["uses"]
            self._rank(got, lambda k: -uses.get(k, 0))
        elif by != "A to Z":
            keys = self.d["recent" if by == "Most recent" else "mine"]
            self._rank(got, lambda k: keys.index(k) if k in keys else len(keys))
        if self._in(SETTINGS, cat):
            got.append(SETTINGS)
        return got

    def _rank(self, apps, value):
        # MicroPython's sort doesn't keep equal ones in order
        ranked = [(value(key(a)), i) for i, a in enumerate(apps)]
        ranked.sort()
        apps[:] = [apps[i] for _, i in ranked]

    # ---- changes; each is saved ----
    def opened(self, app):
        k = key(app)
        r = self.d["recent"]
        if k in r:
            r.remove(k)
        r.insert(0, k)
        del r[RECENT_MAX:]
        self.d["uses"][k] = self.d["uses"].get(k, 0) + 1
        self.save()

    def set_mine(self, apps):
        """apps: one category's, in their new order. The rest keep their places."""
        everything = [a for a in self.apps if a is not SETTINGS]
        everything.sort(key=_name)
        old = self.d["mine"]
        self._rank(everything, lambda k: old.index(k) if k in old else len(old))
        moved = [key(a) for a in apps if a is not SETTINGS]
        left = list(moved)
        here = [key(a) for a in everything]
        new = [left.pop(0) if k in moved else k for k in here]
        # an app that isn't here now (its card is out) keeps a place at the end
        self.d["mine"] = new + [k for k in old if k not in here]
        self.d["order"] = "My order"
        self.save()

    def is_in(self, name, app):
        return key(app) in self.d[name]

    def flip(self, name, app):
        """In or out of "favourites" or "hidden"."""
        k = key(app)
        if k in self.d[name]:
            self.d[name].remove(k)
        else:
            self.d[name].append(k)
        self.save()

    def step_category(self, app, by):
        k = key(app)
        cats = list(STORE)
        for c in [self._own.get(k)] + [self.category(a) for a in self.apps if self.can_file(a)]:
            if c and c not in cats:
                cats.append(c)
        cats.sort()
        new = _step(cats, self.category(app), by)
        if new == self._own.get(k):
            self.d["category"].pop(k, None)
        else:
            self.d["category"][k] = new
        self.save()

    # ---- shortcuts ----
    def shortcut_of(self, app):
        k = key(app)
        for b in BUTTONS:
            if self.d["shortcuts"].get(b, (None,))[0] == k:
                return b
        return None

    def shortcut(self, b):
        """(app or None, name or None). A name without an app: it isn't here now."""
        got = self.d["shortcuts"].get(b)
        if not got:
            return None, None
        app = self.find(got[0])
        return app, app["name"] if app else got[1]

    def set_shortcut(self, b, app):
        """Give button b to app, taking it off any other. b None: just take it off."""
        s = self.d["shortcuts"]
        old = self.shortcut_of(app)
        if old:
            del s[old]
        if b:
            s[b] = [key(app), app["name"]]
        self.save()

    def step_shortcut(self, app, by):
        """The next button that is free, or none."""
        now = self.shortcut_of(app)
        free = [None] + [b for b in BUTTONS if b == now or b not in self.d["shortcuts"]]
        self.set_shortcut(_step(free, now, by), app)
        return len(free) > 1

    # ---- settings ----
    def step(self, name, choices, by):
        self.d[name] = _step(choices, self.d[name], by)
        self.save()
