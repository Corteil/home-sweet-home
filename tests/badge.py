"""Runs the app on a PC against the badge firmware's own launcher, scheduler, buttons
and drawing code (its simulator's ctx, with the badge's fonts), on a clock that jumps.

Needs a checkout of github.com/emfcamp/badge-2024-software, named by BADGE_FIRMWARE, and
    pip install pygame-ce wasmtime requests pillow
"""
import _thread
import asyncio
import builtins
import io
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FIRMWARE = os.environ.get("BADGE_FIRMWARE", "")
if not os.path.isdir(FIRMWARE + "/modules"):
    print("SKIPPED: set BADGE_FIRMWARE to a checkout of badge-2024-software")
    sys.exit(0)

os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
_sleep = time.sleep
START = 1798295520              # Sat 26 Dec 2026, 14:32 UTC


threads = []                    # real ones still to finish (setting the clock)
_start = _thread.start_new_thread


def _start_thread(f, args=(), kwargs={}):
    def go():
        try:
            f(*args, **kwargs)
        finally:
            threads.pop()
    threads.append(1)               # here, as Python counts one only once it runs
    return _start(go, ())


_thread.start_new_thread = _start_thread


class Loop(asyncio.SelectorEventLoop):
    """An event loop whose clock jumps to the next thing due."""
    now = 0.0

    def __init__(self):
        super().__init__()
        real = self._selector.select

        def select(timeout=None):
            if timeout:
                for _ in range(2000):       # a real thread goes first
                    if not threads:
                        break
                    _sleep(0.001)
                self.now += timeout
            return real(0)
        self._selector.select = select

    def time(self):
        return self.now


loop = Loop()
asyncio.set_event_loop(loop)
clock_at = [START]              # what the badge's clock said at the start
time.ticks_ms = lambda: int(loop.now * 1000)
time.ticks_us = lambda: int(loop.now * 1000000)
time.ticks_diff = lambda a, b: a - b
time.ticks_add = lambda a, b: a + b
time.sleep_ms = lambda ms: None
time.time = lambda: clock_at[0] + int(loop.now)
sys.print_exception = lambda e, f=None: traceback.print_exception(e)

sys.path[:0] = [FIRMWARE + "/sim/fakes", FIRMWARE + "/modules", FIRMWARE + "/modules/lib"]
root = tempfile.mkdtemp()       # stands in for the badge's /


def put(folder, name, category=None, manifest=None, body=None, **more):
    """Install an app that counts the buttons it gets."""
    d = "%s%s" % (root, folder)
    os.makedirs(d)
    with open(d + "/metadata.json", "w") as f:
        json.dump(dict(more, name=name, **({"category": category} if category else {})), f)
    if manifest:
        with open(d + "/tildagon.json", "w") as f:
            json.dump({"app": {"category": manifest}}, f)
    with open(d + "/app.py", "w") as f:
        f.write(body or """
import app
from events.input import ButtonDownEvent
from system.eventbus import eventbus
class Test(app.App):
    def __init__(self):
        super().__init__()
        self.got = []
        eventbus.on(ButtonDownEvent, lambda e: self.got.append(e.button.name), self)
__app_export__ = Test
""")


_listdir, _open, _stat = os.listdir, builtins.open, os.stat


def _map(p):
    if isinstance(p, str) and (p.startswith("/apps") or p.startswith("/sdcard")):
        return root + p
    return p


os.listdir = lambda p=".": _listdir(_map(p))
builtins.open = io.open = lambda p, *a, **k: _open(_map(p), *a, **k)

import machine                                              # noqa: E402  the simulator's

sys.modules["frontboards.utils"] = types.SimpleNamespace(detect_frontboard=lambda: year[0])
year = [0x2600]
power = types.SimpleNamespace(level=78.4, state="Not Charging")
power.BatteryLevel = lambda: power.level
power.BatteryChargeState = lambda: power.state
ends = []                       # what turned it off or restarted it
power.Off = lambda: ends.append("off")
machine.reset = lambda: ends.append("reset")


class EPin:
    OUT = 3

    def __init__(self, pin, mode=None):
        self.pin = pin

    def on(self):
        ends.append((self.pin, 1))

    def off(self):
        ends.append((self.pin, 0))


sys.modules["egpio"] = types.SimpleNamespace(ePin=EPin)
sys.modules["power"] = power
wifi = types.SimpleNamespace(up=True)
wifi.status = lambda: wifi.up
sys.modules["wifi"] = wifi
ntp = types.SimpleNamespace(calls=0)


def _settime():
    ntp.calls += 1
    clock_at[0] = START


ntp.settime = _settime
sys.modules["ntptime"] = ntp

import settings                                             # noqa: E402

settings._PATH = root + "/settings.json"
from system.scheduler import scheduler                      # noqa: E402  before the event bus, as at start-up
from events.input import ButtonDownEvent, ButtonUpEvent     # noqa: E402
from events.keyboard import KEYBOARD_BUTTONS                # noqa: E402
from system.eventbus import eventbus                        # noqa: E402
from system.scheduler.events import RequestForegroundPopEvent  # noqa: E402,F401
import display                                              # noqa: E402
import ctx as simctx                                        # noqa: E402,F401

frames = [0]
loading = types.SimpleNamespace(draws=0, done=[], shot=None)   # what its loading screen did
last = [None]
_end = display.end_frame


def _end_frame(c):
    frames[0] += 1
    last[0] = True
    _end(c)


display.end_frame = _end_frame


def boards():
    from frontboards import twentysix
    return twentysix.BUTTONS, twentysix.JOYSTICK


def button(name):
    """A to F, JOYUP and so on, or KEY_ and a keyboard key."""
    if name.startswith("KEY_"):
        return KEYBOARD_BUTTONS[name[4:]]
    b, j = boards()
    return j[name[3:]] if name.startswith("JOY") else b[name]


def run(ms):
    loop.run_until_complete(asyncio.sleep(ms / 1000))


def tap(name, times=1):
    for _ in range(times):
        eventbus.emit(ButtonDownEvent(button(name)))
        run(60)
        eventbus.emit(ButtonUpEvent(button(name)))
        run(60)


def hold(name, ms, release=True):
    """As the badge: a lettered button says it is down again every 200 ms or so."""
    end = loop.now + ms / 1000
    while loop.now < end:
        if name[:3] != "JOY" or end - loop.now >= ms / 1000 - 0.001:
            eventbus.emit(ButtonDownEvent(button(name)))
        run(210)
    if release:
        eventbus.emit(ButtonUpEvent(button(name)))
        run(60)


def install():
    dst = root + "/apps/home_sweet_home"
    os.makedirs(dst)
    for f in _listdir(REPO):
        if f.endswith((".py", ".json")) and f != "home.json":
            shutil.copy(REPO + "/" + f, dst)
    sys.path.insert(0, root)


def start():
    """The launcher, then the app as autoexec.bat starts it. Gives both."""
    from system.launcher.app import Launcher
    from system.boopscreen.app import BoopSpinner
    scheduler.start_app(BoopSpinner(), always_on_top=True)
    stock = Launcher()
    scheduler.start_app(stock, foreground=True)
    from system.notification.app import NotificationService
    scheduler.start_app(NotificationService(), always_on_top=True)
    task = loop.create_task(scheduler._main())
    task.add_done_callback(lambda t: t.cancelled() or t.exception() and print(t.exception()))
    run(100)
    item = [i for i in stock.menu_items if i["name"] == "Home Sweet Home"][0]
    stock.launch(item)
    host = stock._apps["apps.home_sweet_home.app.__app_export__"]
    draw = host.draw

    def watched(ctx):
        if host.real is None:
            loading.draws += 1
            if host.done not in loading.done:
                loading.done.append(host.done)
            if host.done == 2:
                loading.shot = "due"
        draw(ctx)

    host.draw = watched
    while host.real is None:
        run(20)
        if loading.shot == "due":
            loading.shot = shot()
    run(600)
    host.real.autostart.root = root + "/"
    return stock, host.real


def shot():
    """The screen now, as a 240 x 240 PIL image, drawn by the badge's ctx."""
    from PIL import Image, ImageDraw
    import pygame
    from _sim import _sim
    s = _sim._oled_surface
    im = Image.frombytes("RGBA", (240, 240), pygame.image.tobytes(s, "RGBA")).convert("RGB")
    mask = Image.new("L", (240, 240), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, 239, 239], fill=255)
    out = Image.new("RGB", (240, 240), (24, 28, 44))
    out.paste(im, (0, 0), mask)
    return out
