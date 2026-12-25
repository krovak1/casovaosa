"""Čtení exportů polohy (Google Timeline z Androidu a iPhonu, starší Takeout, GPX) a skládání dnů. Bez Qt a bez sítě.

Časy se ukládají jako „místní čas“ v sekundách (UTC + posun zóny), takže 14:00 v Tokiu je i v aplikaci 14:00.
Úsek: {k: "v"|"a", s, e, la, lo, la2, lo2, pid, nm, ad, ty, m, km, g}; g=1 dopočítáno z bodů, g=2 z fotek.
"""
import bisect
import json
import math
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime

DAY = 86400
MODES = {
    "WALKING": "walk", "ON_FOOT": "walk", "HIKING": "walk", "RUNNING": "run", "CYCLING": "bike", "ON_BICYCLE": "bike",
    "IN_PASSENGER_VEHICLE": "car", "IN_VEHICLE": "car", "IN_CAR": "car", "DRIVING": "car", "IN_TAXI": "car", "IN_ROAD_VEHICLE": "car",
    "MOTORCYCLING": "moto", "IN_TWO_WHEELER_VEHICLE": "moto", "IN_BUS": "bus", "IN_TRAM": "tram", "IN_SUBWAY": "metro",
    "IN_TRAIN": "train", "IN_RAIL_VEHICLE": "train", "FLYING": "plane", "IN_FERRY": "boat", "BOATING": "boat", "SAILING": "boat",
    "SKIING": "ski", "SNOWBOARDING": "ski",
}


class FormatError(Exception):
    pass


def dist(la1, lo1, la2, lo2):
    """Vzdálenost v km."""
    p1, p2 = math.radians(la1), math.radians(la2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(a)))


def local_off(t):
    """Posun místní zóny počítače v daném okamžiku (s)."""
    try:
        return int(datetime.fromtimestamp(t).astimezone().utcoffset().total_seconds())
    except (OverflowError, OSError, ValueError):
        return 3600


def ptime(s):
    """ISO čas nebo milisekundy -> (UTC sekundy, posun nebo None)."""
    if s is None or s == "":
        return None, None
    if isinstance(s, (int, float)) or str(s).isdigit():
        return int(s) / 1000, None
    s = str(s)
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?(.*)$", s)
        if not m:
            return None, None
        try:
            d = datetime.fromisoformat(m[1] + m[3].replace("Z", "+00:00"))
        except ValueError:
            return None, None
    if d.tzinfo is None:
        return d.timestamp(), None
    return d.timestamp(), None if s.endswith("Z") else int(d.utcoffset().total_seconds())


def pll(v):
    """'50.1°, 14.2°' | 'geo:50.1,14.2' | {latLng: …} -> (la, lo)"""
    if isinstance(v, dict):
        v = v.get("latLng") or v.get("LatLng") or ""
    n = re.findall(r"-?\d+(?:\.\d+)?", str(v or ""))
    if len(n) < 2:
        return None
    return _ok(float(n[0]), float(n[1]))


def _ok(la, lo):
    return (round(la, 6), round(lo, 6)) if abs(la) <= 90 and abs(lo) <= 180 and (la or lo) else None


def _e7(o, a="latitudeE7", b="longitudeE7"):
    if not o or o.get(a) is None or o.get(b) is None:
        return None
    la, lo = o[a], o[b]
    if la > 900000000:          # stará chyba přetečení v exportech Googlu
        la -= 4294967296
    if lo > 1800000000:
        lo -= 4294967296
    return _ok(la / 1e7, lo / 1e7)


def _mode(s):
    return MODES.get(re.sub(r"[^A-Z]+", "_", str(s or "").upper()), "other")


def _type(s):
    s = re.sub(r"[^A-Z]+", "_", str(s or "").upper()).replace("TYPE_", "").replace("INFERRED_", "")
    return s if s in ("HOME", "WORK") else ""


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


class Batch:
    """Úseky a body z jednoho souboru, zatím v UTC."""

    def __init__(self):
        self.segs, self.pts, self.offs = [], [], []

    def seg(self, s, e, off, **kw):
        if s is None or e is None or e <= s or e - s > 60 * DAY:
            return
        self.segs.append({"s": s, "e": e, "_o": off, **{k: v for k, v in kw.items() if v not in (None, "")}})

    def pt(self, t, off, ll):
        if t and ll:
            self.pts.append((t, off, ll[0], ll[1]))

    def days(self):
        """Převede na místní čas a rozdělí po dnech: {den: {"segs": [...], "pts": [...]}}"""
        known = sorted((g["s"], g["_o"]) for g in self.segs if g.get("_x"))
        ks = [k[0] for k in known]

        def off(t, o):
            i = bisect.bisect_right(ks, t) - 1
            if i >= 0 and t - ks[i] < 2 * DAY:
                return known[i][1]
            return local_off(t) if o is None else o

        out = {}

        def day(d):
            return out.setdefault(d, {"segs": [], "pts": []})
        for g in self.segs:
            o = g["_o"] if g.get("_x") else off(g["s"], g["_o"])
            g = {k: v for k, v in g.items() if k not in ("_o", "_x")}
            g["s"], g["e"] = int(g["s"] + o), int(g["e"] + o)
            for d in range(g["s"] // DAY, (g["e"] - 1) // DAY + 1):
                day(d)["segs"].append(g)
        for t, o, la, lo in sorted(self.pts, key=lambda p: p[0]):
            w = int(t + off(t, o))
            p = day(w // DAY)["pts"]
            # zahušťovat nemá smysl: stačí bod po 10 s nebo 8 m
            if p and w - p[-1][0] < 10 and dist(p[-1][1], p[-1][2], la, lo) < .008:
                continue
            p.append([w, la, lo])
        return out


def _device(items, b):
    """Nový export z telefonu (Android i iPhone)."""
    for x in items:
        if not isinstance(x, dict):
            continue
        s, o = ptime(x.get("startTime"))
        e, _ = ptime(x.get("endTime"))
        if s is None:
            continue
        ex = x.get("startTimeTimezoneUtcOffsetMinutes")
        exact = {}
        if ex is not None:
            o, exact = int(ex) * 60, {"_x": 1}
        if x.get("visit"):
            v = x["visit"]
            if int(_num(v.get("hierarchyLevel"))) > 0:      # obchod uvnitř nákupního centra apod.
                continue
            c = v.get("topCandidate") or {}
            ll = pll(c.get("placeLocation"))
            if ll:
                b.seg(s, e, o, k="v", la=ll[0], lo=ll[1], pid=c.get("placeId") or c.get("placeID"), ty=_type(c.get("semanticType")), **exact)
        elif x.get("activity"):
            a = x["activity"]
            p, q = pll(a.get("start")), pll(a.get("end"))
            if p and q:
                b.seg(s, e, o, k="a", la=p[0], lo=p[1], la2=q[0], lo2=q[1], m=_mode((a.get("topCandidate") or {}).get("type")),
                      km=round(_num(a.get("distanceMeters")) / 1000, 3) or round(dist(*p, *q), 3), **exact)
        for p in x.get("timelinePath") or []:
            if p.get("time"):
                t, po = ptime(p["time"])
            else:
                t, po = s + _num(p.get("durationMinutesOffsetFromStartTime")) * 60, o
            b.pt(t, po, pll(p.get("point")))


def _raw(items, b):
    for r in items or []:
        p = r.get("position") if isinstance(r, dict) else None
        if p and _num(p.get("accuracyMeters")) <= 100:
            t, o = ptime(p.get("timestamp"))
            b.pt(t, o, pll(p.get("LatLng") or p.get("latLng")))


def _semantic(items, b):
    """Starší Takeout: Semantic Location History/2023/2023_MAY.json"""
    for x in items:
        v, a = x.get("placeVisit"), x.get("activitySegment")
        d = (v or a or {}).get("duration") or {}
        s, o = ptime(d.get("startTimestamp") or d.get("startTimestampMs"))
        e, _ = ptime(d.get("endTimestamp") or d.get("endTimestampMs"))
        if s is None or e is None:
            continue
        if v:
            loc = v.get("location") or {}
            ll = _e7(loc) or _e7(v, "centerLatE7", "centerLngE7")
            if ll:
                b.seg(s, e, o, k="v", la=ll[0], lo=ll[1], pid=loc.get("placeId"), nm=loc.get("name"),
                      ad=(loc.get("address") or "").replace("\n", ", "), ty=_type(loc.get("semanticType")))
        elif a:
            p, q = _e7(a.get("startLocation")), _e7(a.get("endLocation"))
            raw = (a.get("simplifiedRawPath") or {}).get("points") or []
            way = (a.get("waypointPath") or {}).get("waypoints") or []
            for r in raw:
                t, po = ptime(r.get("timestamp") or r.get("timestampMs"))
                b.pt(t, po, _e7(r, "latE7", "lngE7"))
            if not raw and way:
                for i, r in enumerate(way):
                    b.pt(s + (e - s) * (i + 1) / (len(way) + 1), o, _e7(r, "latE7", "lngE7"))
            if p and q:
                b.seg(s, e, o, k="a", la=p[0], lo=p[1], la2=q[0], lo2=q[1], m=_mode(a.get("activityType")),
                      km=round(_num(a.get("distance") or (a.get("waypointPath") or {}).get("distanceMeters")) / 1000, 3) or round(dist(*p, *q), 3))


def _records(text, b, progress):
    """Records.json bývá obrovský, proto se čte po jednotlivých bodech."""
    i, dec, n = text.index("[", text.index('"locations"')) + 1, json.JSONDecoder(), 0
    ws = re.compile(r"[\s,]*")
    while True:
        i = ws.match(text, i).end()
        if i >= len(text) or text[i] == "]":
            break
        r, i = dec.raw_decode(text, i)
        n += 1
        if n % 20000 == 0:
            progress(i / len(text))
        if _num(r.get("accuracy")) <= 200:
            t, o = ptime(r.get("timestamp") or r.get("timestampMs"))
            b.pt(t, o, _e7(r))


def _gpx(data, b):
    try:
        if re.search(rb"<!(DOCTYPE|ENTITY)", data[:4000], re.I):
            raise FormatError("Soubor GPX obsahuje nepovolené definice.")
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise FormatError("Soubor GPX je poškozený.") from e
    for p in root.iter():
        if p.tag.rsplit("}", 1)[-1] in ("trkpt", "rtept"):
            t = next((c.text for c in p if c.tag.rsplit("}", 1)[-1] == "time"), None)
            tt, o = ptime((t or "").strip())
            b.pt(tt, o, _ok(_num(p.get("lat")), _num(p.get("lon"))))


def parse(path, progress=lambda f: None):
    """Přečte soubor a vrátí Batch.days()."""
    with open(path, "rb") as f:
        data = f.read()
    b = Batch()
    if data[:400].lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"<"):
        _gpx(data, b)
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            raise FormatError("Tohle není textový soubor JSON ani GPX.") from e
        del data
        try:
            if re.search(r'^\s*\{\s*"locations"', text[:300]):
                _records(text, b, progress)
            else:
                j = json.loads(text)
                del text
                progress(.5)
                if isinstance(j, list):
                    _device(j, b)
                elif "semanticSegments" in j or "rawSignals" in j:
                    _device(j.get("semanticSegments") or [], b)
                    _raw(j.get("rawSignals"), b)
                elif "timelineObjects" in j:
                    _semantic(j["timelineObjects"], b)
                else:
                    raise FormatError("V souboru není historie polohy z Google Map.")
        except (ValueError, RecursionError) as e:
            raise FormatError("Soubor JSON je poškozený nebo neúplný.") from e
    if not b.segs and not b.pts:
        raise FormatError("V souboru není žádná poloha.")
    progress(.8)
    return b.days()


# ---------------------------------------------------------------- skládání dne
def derive(pts, flag=1, radius=.15, stay=600):
    """Ze samotných bodů odhadne zastávky (aspoň `stay` sekund v okruhu `radius` km) a přesuny mezi nimi."""
    segs, i, n, last = [], 0, len(pts), None

    def move(a, z):
        """přesun mezi body a..z (včetně)"""
        km = sum(dist(*pts[x][1:3], *pts[x + 1][1:3]) for x in range(a, z))
        s, e = pts[a][0], pts[z][0]
        if e <= s or km < .1:
            return
        v = km / ((e - s) / 3600)
        m = "other" if flag == 2 else "walk" if v < 7 else "bike" if v < 20 and km < 40 else "plane" if v > 260 and km > 150 else "car"
        segs.append({"k": "a", "s": s, "e": e, "la": pts[a][1], "lo": pts[a][2], "la2": pts[z][1], "lo2": pts[z][2], "m": m, "km": round(km, 3), "g": flag})
    while i < n:
        j, la, lo = i, pts[i][1], pts[i][2]
        while j + 1 < n and dist(la, lo, pts[j + 1][1], pts[j + 1][2]) < radius:
            j += 1
            c = j - i + 1
            la += (pts[j][1] - la) / c
            lo += (pts[j][2] - lo) / c
        if pts[j][0] - pts[i][0] >= stay or flag == 2:
            if last is not None:
                move(last, i)
            segs.append({"k": "v", "s": pts[i][0], "e": max(pts[j][0], pts[i][0] + 60), "la": round(la, 6), "lo": round(lo, 6), "g": flag})
            last, i = j, j + 1
        else:
            if last is None:
                last = i
            i += 1
    if last is not None and last < n - 1 and flag == 1:
        move(last, n - 1)
    return segs


def clean(pts):
    """Zahodí skoky, které by znamenaly rychlost přes 1200 km/h."""
    out = []
    for p in pts:
        if out:
            dt = p[0] - out[-1][0]
            if dt <= 0 or dist(out[-1][1], out[-1][2], p[1], p[2]) > .3 + dt / 3:
                continue
        out.append(p)
    return out


def merge(old, new):
    """Přidá nová data ke dni. Novější úsek nahradí starší, se kterým se překrývá; nic dalšího se neztrácí."""
    old = old or {"segs": [], "pts": []}
    ns = [g for g in new["segs"] if not g.get("g")]
    seen, uniq = set(), []
    for g in ns:
        k = (g["k"], g["s"], g["e"])
        if k not in seen:
            seen.add(k)
            uniq.append(g)
    keep = []
    for g in old["segs"]:
        if g.get("g"):
            continue
        r = next((n for n in uniq if min(g["e"], n["e"]) - max(g["s"], n["s"]) > 60), None)
        if r is None:
            keep.append(g)
        elif r["k"] == g["k"] == "v":           # starý export znal názvy, nový už je nemá
            for f in ("nm", "ad", "pid", "ty"):
                if g.get(f) and not r.get(f):
                    r[f] = g[f]
    segs = sorted(keep + uniq, key=lambda g: (g["s"], g["e"]))
    pts = {p[0]: p for p in old["pts"]}
    pts.update({p[0]: p for p in new["pts"]})
    pts = clean([pts[k] for k in sorted(pts)])
    if not segs and pts:
        segs = derive(pts)
    return {"segs": segs, "pts": pts}


def summary(d, rec):
    """Stručný přehled dne pro kalendář, místa a statistiky."""
    a, z = d * DAY, (d + 1) * DAY
    km, modes, visits = 0, {}, []
    for g in rec["segs"]:
        s, e = max(a, g["s"]), min(z, g["e"])
        if e <= s:
            continue
        if g["k"] == "a":
            k = g.get("km", 0) if g["s"] >= a else 0      # cesta přes půlnoc se počítá ke dni, kdy začala
            km += k
            m = modes.setdefault(g.get("m", "other"), [0, 0])
            m[0] = round(m[0] + k, 3)
            m[1] += e - s
        else:
            visits.append({f: g[f] for f in ("la", "lo", "pid", "nm", "ad", "ty", "g") if g.get(f)} | {"s": s, "e": e})
    return {"km": round(km, 2), "m": modes, "v": visits, "p": len(rec["pts"])}


def track(d, rec):
    """Trasa dne: [{i, k, m, pts:[[čas, la, lo]…]}]; i = pořadí úseku."""
    a, z, out, used = d * DAY, (d + 1) * DAY, [], 0
    P = rec["pts"]
    T = [p[0] for p in P]
    for i, g in enumerate(rec["segs"]):
        s, e = max(a, g["s"]), min(z, g["e"])
        if e <= s:
            continue
        lo, hi = bisect.bisect_right(T, s), bisect.bisect_left(T, e)
        if s - used > 120 and out:                        # mezera mezi úseky: jen body, bez dopravy
            gap = P[bisect.bisect_right(T, used):lo]
            if gap:
                out.append({"i": -1, "k": "a", "m": "other", "pts": [[used, *out[-1]["pts"][-1][1:]], *gap, [s, g["la"], g["lo"]]]})
        if g["k"] == "v":
            pts = [[s, g["la"], g["lo"]], [e, g["la"], g["lo"]]]
        else:
            pts = P[lo:hi]
            if g["s"] >= a or not pts:
                pts = [[s, g["la"], g["lo"]]] + pts
            if g["e"] <= z or len(pts) < 2:
                pts = pts + [[e, g["la2"], g["lo2"]]]
        out.append({"i": i, "k": g["k"], "m": g.get("m", ""), "pts": pts})
        used = max(used, e)
    return out


def thin(pts):
    """Zředí trasu pro pohled na celý rok: krátká po 120 m, dlouhá nejvýš asi 40 bodů."""
    step = max(.12, sum(dist(*a[1:], *b[1:]) for a, b in zip(pts, pts[1:])) / 40)
    out = [pts[0]]
    for p in pts[1:-1]:
        if dist(*out[-1][1:], *p[1:]) >= step:
            out.append(p)
    return out + [pts[-1]]


def to_gpx(d, rec, name):
    from xml.sax.saxutils import escape
    o = ['<?xml version="1.0" encoding="UTF-8"?>', '<gpx version="1.1" creator="Časová osa" xmlns="http://www.topografix.com/GPX/1/1">']
    tr = track(d, rec)
    for t in tr:
        if t["k"] == "v":
            la, lo = t["pts"][0][1:]
            g = rec["segs"][t["i"]]
            o.append(f'<wpt lat="{la}" lon="{lo}"><name>{escape(name(g))}</name></wpt>')
    o.append(f"<trk><name>{day_iso(d)}</name><trkseg>")
    for t in tr:
        for w, la, lo in t["pts"]:
            u = w - local_off(w)
            o.append(f'<trkpt lat="{la}" lon="{lo}"><time>{time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(u))}</time></trkpt>')
    return "\n".join(o + ["</trkseg></trk></gpx>"])


def day_iso(d):
    return time.strftime("%Y-%m-%d", time.gmtime(d * DAY))
