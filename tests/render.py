"""Draws every screen with the badge's own drawing code: docs/screens.png. See badge.py."""
from badge import *                 # noqa: F401,F403
from PIL import Image, ImageDraw, ImageFont

for name, cat in (("Ace Commander", "Games"), ("Snake", "Games"), ("Tetris", "Games"),
                  ("Beep Game", "Games"), ("Chess", "Games"), ("Gallery", "Media"),
                  ("Radio", "Music"), ("TildaText", "Apps"), ("Audio Player", "Music")):
    put("/apps/" + name.replace(" ", "_"), name, cat)
for name in ("File Explorer", "TildaBASIC", "Screengrab"):
    put("/sdcard/sdcard_apps/" + name.replace(" ", "_"), name, "Apps")
install()
stock, h = start()
m = h.model
from system.launcher.events import AppDirAddedNotificationEvent     # noqa: E402

shots = [("Loading", loading.shot)]


def add(title):
    h.toast = None
    h.dirty = True
    run(120)
    shots.append((title, shot()))


def app(name):
    return [a for a in m.apps if a["name"] == name][0]


for b, n in zip("ABDE", ("Ace Commander", "Gallery", "Radio", "TildaText")):
    m.set_shortcut(b, app(n))
for n in ("Gallery", "TildaText", "Ace Commander", "Radio", "Audio Player"):
    m.flip("favourites", app(n))
h.go("Games")
add("Home, shortcuts shown")
h.d["shortcut_buttons"] = False
h.go("Favourites")
tap("JOYDOWN", 2)
power.level, power.state = 64, "Fast Charging"
h.power_at = None
run(900)
add("Home, shortcuts hidden; charging")
h.d["shortcut_buttons"] = True
sys.path.append("/sdcard")
eventbus.emit(AppDirAddedNotificationEvent("/sdcard/sdcard_apps"))
run(200)
h.go("SD card")
tap("JOYDOWN")
power.level, power.state, wifi.up = 12, "Not Charging", False
h.power_at = None
clock_at[0] = 946684800
m.d["shortcuts"].pop("E")
add("SD card; no Wi-Fi, low battery, clock not set")
clock_at[0], wifi.up, power.level = START, True, 78
h.power_at = h.minute = None
h.go("Games")
hold("C", 900)
tap("JOYDOWN", 2)
add("App menu (hold C)")
tap("JOYDOWN", 2)
tap("C")
add("Change order")
tap("F")
h.open(m.apps[-1])
add("Home settings")
h.mode, h.other = "ask", "Name Badge"
add("Auto start, when it opens another app")
h.mode = "settings"
tap("F")
h.go("System")
h.pick([a["name"] for a in h.items].index("Badge settings"))
m.set_shortcut("E", h.items[h.sel])
add("System, with a shortcut to Badge settings")
m.set_shortcut(None, h.items[h.sel])
h.pick([a["name"] for a in h.items].index("Power"))
tap("C")
add("Power")
tap("JOYDOWN")
tap("JOYUP")
tap("C")
run(300)
add("Turned off, on USB")
h.leave()
h.go("Games")
tap("KEY_4")
h.dirty = True
run(120)
shots.append(("An empty shortcut", shot()))

Z = 440
f = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 22)
n = len(shots)
cols = 4
sheet = Image.new("RGB", (cols * Z, ((n + cols - 1) // cols) * (Z + 20)), (24, 28, 44))
d = ImageDraw.Draw(sheet)
for i, (title, im) in enumerate(shots):
    x, y = i % cols * Z, i // cols * (Z + 20)
    sheet.paste(im.resize((400, 400), Image.LANCZOS), (x + 20, y + 10))
    d.text((x + Z // 2, y + 430), title, font=f, fill=(255, 255, 255), anchor="mm")
out = REPO + "/docs/screens.png"
sheet.save(out)
print(out)
