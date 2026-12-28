"""Home Sweet Home: an unofficial home screen for the Tildagon badge.

It is an ordinary app that runs on top of the badge's own launcher, which stays
underneath: that finds the apps (on the badge, SD cards and hexpansions) and
starts them. app.py shows a loading screen and then this; model.py has the rules,
clock.py the time; this is the screen, the buttons and what comes from the badge.
"""
import asyncio
import math
import time

import app
import display
import machine
import power
import wifi
from app_components.background import Background
from events.input import BUTTON_TYPES, ButtonDownEvent, ButtonUpEvent
from frontboards.common import FRONTBOARD_BUTTON_TYPES
from frontboards.utils import detect_frontboard
from system.eventbus import eventbus
from system.launcher.utils import load_manifest
from system.scheduler import scheduler

from . import clock
from .model import (ALL, BUTTONS, FAVOURITES, ORDERS, POWER, SETTINGS, SYSTEM, Autostart,
                    Battery, Model, key)

HOLD = 700              # ms a button is held for its second job
AWAY = 500              # ms without an update: something else was in front
REPEAT_AFTER = 450      # ms, then every REPEAT_EVERY, for a held direction
REPEAT_EVERY = 140
QUIET = 400             # ms after coming back in which a button is still the app's
LOST = 700              # ms without the badge's own repeat: a button's release was missed
POWER_EVERY = 3000      # ms between looks at the battery
PULSE = 250             # ms a step, as the battery fills and empties while it charges
STEPS = 6               # up, and the same down
TOAST = 2000

WHITE = (1, 1, 1)
ORANGE = (0.97, 0.5, 0.01)
YELLOW = (0.98, 0.89, 0)
GREEN = (0.16, 0.89, 0.55)
BLUE = (0.18, 0.68, 0.85)
RED = (0.96, 0.32, 0.37)
DIM = (0.5, 0.56, 0.7)
LINE = (0.2, 0.25, 0.45)
BAR = (0, 0.36, 0.59)
BLACK = (0, 0, 0)

NAV = ("UP", "DOWN", "LEFT", "RIGHT")


def _here():
    f = __file__
    return f.rsplit("/", 1)[0] if "/" in f else "."


def _launcher():
    for a in scheduler.apps:
        if type(a).__name__ == "Launcher":
            return a
    raise RuntimeError("the badge's launcher isn't running")


async def _nothing():
    pass


class Held:
    """A button that is down."""

    def __init__(self, what, now):
        self.what = what        # its job: UP ... RIGHT, C, F, a shortcut (A B D E)
        self.since = now
        self.again = now + REPEAT_AFTER
        self.seen = now         # the last time the badge said it is down
        self.used = False       # its hold has been done, so its release does nothing


class Home(app.App):
    def __init__(self, host):
        super().__init__()
        self.host = host        # app.py's, the one the badge knows
        self.stock = _launcher()
        self.year = 2026 if (detect_frontboard() & 0xFF00) == 0x2600 else 2024
        self.model = Model(_here() + "/home.json",
                           lambda a: load_manifest(a["app_dir"], a["folder"]))
        self.d = self.model.d
        self.source = None
        self.picked = {}        # category: the key last picked in it
        self.cat = self.d["start"]
        self.items = []
        self.sel = 0
        self.mode = "home"      # home, menu, move, settings, ask, power, off
        self.row = 0
        self.target = None      # the app a menu or a move is about
        self.opening = None     # [app, frames until it starts]
        self.ending = None      # ["Turn off" or "Restart", frames until it does]
        self.toast = None       # (text, ends at)
        self.held = {}
        self.stale = {}         # buttons still down from the app just left
        self.repeats = set()    # buttons the badge has said are still down: not every firmware's joystick
        self.away = False
        self.updated = time.ticks_ms()
        self.back_at = time.ticks_add(self.updated, -QUIET)
        self.battery = Battery()
        self.autostart = Autostart()
        self.starts = False     # with the badge: looked up as the settings page opens
        self.level = None
        self.charging = False
        self.pulse = 0          # 0 to STEPS: how full the battery is drawn as it charges
        self.online = False
        self.power_at = None
        self.minute = None
        self.now = None
        self.dirty = True
        self.sizes = {}
        self.refresh()
        eventbus.on(ButtonDownEvent, self.on_down, self.host)
        eventbus.on(ButtonUpEvent, self.on_up, self.host)

    # ---- the list ----
    def refresh(self):
        """The launcher's apps have changed, or this is the start."""
        self.source = self.stock.menu_items
        self.model.set_apps(self.source, self.host.__module__)
        self.sizes = {}
        if self.mode == "menu" and self.model.find(key(self.target)) is None:
            self.mode = "home"      # it went while its menu was open
        if self.mode == "move":
            self.mode = "home"
        self.rebuild()

    def rebuild(self):
        """Work out the category's list again, with the same app picked."""
        self.cats = self.model.categories()
        if self.cat not in self.cats:
            self.cat = ALL if ALL in self.cats else self.cats[0]
        self.items = self.model.items(self.cat)
        keys = [key(a) for a in self.items]
        k = self.picked.get(self.cat)
        self.sel = keys.index(k) if k in keys else min(self.sel, len(keys) - 1)
        self.dirty = True

    def pick(self, i):
        self.sel = i % len(self.items)
        self.picked[self.cat] = key(self.items[self.sel])

    def go(self, cat):
        self.cat = cat
        self.sel = 0
        self.rebuild()

    def say(self, text):
        self.toast = (text, time.ticks_add(time.ticks_ms(), TOAST))
        self.dirty = True

    def open(self, a):
        if a is SETTINGS:
            self.mode, self.row = "settings", 0
            self.starts = self.autostart.on()
        elif a.get("path") == POWER:
            self.mode, self.row = "power", 0
        else:
            self.opening = [a, 2]       # draw "Opening" first: the import blocks

    # ---- buttons ----
    def shortcuts_on(self):
        """The 2026 badge has a joystick to move with, so its letters are free."""
        return self.year == 2026

    def shortcuts_shown(self):
        return self.shortcuts_on() and self.d["shortcut_buttons"]

    def job(self, button):
        """What a button is for just now, or None."""
        if button.group == "Keyboard":
            n = button.name
            if self.mode == "home" and len(n) == 1:
                if n in "1234":
                    return BUTTONS["1234".index(n)]
                if "A" <= n <= "Z":
                    return "key " + n
        elif self.mode == "home" and self.shortcuts_on():
            for b in BUTTONS:
                if FRONTBOARD_BUTTON_TYPES[b] in button:
                    return b
        for n in NAV:
            if BUTTON_TYPES[n] in button:
                return n
        if BUTTON_TYPES["CONFIRM"] in button:
            return "C"
        if BUTTON_TYPES["CANCEL"] in button:
            return "F"
        return None

    def on_down(self, event):
        now = time.ticks_ms()
        # the scheduler can take 250 ms to start our updates again: see to it here
        if self.away or time.ticks_diff(now, self.updated) > AWAY:
            self.back(now)
        b = event.button
        i = (b.group, b.name)
        # The badge repeats a held button. One held as an app closed is still that app's.
        if time.ticks_diff(now, self.back_at) < QUIET or (
                i in self.stale and time.ticks_diff(now, self.stale[i]) < LOST):
            self.stale[i] = now
            return
        self.stale.pop(i, None)
        h = self.held.get(i)
        if h:
            quiet = time.ticks_diff(now, h.seen)
            h.seen = now
            if quiet < LOST:
                self.repeats.add(i)
                return
        what = self.job(b)
        if what is None or self.opening or self.ending or (self.mode == "off" and what != "C"):
            return
        # One direction at a time: a new press also ends one whose release was missed
        for k in [k for k, o in self.held.items() if o.what in NAV]:
            del self.held[k]
        self.held[i] = Held(what, now)
        self.dirty = True
        if what in NAV:
            self.nav(what)
        elif what == "F":
            self.cancel()
        elif what.startswith("key "):
            self.jump(what[4:])

    def on_up(self, event):
        b = event.button
        i = (b.group, b.name)
        self.stale.pop(i, None)
        h = self.held.pop(i, None)
        if h is None or h.used or self.opening or self.ending:
            return
        self.dirty = True
        # Opening waits for the release, so the app doesn't get the rest of the press
        if h.what == "C":
            self.confirm()
        elif h.what in BUTTONS:
            self.shortcut(h.what)

    def hold(self, now):
        """Held buttons: repeat a direction, or do a second job."""
        for i, h in list(self.held.items()):
            if h.used:
                continue
            if h.what in NAV:
                if i in self.repeats and time.ticks_diff(now, h.seen) >= LOST:
                    del self.held[i]        # the badge no longer says it is down
                elif time.ticks_diff(now, h.again) >= 0:
                    h.again = time.ticks_add(now, REPEAT_EVERY)
                    if h.what in ("UP", "DOWN"):
                        self.nav(h.what)
                        self.dirty = True
            elif self.mode == "home" and time.ticks_diff(now, h.since) >= HOLD:
                h.used = True
                self.dirty = True
                a = self.items[self.sel]
                if h.what == "C":
                    self.target = a
                    self.mode, self.row = "menu", 0
                elif h.what == "F":
                    self.host.minimise()         # the badge's own launcher
                elif h.what in BUTTONS:
                    self.model.set_shortcut(h.what, a)
                    self.say("%s opens %s" % (h.what, a["name"]))

    def nav(self, d):
        by = -1 if d in ("UP", "LEFT") else 1
        upright = d in ("UP", "DOWN")
        if self.mode == "home":
            if upright:
                self.pick(self.sel + by)
            else:
                self.go(self.cats[(self.cats.index(self.cat) + by) % len(self.cats)])
        elif self.mode == "move":
            to = self.sel + by
            if upright and 0 <= to < len(self.moving):
                m = self.moving
                m[self.sel], m[to] = m[to], m[self.sel]
                self.sel = to
        elif upright and self.mode != "ask":
            self.row = (self.row + by) % len(self.rows())
        elif self.mode not in ("power", "ask"):
            self.change(by)

    def confirm(self):
        if self.mode == "home":
            self.open(self.items[self.sel])
        elif self.mode == "move":
            self.model.set_mine(self.moving)
            self.picked[self.cat] = key(self.target)
            self.leave()
        elif self.mode == "power":
            self.ending = [self.rows()[self.row][0], 2]     # say so first
        elif self.mode == "off":
            self.ending = ["Restart", 2]
        elif self.mode == "ask":
            self.mode = "settings"
            self.set_autostart(True)
        elif self.mode == "menu" and self.rows()[self.row][0] == "Open":
            self.leave()
            self.open(self.target)
        else:
            self.change(1)

    def cancel(self):
        if self.mode == "home":
            if self.cat != self.cats[0]:
                self.go(self.cats[0])
        elif self.mode == "ask":
            self.mode = "settings"
        else:
            self.leave()

    def leave(self):
        self.mode = "home"
        self.rebuild()

    def jump(self, letter):
        n = len(self.items)
        for j in range(1, n + 1):
            i = (self.sel + j) % n
            if self.items[i]["name"][:1].upper() == letter:
                self.pick(i)
                return

    def shortcut(self, b):
        a, name = self.model.shortcut(b)
        if a:
            self.open(a)
        elif name:
            self.say(name + " isn't here")
        else:
            self.say("Hold %s to set it" % b)

    # ---- the app menu and the settings page ----
    def rows(self):
        """The page's lines: (label, value or "")."""
        m, d = self.model, self.d
        if self.mode == "power":
            return [("Turn off", ""), ("Restart", "")]
        if self.mode == "menu":
            a = self.target
            out = [("Open", ""),
                   ("Favourite", "Yes" if m.is_in("favourites", a) else "No"),
                   ("Shortcut", m.shortcut_of(a) or "None")]
            if not self.shortcuts_on():
                out.pop()               # a 2024 badge's letters move about
            if m.can_file(a):
                out.append(("Category", m.category(a)))
            if a is not SETTINGS:
                out.append(("Change order", ""))
                out.append(("Hidden", "Yes" if m.is_in("hidden", a) else "No"))
            return out
        out = [("Order", d["order"]),
               ("Start in", d["start"]),
               ("Auto start", "On" if self.starts else "Off"),
               ("Clock", "12 hour" if d["hour12"] else "24 hour"),
               ("Time zone", clock.zone_name(d["zone"])),
               ("Battery", "Icon + %" if d["percent"] else "Icon"),
               ("Hidden apps", "Shown" if d["show_hidden"] else "Hidden")]
        if self.year == 2026:
            out.insert(0, ("Shortcuts", "Shown" if d["shortcut_buttons"] else "Hidden"))
        return out

    def change(self, by):
        m = self.model
        what = self.rows()[self.row][0]
        if self.mode == "menu":
            a = self.target
            if what == "Favourite":
                m.flip("favourites", a)
            elif what == "Hidden":
                m.flip("hidden", a)
                if m.is_in("hidden", a):
                    self.say("Settings shows it again")
            elif what == "Shortcut":
                if not m.step_shortcut(a, by):
                    self.say("All four are in use")
            elif what == "Category":
                m.step_category(a, by)
            elif what == "Change order":
                self.picked[self.cat] = key(a)
                self.rebuild()
                if a in self.items:
                    self.moving = [i for i in self.items if i is not SETTINGS]
                    self.mode = "move"
                else:                   # moved to another category, or hidden, just now
                    self.leave()
            return
        if what == "Order":
            m.step("order", ORDERS, by)
        elif what == "Start in":
            m.step("start", m.categories(), by)
        elif what == "Auto start":
            self.other = None if self.starts else self.autostart.other()
            if self.other is None:
                self.set_autostart(not self.starts)
            else:
                self.mode = "ask"       # it is set up for something else
        elif what == "Time zone":
            m.step("zone", clock.ZONES, by)
            self.minute = None
        else:
            k = {"Shortcuts": "shortcut_buttons", "Clock": "hour12",
                 "Battery": "percent", "Hidden apps": "show_hidden"}[what]
            m.step(k, [False, True], by)

    def set_autostart(self, on):
        if not self.autostart.set(on):
            self.say("Couldn't change it")
        self.starts = self.autostart.on()

    # ---- the badge ----
    def end(self, what):
        """Turn off or restart. Everything is saved as it changes, so nothing is lost."""
        if what == "Restart":
            machine.reset()
            return
        self.mode = "off"       # on USB the badge stays on: see draw_off
        power.Off()             # on the battery it ends here
        # as the badge's own Power Off: the hexpansions, and what else it turns off
        from egpio import ePin
        for p in ((2, 12), (2, 13), (1, 8), (1, 9), (1, 10), (1, 11)):
            ePin(p, ePin.OUT).on()
        ePin((2, 2), ePin.OUT).off()

    def back(self, now):
        """In front again: an app was closed."""
        self.away = False
        self.updated = now
        self.back_at = now
        self.held = {}
        self.stale = {}
        self.power_at = None
        self.minute = None
        self.rebuild()          # Most recent and Most used have changed

    def look(self, now):
        """The battery, Wi-Fi and the time: redraw only for a change."""
        if self.power_at is None or time.ticks_diff(now, self.power_at) >= 0:
            self.power_at = time.ticks_add(now, POWER_EVERY)
            try:
                level = min(100, max(0, int(power.BatteryLevel() + 0.5)))
                charging = power.BatteryChargeState() in ("Pre-Charging", "Fast Charging")
                level = self.battery.level(level, charging, time.time() // 60)
            except Exception as e:
                print("Home Sweet Home: battery:", e)
                level, charging = None, False
            if charging and not self.charging:
                self.pulse_from = now
            if (level, charging) != (self.level, self.charging):
                self.level, self.charging = level, charging
                self.dirty = True
        if self.charging and self.mode == "home":
            n = time.ticks_diff(now, self.pulse_from) // PULSE % (2 * STEPS)
            n = min(n, 2 * STEPS - n)
            if n != self.pulse:
                self.pulse = n
                self.dirty = True
        minute = time.time() // 60
        if minute != self.minute:
            self.minute = minute
            self.now = clock.local(self.d["zone"])
            self.dirty = True
        try:
            online = bool(wifi.status())
        except Exception:
            online = False
        if online != self.online:
            self.online = online
            self.dirty = True

    def update(self, delta):
        now = time.ticks_ms()
        if not getattr(self.host, "_focused", True):
            self.away = True
            return True             # the scheduler waits here until we're in front
        if self.away or time.ticks_diff(now, self.updated) > AWAY:
            self.back(now)
        self.updated = now
        if self.stock.menu_items is not self.source:
            self.refresh()
        self.hold(now)
        self.look(now)
        if self.toast and time.ticks_diff(now, self.toast[1]) >= 0:
            self.toast = None
            self.dirty = True
        if self.opening:
            self.dirty = True
            self.opening[1] -= 1
            if self.opening[1] < 0:
                a, self.opening = self.opening[0], None
                self.model.opened(a)
                self.held = {}
                self.away = True
                self.stock.launch(a)    # it says so itself if the app won't start
        if self.ending:
            self.dirty = True
            self.ending[1] -= 1
            if self.ending[1] < 0:
                what, self.ending = self.ending[0], None
                self.end(what)
        Background.update(delta)
        # An animated background and an HDMI mirror need every frame
        if Background.runner or self.mirrored():
            self.dirty = True
        dirty, self.dirty = self.dirty, False
        return dirty

    def mirrored(self):
        f = getattr(display, "is_mirror_active", None)
        try:
            return bool(f and f())
        except Exception:
            return False

    async def background_task(self):
        """Set the badge's clock from the internet, once, when there is Wi-Fi. This
        firmware does that only in its Update app."""
        import async_helpers
        import ntptime

        while True:
            if self.online:
                try:
                    await async_helpers.unblock(ntptime.settime, _nothing)
                    self.minute = None
                    return
                except Exception as e:
                    print("Home Sweet Home: clock:", e)
                    await asyncio.sleep(60)
            await asyncio.sleep(3)

    # ---- drawing ----
    def fit(self, ctx, text, size, width, least=12):
        """The biggest size up to size at which text is no wider than width."""
        k = (text, size, width)
        got = self.sizes.get(k)
        if got is None:
            if len(self.sizes) > 80:
                self.sizes = {}
            ctx.font_size = size
            w = ctx.text_width(text)
            got = size if w <= width else max(least, int(size * width / w))
            self.sizes[k] = got
        return got

    def text(self, ctx, text, x, y, size, width, colour=WHITE):
        ctx.font_size = self.fit(ctx, text, size, width)
        ctx.rgb(*colour)
        ctx.move_to(x, y).text(text)

    def curved(self, ctx, text, radius, size):
        """text along the top edge, each letter turned."""
        ctx.font_size = size
        k = ("curve", text)
        angles = self.sizes.get(k)
        if angles is None:
            w = [ctx.text_width(c) for c in text]
            a = -sum(w) / 2
            angles = []
            for i in w:
                angles.append((a + i / 2) / radius)
                a += i
            self.sizes[k] = angles
        ctx.rgb(*WHITE)
        for c, a in zip(text, angles):
            if c != " ":
                ctx.save()
                ctx.rotate(a)
                ctx.move_to(0, -radius).text(c)
                ctx.restore()

    def draw(self, ctx):
        ctx.save()
        Background.draw(ctx)
        ctx.text_align = ctx.CENTER
        ctx.text_baseline = ctx.MIDDLE
        if self.mode == "home":
            self.draw_home(ctx)
        elif self.mode == "move":
            self.draw_move(ctx)
        elif self.mode == "power":
            self.draw_power(ctx)
        elif self.mode == "off":
            self.draw_off(ctx)
        elif self.mode == "ask":
            self.draw_ask(ctx)
        else:
            self.draw_page(ctx)
        if self.opening:
            self.box(ctx, "Opening " + self.opening[0]["name"])
        elif self.ending:
            self.box(ctx, self.spoken())
        elif self.toast:
            self.box(ctx, self.toast[0])
        if getattr(ctx, "a11y", None):      # the screen reader: not every letter
            ctx.a11y.add_alt(self, self.spoken())
        ctx.restore()
        super().draw(ctx)

    def spoken(self):
        if self.opening:
            return "Opening " + self.opening[0]["name"]
        if self.ending:
            return {"Restart": "Restarting", "Turn off": "Turning off"}[self.ending[0]]
        if self.mode == "off":
            return "Safe to unplug. C restarts"
        if self.mode == "ask":
            return "autoexec.bat already opens %s. Replace it?" % (self.other or "another app")
        if self.toast:
            return self.toast[0]
        if self.mode == "home":
            return self.cat + ": " + self.items[self.sel]["name"]
        if self.mode == "move":
            return "%s: %d of %d" % (self.target["name"], self.sel + 1, len(self.moving))
        return " ".join(self.rows()[self.row])

    def box(self, ctx, text):
        ctx.rgb(*ORANGE).round_rectangle(-104, -22, 208, 44, 9).fill()
        ctx.text_align = ctx.CENTER
        self.text(ctx, text, 0, 0, 22, 192, BLACK)

    def draw_home(self, ctx):
        self.curved(ctx, clock.date_text(self.now), 107, 18)
        self.text(ctx, clock.time_text(self.now, self.d["hour12"]), 0, -80, 30, 130)

        self.line(ctx, -66)
        if self.shortcuts_shown():
            self.draw_list(ctx, self.items, 1, -25, 25)
            self.draw_category(ctx, 26)
            self.line(ctx, 40)
            self.draw_shortcuts(ctx)
        else:
            self.draw_list(ctx, self.items, 2, 4, 28)
            self.draw_category(ctx, 81)
        self.draw_status(ctx)

    def line(self, ctx, y):
        ctx.rgb(*LINE).rectangle(-84, y, 168, 1).fill()

    def draw_category(self, ctx, y):
        k = ("cat", self.cat)
        ctx.font_size = 21
        w = self.sizes.get(k)
        if w is None:
            w = self.sizes[k] = min(130, ctx.text_width(self.cat))
        self.text(ctx, self.cat, 0, y, 21, 130, ORANGE)
        for s in (-1, 1):
            x = s * (w / 2 + 11)
            ctx.move_to(x, y - 7).line_to(x + s * 9, y).line_to(x, y + 7).close_path().fill()

    def draw_list(self, ctx, items, each, y, gap):
        """The picked one in the middle, with up to each others above and below. The
        ends join up, as they do for the joystick; a list too short for that stays put."""
        n = len(items)
        moving = self.mode == "move"
        if n <= 2 * each and not moving:
            at = y - (n - 1) * gap / 2
            for i, a in enumerate(items):
                on = i == self.sel
                self.text(ctx, a["name"], 0, at, 32 if on else 22, self.wide(at),
                          ORANGE if on else WHITE)
                at += gap
            return
        self.text(ctx, items[self.sel]["name"], 0, y, 32, 224,
                  YELLOW if moving else ORANGE)
        for j in range(1, each + 1):
            dy = gap + (j - 1) * 24
            for s in (-1, 1):
                i = self.sel + s * j
                if not moving or 0 <= i < n:
                    at = y + s * dy
                    self.text(ctx, items[i % n]["name"], 0, at, 22, self.wide(at))

    def wide(self, y):
        """How wide a line of text can be there, on the round screen."""
        return int(2 * math.sqrt(116 * 116 - y * y) - 8 - abs(y) / 6)

    def draw_shortcuts(self, ctx):
        got = []
        for i, b in enumerate(BUTTONS):
            a, name = self.model.shortcut(b)
            text = a and a.get("short") or name or "empty"
            got.append((b, a, self.short(ctx, text, 56 if i == 3 else 60)))
        # two columns, each as wide as its longer name, in the middle together
        left = max(got[0][2][2], got[2][2][2])
        right = max(got[1][2][2], got[3][2][2])
        start = -(left + right + 58) / 2
        for i, (b, a, (text, size, _)) in enumerate(got):
            x = start if i % 2 == 0 else start + left + 36
            y = 55 if i < 2 else 78
            ctx.rgb(*(ORANGE if a else DIM)).round_rectangle(x, y - 10, 18, 20, 4).fill()
            ctx.text_align = ctx.CENTER
            self.text(ctx, b, x + 9, y, 18, 18, BLACK)
            ctx.text_align = ctx.LEFT
            ctx.font_size = size
            ctx.rgb(*(WHITE if a else DIM)).move_to(x + 22, y).text(text)
        ctx.text_align = ctx.CENTER

    def short(self, ctx, text, width):
        """(text, size, width): text if it fits, else its first word, a little smaller
        or cut if need be."""
        k = ("short", text, width)
        got = self.sizes.get(k)
        if got is None:
            ctx.font_size = 17
            if ctx.text_width(text) > width and " " in text:
                text = text.split(" ")[0]       # "Ace Commander": "Ace"
            ctx.font_size = size = self.fit(ctx, text, 17, width, 13)
            while len(text) > 1 and ctx.text_width(text) > width:
                text = text[:-1]
            ctx.font_size = size
            got = self.sizes[k] = (text, size, ctx.text_width(text))
        return got

    def draw_status(self, ctx):
        # charging, the picture moves, so the number is there whatever the setting
        percent = (self.d["percent"] or self.charging) and self.level is not None
        x = -36 if percent else -20
        y = 102
        # Wi-Fi: a dot and two waves
        ctx.line_width = 2.5
        ctx.rgb(*(GREEN if self.online else DIM))
        for r in (7, 13):
            ctx.begin_path()
            ctx.arc(x, y + 6, r, -math.pi * 0.75, -math.pi * 0.25, 0).stroke()
        ctx.begin_path()
        ctx.arc(x, y + 5, 2.5, 0, math.pi * 2, 0).fill()
        if not self.online:
            ctx.rgb(*RED).move_to(x - 10, y + 8).line_to(x + 10, y - 9).stroke()
        # the battery
        x += 17
        ctx.rgb(*WHITE).round_rectangle(x, y - 6, 25, 13, 2).fill()
        ctx.rectangle(x + 25, y - 2, 3, 5).fill()
        ctx.rgb(*BLACK).rectangle(x + 1.5, y - 4.5, 22, 10).fill()
        level = self.level or 0
        if self.charging:               # it fills and empties, in yellow
            full, colour = self.pulse / STEPS, YELLOW
        else:
            full, colour = level / 100, RED if level < 20 else GREEN
        ctx.rgb(*colour).rectangle(x + 3, y - 3, 19 * full, 7).fill()
        if percent:
            ctx.text_align = ctx.LEFT
            self.text(ctx, "%d%%" % level, x + 32, y, 17, 40)
            ctx.text_align = ctx.CENTER

    def draw_page(self, ctx):
        rows = self.rows()
        menu = self.mode == "menu"
        self.text(ctx, self.target["name"] if menu else SETTINGS["name"], 0, -91, 20, 124, ORANGE)
        step = 24 if len(rows) < 7 else 22 if len(rows) < 8 else 20
        y = -(len(rows) - 1) * step / 2 - (2 if menu else -4)
        for i, (label, value) in enumerate(rows):
            on = i == self.row
            if on:
                ctx.rgb(*BAR).round_rectangle(-94, y - step / 2, 188, step, 6).fill()
            ctx.text_align = ctx.LEFT
            self.text(ctx, label, -86, y, 20, 96 if value else 172, YELLOW if on else WHITE)
            if value:
                ctx.text_align = ctx.RIGHT
                self.text(ctx, value, 86, y, 20, 88, YELLOW if on else BLUE)
            y += step
        ctx.text_align = ctx.CENTER
        self.text(ctx, "C change   F back", 0, 94, 16, 126, DIM)

    def draw_power(self, ctx):
        self.text(ctx, "Power", 0, -80, 22, 140, ORANGE)
        for i, (label, _) in enumerate(self.rows()):
            y = -22 + i * 46
            on = i == self.row
            if on:
                ctx.rgb(*BAR).round_rectangle(-80, y - 20, 160, 40, 10).fill()
            self.text(ctx, label, 0, y, 28, 150, YELLOW if on else WHITE)
        self.text(ctx, "C choose   F back", 0, 94, 16, 126, DIM)

    def draw_ask(self, ctx):
        self.text(ctx, "Auto start", 0, -84, 22, 140, ORANGE)
        self.text(ctx, "autoexec.bat already opens", 0, -44, 18, 200)
        self.text(ctx, self.other or "another app", 0, -14, 26, 216, YELLOW)
        self.text(ctx, "Replace it?", 0, 24, 24, 200)
        self.text(ctx, "The old file is kept", 0, 54, 16, 190, DIM)
        self.text(ctx, "C yes   F no", 0, 90, 18, 126, BLUE)

    def draw_off(self, ctx):
        """On USB the badge can't turn itself off; on the battery this never shows."""
        ctx.rgb(*BLACK).rectangle(-120, -120, 240, 240).fill()
        self.text(ctx, "Safe to unplug", 0, -12, 26, 200, ORANGE)
        self.text(ctx, "C restart", 0, 24, 18, 150, DIM)

    def draw_move(self, ctx):
        self.text(ctx, "Change order", 0, -86, 20, 136, ORANGE)
        ctx.rgb(*BAR).round_rectangle(-112, -18, 224, 36, 8).fill()
        self.draw_list(ctx, self.moving, 2, 0, 32)
        self.text(ctx, "C done   F cancel", 0, 94, 16, 126, DIM)

