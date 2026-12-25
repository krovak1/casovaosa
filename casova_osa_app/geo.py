"""Čtení exportů polohy (Google Timeline z Androidu a iPhonu, starší Takeout, GPX) a skládání dnů. Bez Qt a bez sítě.

Časy se ukládají jako „místní čas“ v sekundách (UTC + posun zóny), takže 14:00 v Tokiu je i v aplikaci 14:00.
Úsek: {k: "v"|"a", s, e, la, lo, la2, lo2, pid, nm, ad, ty, m, km, g}; g=1 dopočítáno z bodů, g=2 z fotek,
t=1 zapsal telefon sám, u=1 potvrdil uživatel, q=1 aplikace si není jistá a zeptá se.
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


def base(old, new, own=False):
    """Sloučí dvě verze jedné vrstvy. Novější úsek nahradí starší, se kterým se překrývá; nic dalšího se neztrácí."""
    old = old or {"segs": [], "pts": []}
    ns = [g for g in new["segs"] if not g.get("g")]
    seen, uniq = set(), []
    for g in ns:
        k = (g["k"], g["s"], g["e"])
        if k not in seen:
            seen.add(k)
            uniq.append(dict(g))
    keep = []
    for g in old["segs"]:
        if g.get("g"):
            continue
        lim = min(60, (g["e"] - g["s"]) // 2) if own else 60
        r = next((n for n in uniq if min(g["e"], n["e"]) - max(g["s"], n["s"]) > lim), None)
        if r is None:
            keep.append(g)
        elif r["k"] == g["k"] == "v" and not own:           # starý export znal názvy, nový už je nemá
            for f in ("nm", "ad", "pid", "ty"):
                if g.get(f) and not r.get(f):
                    r[f] = g[f]
    segs = sorted(keep + uniq, key=lambda g: (g["s"], g["e"]))
    pts = {p[0]: p for p in old["pts"]}
    pts.update({p[0]: p for p in new["pts"]})
    pts = clean([pts[k] for k in sorted(pts)])
    if not segs and pts and not own:
        segs = derive(pts)
    return {"segs": segs, "pts": pts}


# ---- vrstvy dne: o = co zapsal telefon (úseky mají t=1), i = import z Googlu, fix = opravy a odpovědi uživatele.
# rec["segs"] a rec["pts"] jsou vždy hotový výsledek složený z vrstev, takže se nic nezdvojí a pořadí importů nehraje roli.
def _empty():
    return {"segs": [], "pts": []}


def layers(rec):
    if not rec:
        return _empty(), _empty(), []
    fix = rec.get("fix") or []
    if "o" in rec or "i" in rec:
        return *({"segs": x["segs"], "pts": x["pts"] if "pts" in x else rec["pts"]} if x else _empty() for x in (rec.get("o"), rec.get("i"))), fix
    own, imp = [g for g in rec["segs"] if g.get("t")], [g for g in rec["segs"] if not g.get("t")]
    mine = own and not any(not g.get("g") for g in imp)
    return {"segs": own, "pts": rec["pts"] if mine else []}, {"segs": imp, "pts": [] if mine else rec["pts"]}, fix


def _over(a, b):
    return min(a["e"], b["e"]) - max(a["s"], b["s"])


def _fixes(a, b):
    """Opravy z obou stran; když se dvě týkají téhož, platí novější."""
    out = []
    for f in sorted([*a, *b], key=lambda f: (-f["w"], f["s"], f["e"])):
        if not any(f["k"] == x["k"] and _over(f, x) * 2 >= min(f["e"] - f["s"], x["e"] - x["s"]) for x in out):
            out.append(f)
    return sorted(out, key=lambda f: (f["s"], f["e"], f["k"]))


def _apply(segs, fix):
    out = []
    for g in segs:
        best, bo = None, 0
        for f in fix:
            o, n = _over(f, g), g["e"] - g["s"]
            if f["k"] == g["k"] and o > bo and o * 2 >= (n if g["k"] == "a" else min(n, f["e"] - f["s"])):
                best, bo = f, o
        if best:
            if best.get("x"):                               # „tady jsem nebyl“
                continue
            g = {k: v for k, v in g.items() if k != "q" and not (best.get("nm") and k in ("pid", "ad", "ty", "nm"))}
            if not best.get("n"):
                g.update({k: best[k] for k in ("m", "nm", "pid", "ad", "ty", "la", "lo", "sub") if best.get(k)}, u=1)
        out.append(g)
    return out


def _compose(o, i):
    """Google má přednost tam, kde něco ví; mezery vyplní telefon. Body trasy se berou z podrobnějšího zdroje."""
    real = [dict(g) for g in i["segs"] if not g.get("g")]
    if not o["segs"] and not o["pts"]:
        return i["segs"], i["pts"]
    if not real:
        return o["segs"], o["pts"] or i["pts"]
    iv = []
    for g in sorted(real, key=lambda g: g["s"]):
        if iv and g["s"] <= iv[-1][1]:
            iv[-1][1] = max(iv[-1][1], g["e"])
        else:
            iv.append([g["s"], g["e"]])
    segs, ends = list(real), [(g["s"], g["e"]) for g in real]
    for g in o["segs"]:
        s, n = g["s"], g["e"] - g["s"]
        for a, z in [*iv, [g["e"], g["e"]]]:
            e = min(a, g["e"])
            if e > s:
                m = e - s
                if g["k"] == "v":
                    nb = next((r for r, (rs, re_) in zip(real, ends) if r["k"] == "v" and (abs(re_ - s) <= 60 or abs(rs - e) <= 60) and dist(r["la"], r["lo"], g["la"], g["lo"]) < .15), None)
                    if nb:                                  # totéž místo, jen kousek před nebo po
                        nb["s"], nb["e"] = min(nb["s"], s), max(nb["e"], e)
                    elif m >= 300 or m == n:
                        segs.append({**g, "s": s, "e": e})
                elif m * 10 >= n * 6:
                    segs.append({**g, "s": s, "e": e, "km": round(g.get("km", 0) * m / n, 3)})
            s = max(s, z)
    pts, OT, IT = {}, [p[0] for p in o["pts"]], [p[0] for p in i["pts"]]

    def cut(P, T, a, z):
        return P[bisect.bisect_left(T, a):bisect.bisect_left(T, z)]
    at = -1e18
    for a, z in [*iv, [1e18, 1e18]]:
        pts.update({p[0]: p for p in cut(o["pts"], OT, at, a) or cut(i["pts"], IT, at, a)})
        at = z
    for a, z in ends:
        x, y = cut(o["pts"], OT, a, z), cut(i["pts"], IT, a, z)
        pts.update({p[0]: p for p in (x if len(x) * 2 > len(y) * 3 else y)})
    return sorted(segs, key=lambda g: (g["s"], g["e"])), clean([pts[k] for k in sorted(pts)])


def build(o, i, fix):
    has_o = bool(o["segs"] or o["pts"])
    if has_o:
        i = {"segs": [g for g in i["segs"] if g.get("g") != 2], "pts": i["pts"]}
    has_i = bool(i["segs"] or i["pts"])
    segs, pts = _compose(o, i)
    rec = {"segs": _apply(segs, fix), "pts": pts}
    if has_o and has_i:
        rec.update(o=o, i=i)
    elif fix:
        rec["o" if has_o else "i"] = {"segs": (o if has_o else i)["segs"]}
    if fix:
        rec["fix"] = fix
    return rec


def merge(old, new):
    """Přidá ke dni nová data ze souboru, z cloudu nebo z telefonu."""
    if not any(r and (r.get("fix") or r.get("o") or r.get("i") or any(g.get("t") for g in r["segs"])) for r in (old, new)):
        return base(old, new)
    (o1, i1, f1), (o2, i2, f2) = layers(old), layers(new)
    i = base(i1, i2)
    if not i["segs"]:                                       # zastávky podle fotek
        i = i2 if i2["segs"] else i1
    return build(base(o1, o2, True), i, _fixes(f1, f2))


def fixed(rec, f):
    """Den s jednou opravou navíc."""
    o, i, x = layers(rec)
    return build(o, i, _fixes(x, [f]))


def summary(d, rec):
    """Stručný přehled dne pro kalendář, místa a statistiky."""
    a, z = d * DAY, (d + 1) * DAY
    km, modes, visits, ask = 0, {}, [], []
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
            if g.get("q") and g["s"] >= a:
                ask.append({f: g[f] for f in ("s", "e", "la", "lo", "la2", "lo2", "m", "km")})
        else:
            visits.append({f: g[f] for f in ("la", "lo", "pid", "nm", "ad", "ty", "g", "t", "u", "q", "sub") if g.get(f)} | {"s": s, "e": e})
    return {"km": round(km, 2), "m": modes, "v": visits, "p": len(rec["pts"]), **({"q": ask} if ask else {})}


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
