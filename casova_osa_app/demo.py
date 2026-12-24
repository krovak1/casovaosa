"""Ukázková data: vymyšlených pár týdnů v Brně a okolí, aby šlo aplikaci vyzkoušet bez vlastního exportu."""
import hashlib
import math
import random
import time

from . import geo

PLACES = {"home": (49.2246, 16.5820, "Domov", "HOME"), "work": (49.1700, 16.6060, "Práce", "WORK"), "cafe": (49.1951, 16.6085, "Kavárna u náměstí", ""),
          "park": (49.2070, 16.6070, "Lužánky", ""), "dam": (49.2560, 16.5160, "Brněnská přehrada", ""), "shop": (49.1880, 16.6140, "Nákup", ""),
          "lednice": (48.8020, 16.8050, "Lednice", ""), "mikulov": (48.8060, 16.6380, "Mikulov", "")}


def _way(a, b, s, e, rnd):
    km = geo.dist(*a, *b)
    n, p1, p2, amp = max(6, int(km * 3)), rnd.uniform(1.5, 3), rnd.uniform(4, 7), km / 111 * .09
    out = []
    for i in range(1, n):
        f = i / n
        w = math.sin(f * math.pi) * (math.sin(f * p1 * 3) + .4 * math.sin(f * p2 * 4)) * amp
        out.append([int(s + (e - s) * f), round(a[0] + (b[0] - a[0]) * f + w, 6), round(a[1] + (b[1] - a[1]) * f - w * 1.3, 6)])
    return out


def fill(db):
    rnd, days, pics = random.Random(7), {}, []
    today = int((time.time() + geo.local_off(time.time())) // geo.DAY)
    speed = {"walk": 4.8, "bike": 16, "car": 42, "tram": 19}
    for d in list(range(today - 380, today - 330)) + list(range(today - 75, today)):
        wd = (d + 3) % 7
        if wd < 5:
            plan = [("home", 7.2, ""), ("work", 15.6, rnd.choice(["car", "car", "tram"]))]
            plan += [(rnd.choice(["shop", "cafe", "park"]), 17.4 + rnd.random(), rnd.choice(["tram", "car", "walk"]))] if rnd.random() < .7 else []
            plan += [("home", 24, "car" if rnd.random() < .6 else "tram")]
        elif wd == 5:
            plan = [("home", 9.2, ""), (rnd.choice(["dam", "park"]), 12.5, "bike"), ("cafe", 14.2, "bike"), ("home", 24, "bike")]
        elif rnd.random() < .6:
            plan = [("home", 8.6, ""), ("mikulov", 12.6, "car"), ("lednice", 16.4, "car"), ("home", 24, "car")]
        else:
            plan = [("home", 13, ""), ("park", 15.2, "walk"), ("home", 24, "walk")]
        t0, segs, pts, t, prev = d * geo.DAY, [], [], 0, None
        for pl, until, m in plan:
            la, lo, nm, ty = PLACES[pl]
            if prev:
                km = geo.dist(*prev, la, lo) * 1.25
                e = t + int(km / speed[m] * 3600) + 240
                pts += _way(prev, (la, lo), t0 + t, t0 + e, rnd)
                segs.append({"k": "a", "s": t0 + t, "e": t0 + e, "la": prev[0], "lo": prev[1], "la2": la, "lo2": lo, "m": m, "km": round(km, 2)})
                t = e
            end = geo.DAY if until == 24 else max(t + 1500, int(until * 3600 + rnd.uniform(-600, 600)))
            segs.append({"k": "v", "s": t0 + t, "e": t0 + end, "la": la, "lo": lo, "pid": "demo-" + pl, "nm": nm, **({"ty": ty} if ty else {})})
            if pl in ("dam", "lednice", "mikulov", "park", "cafe"):
                for k in range(rnd.randint(1, 4)):
                    pics.append({"id": f"demo:{d}-{pl}-{k}", "w": int(t0 + t + (end - t) * rnd.random()), "la": la + rnd.uniform(-.002, .002),
                                 "lo": lo + rnd.uniform(-.003, .003), "name": f"{nm} {k + 1}"})
            t, prev = end, (la, lo)
        days[d] = {"segs": segs, "pts": pts}
    db.add_days(days)
    db.set_photos("demo", pics)
    db.set("demo", True)


def picture(pid):
    """Kreslená krajinka místo fotky."""
    h = hashlib.sha256(pid.encode()).digest()
    sky = ["#7dd3fc", "#fdba74", "#a5b4fc", "#93c5fd", "#fca5a5"][h[0] % 5]
    a, b = ["#166534", "#3f6212", "#0f766e", "#1e3a5f"][h[1] % 4], ["#22c55e", "#84cc16", "#14b8a6", "#3b82f6"][h[1] % 4]
    y1, y2, y3, sx = 150 + h[2] % 60, 120 + h[3] % 70, 230 + h[4] % 40, 60 + h[5] % 260
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300" width="400" height="300"><rect width="400" height="300" fill="{sky}"/>'
            f'<circle cx="{sx}" cy="{50 + h[6] % 50}" r="26" fill="#fff7d6"/><path d="M0 {y1}Q100 {y2} 200 {y1}T400 {y2}V300H0Z" fill="{a}"/>'
            f'<path d="M0 {y3}Q130 {y3 - 50} 260 {y3}T400 {y3 - 20}V300H0Z" fill="{b}"/></svg>').encode()
