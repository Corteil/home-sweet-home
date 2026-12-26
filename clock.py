"""The time and date to show. The badge's clock is kept in UTC. No badge imports."""
import time

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

UK = "UK"
# "UK" changes to summer time by itself; the others are fixed minutes from UTC
ZONES = [UK] + [h * 60 for h in range(-12, 15)] + [-570, -210, 210, 270, 330, 345, 390, 570, 630, 765]
ZONES = [UK] + sorted(ZONES[1:])


def zone_name(zone):
    if zone == UK:
        return "UK"
    if not zone:
        return "UTC"
    h, m = divmod(abs(zone), 60)
    return "UTC%s%d%s" % ("-" if zone < 0 else "+", h, ":%02d" % m if m else "")


def is_set(t):
    """The badge starts in the year 2000 until something sets its clock."""
    return t[0] >= 2025


def uk_summer(t):
    """Is UTC time t (a localtime tuple) in British Summer Time? From 01:00 UTC on
    March's last Sunday to 01:00 UTC on October's."""
    month, day, hour, weekday = t[1], t[2], t[3], t[6]
    if month != 3 and month != 10:
        return 3 < month < 10
    last = (weekday + 31 - day) % 7             # the 31st's weekday, Monday 0
    sunday = 31 - (last + 1) % 7
    after = day > sunday or (day == sunday and hour >= 1)
    return after if month == 3 else not after


def local(zone, now=None):
    """The local time as a tuple, or None if the badge's clock isn't set."""
    if now is None:
        now = time.time()
    t = time.gmtime(now)
    if not is_set(t):
        return None
    if zone == UK:
        minutes = 60 if uk_summer(t) else 0
    else:
        minutes = zone
    return time.gmtime(now + minutes * 60) if minutes else t


def time_text(t, hour12=False):
    if t is None:
        return "--:--"
    h = t[3]
    if hour12:
        return "%d:%02d %s" % ((h + 11) % 12 + 1, t[4], "am" if h < 12 else "pm")
    return "%02d:%02d" % (h, t[4])


def date_text(t):
    if t is None:
        return "Clock not set"
    return "%s %d %s" % (DAYS[t[6]], t[2], MONTHS[t[1] - 1])
