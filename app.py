"""What the badge starts: a loading screen, until the home screen (home.py) is ready.

It is small, so it shows at once; the rest is loaded a step at a time, with a bar. The
badge knows only this object, so home.py uses it for its buttons and to step aside.
"""
import asyncio
import os
import sys

import app
from system.eventbus import eventbus
from system.patterndisplay.events import PatternEnable
from system.scheduler import scheduler
from system.scheduler.events import RequestStopAppEvent

STEPS = ("clock", "model", "home")


def _drop_old_source():
    """The app store updates without deleting, and MicroPython runs an x.py before an
    x.mpy: remove the source of what is compiled now."""
    here = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
    names = os.listdir(here)
    for n in STEPS:
        if n + ".mpy" in names and n + ".py" in names:
            try:
                os.remove(here + "/" + n + ".py")
            except OSError as e:
                print("Home Sweet Home:", n, e)


def _end_boot_animation():
    """The badge's spinning tilde: it would cover the loading screen."""
    for a in list(scheduler.on_top_stack):
        if type(a).__name__ == "BoopSpinner":
            scheduler.stop_app(a)
            eventbus.emit(PatternEnable())      # it does this at its end: the LEDs


class HomeSweetHome(app.App):
    def __init__(self):
        super().__init__()
        self.real = None
        self.done = 0

    async def run(self, render_update):
        _end_boot_animation()
        _drop_old_source()
        pkg = __name__.rsplit(".", 1)[0]
        for name in STEPS:
            await render_update()
            __import__(pkg + "." + name)
            self.done += 1
        await render_update()
        self.real = sys.modules[pkg + ".home"].Home(self)
        await self.real.run(render_update)

    async def background_task(self):
        while self.real is None:
            await asyncio.sleep(0.2)
        await self.real.background_task()

    def draw(self, ctx):
        if self.real:
            self.real.draw(ctx)
            return
        ctx.save()
        ctx.rgb(0, 0, 0.18).rectangle(-120, -120, 240, 240).fill()
        ctx.text_align = ctx.CENTER
        ctx.text_baseline = ctx.MIDDLE
        ctx.font_size = 22
        ctx.rgb(0.97, 0.5, 0.01).move_to(0, -14).text("Loading")
        ctx.rgb(0.2, 0.25, 0.45).rectangle(-70, 8, 140, 8).fill()
        ctx.rgb(0.97, 0.5, 0.01).rectangle(-70, 8, 140 * (self.done + 1) // (len(STEPS) + 1), 8).fill()
        ctx.restore()


__app_export__ = HomeSweetHome
