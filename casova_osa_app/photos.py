"""Čas a poloha fotek: EXIF, název souboru, údaje z OneDrivu. Procházení složek v cloudu i na disku."""
import calendar
import json
import os
import re
import struct
import threading
from concurrent.futures import ThreadPoolExecutor

from . import geo
from .config import CACHE, write_private

IMG = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".avif", ".tif", ".tiff", ".dng")
VID = (".mp4", ".mov", ".m4v", ".3gp", ".mkv", ".webm")
_NAME = re.compile(r"(?<!\d)((?:19|20)\d\d)[-_. ]?(\d\d)[-_. ]?(\d\d)[-_. T]{0,3}(\d\d)[-_.:h]?(\d\d)[-_.:m]?(\d\d)")


def _wall(y, mo, d, h=0, mi=0, s=0):
    if not (1970 <= y < 2100 and 1 <= mo <= 12 and 1 <= d <= 31 and h < 24 and mi < 60 and s < 62):
        return None
    return calendar.timegm((y, mo, d, h, mi, min(s, 59)))


def from_name(name):
    """Místní čas z názvu jako IMG_20240512_143000.jpg. Pixel (PXL_…) používá v názvu UTC."""
    m = _NAME.search(name)
    w = _wall(*map(int, m.groups())) if m else None
    return w + geo.local_off(w) if w and name.upper().startswith("PXL_") else w


def is_screenshot(name):
    return bool(re.match(r"(screenshot|snímek obrazovky|screen[ _-])", name, re.I))


def exif(b):
    """Ze začátku souboru vrátí (místní čas | None, la | None, lo | None)."""
    return read(b)[:3]


def read(b):
    """Jako exif(), navíc jestli údaje pokračují za koncem přečtené části a vyplatí se přečíst víc."""
    i, short = b.find(b"Exif\0\0"), False
    while i >= 0:
        r = _tiff(b[i + 6:])
        if r:
            return r
        i = b.find(b"Exif\0\0", i + 6)
    if b[:4] in (b"II*\0", b"MM\0*"):
        r = _tiff(b)
        if r:
            return r
    if b[:2] == b"\xff\xd8":
        short = b"\xff\xda" not in b           # obrazová data ještě nezačala
    elif b[4:8] == b"ftyp":
        short = True                            # HEIC mívá EXIF až dál v souboru
    return None, None, None, short


def _tiff(t):
    en = {b"II": "<", b"MM": ">"}.get(t[:2])
    if not en or len(t) < 8:
        return None
    size, short = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}, []

    def ifd(o):
        out = {}
        try:
            for k in range(min(300, struct.unpack_from(en + "H", t, o)[0])):
                p = o + 2 + 12 * k
                tag, typ, n = struct.unpack_from(en + "HHI", t, p)
                ln = size.get(typ, 0) * n
                if not 0 < ln <= 200:
                    continue
                q = p + 8 if ln <= 4 else struct.unpack_from(en + "I", t, p + 8)[0]
                if q + ln > len(t):
                    if tag in (1, 2, 3, 4, 0x9003, 0x9004, 0x0132):
                        short.append(tag)
                    continue
                if typ == 2:
                    out[tag] = t[q:q + n].split(b"\0")[0].decode("latin-1")
                elif typ in (3, 4):
                    out[tag] = struct.unpack_from(en + ("H" if typ == 3 else "I"), t, q)[0]
                elif typ == 5:
                    v = struct.unpack_from(en + "II" * n, t, q)
                    out[tag] = [v[x] / v[x + 1] if v[x + 1] else 0 for x in range(0, 2 * n, 2)]
        except struct.error:
            short.append(o)
        return out
    a = ifd(struct.unpack_from(en + "I", t, 4)[0])
    e = ifd(a[0x8769]) if isinstance(a.get(0x8769), int) else {}
    g = ifd(a[0x8825]) if isinstance(a.get(0x8825), int) else {}
    m = re.match(r"(\d{4}):(\d\d):(\d\d)[ T](\d\d):(\d\d):(\d\d)", str(e.get(0x9003) or e.get(0x9004) or a.get(0x0132) or ""))
    w, la, lo = _wall(*map(int, m.groups())) if m else None, None, None
    if isinstance(g.get(2), list) and isinstance(g.get(4), list) and len(g[2]) == 3 == len(g[4]):
        la, lo = (x[0] + x[1] / 60 + x[2] / 3600 for x in (g[2], g[4]))
        la, lo = geo._ok(-la if g.get(1) == "S" else la, -lo if g.get(3) == "W" else lo) or (None, None)
    return w, la, lo, bool(short)


def finish(items):
    """Doplní čas. OneDrive posílá čas z EXIF bez zóny občas jako UTC, proto se pravidlo zjistí z fotek, které mají čas i v názvu."""
    vote = 0
    for p in items:
        if p.get("taken") and not p["name"].upper().startswith("PXL_"):
            n, (t, _) = from_name(p["name"]), geo.ptime(p["taken"])
            if n and t:
                vote += (abs(n - t) < 90) - (abs(n - t - geo.local_off(t)) < 90)
    out, skipped = [], 0
    for p in items:
        w = p.get("w") or from_name(p["name"])
        if not w and p.get("taken"):
            t, _ = geo.ptime(p["taken"])
            w = t and int(t if vote > 0 else t + geo.local_off(t))
        if not w or is_screenshot(p["name"]):
            skipped += 1
            continue
        ll = geo._ok(p["la"], p["lo"]) if p.get("la") is not None and p.get("lo") is not None else None
        out.append({**p, "w": int(w), "la": ll and ll[0], "lo": ll and ll[1]})
    return out, skipped


def scan_cloud(svc, path, status, cancel, early=lambda items: None):
    """Projde složku v cloudu. status je slovník pro průběh {found, done}."""
    def tick():
        status["found"] = status.get("found", 0) + 1
    items = list(svc.photos(path, tick, cancel))
    if not items:
        raise geo.FormatError("V téhle složce ani jejích podsložkách nejsou žádné fotky.")
    early(named(svc, items))
    need = [p for p in items if p.get("head") and not p["video"] and not is_screenshot(p["name"])]
    if need:
        cf = CACHE / f"exif-{svc.id}.json"
        try:
            cache = json.loads(cf.read_text())
        except (OSError, ValueError):
            cache = {}
        errors, lock = [], threading.Lock()

        def lost():
            """Spojení je nejspíš pryč: chyb je hodně a převažují."""
            return len(errors) >= 50 and len(errors) * 3 > status.get("done", 0)

        def one(p):
            k = f"{p['ref']['id']}:{p['ref'].get('hash', '')}"
            if k not in cache and not cancel.is_set() and not lost():
                try:
                    r = read(svc.head(p, 24576))        # obvykle stačí začátek, větší kus jen když údaje nejsou celé
                    if r[3]:
                        r = read(svc.head(p, 262144))
                    cache[k] = r[:3]
                except Exception as e:          # jedna vadná fotka nesmí zastavit ostatní
                    errors.append(e)
            w, la, lo = cache.get(k) or (None, None, None)
            p["w"] = w or p.get("w")
            if la is not None:
                p["la"], p["lo"] = la, lo
            with lock:
                status["done"] = status.get("done", 0) + 1
                if status["done"] % 500 == 0:          # přerušené procházení příště naváže
                    write_private(cf, json.dumps(dict(cache)))
        status["read"] = len(need)
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(one, need))
        write_private(cf, json.dumps(cache))
        if cancel.is_set():
            raise geo.FormatError("Zrušeno.")
        if lost():                    # radši nechat dosavadní fotky, než je přepsat neúplným seznamem
            raise geo.FormatError(f"Spojení s cloudem vypadlo ({errors[-1]}). Hotová část je uložená, dejte Aktualizovat a naváže se.")
        status["bad"] = len(errors)
    out, skipped = finish(items)
    return named(svc, None, out), skipped


def named(svc, items, out=None):
    out = finish(items)[0] if out is None else out
    return [{**{k: v for k, v in p.items() if k != "url"}, "id": f"{svc.id}:{p['id']}"} for p in out]


def scan_local(path, status, cancel):
    items = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in IMG + VID or f.startswith("."):
                continue
            if cancel.is_set():
                raise geo.FormatError("Zrušeno.")
            p, w, la, lo = os.path.join(root, f), None, None, None
            if ext in IMG:
                try:
                    with open(p, "rb") as h:
                        w, la, lo = exif(h.read(262144))
                except OSError:
                    continue
            items.append({"id": "local:" + p, "name": f, "video": ext in VID, "w": w, "la": la, "lo": lo, "ref": {"path": p}})
            status["found"] = status.get("found", 0) + 1
    return finish(items)
