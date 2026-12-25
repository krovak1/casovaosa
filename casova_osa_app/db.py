"""Databáze SQLite: dny, názvy míst a fotky. Jeden soubor, který se dá uložit do cloudu a na jiném počítači zase sloučit."""
import json
import sqlite3
import threading
import time

from . import geo
from .config import DATA

SCHEMA = """
CREATE TABLE IF NOT EXISTS days(d INTEGER PRIMARY KEY, data TEXT NOT NULL, sum TEXT NOT NULL, upd REAL NOT NULL);
CREATE TABLE IF NOT EXISTS places(key TEXT PRIMARY KEY, la REAL, lo REAL, name TEXT, addr TEXT, upd REAL NOT NULL);
CREATE TABLE IF NOT EXISTS photos(id TEXT PRIMARY KEY, src TEXT, w INTEGER, la REAL, lo REAL, name TEXT, ref TEXT, video INTEGER, upd REAL);
CREATE INDEX IF NOT EXISTS photos_w ON photos(w);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def _open(path):
    c = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
    c.executescript(SCHEMA)
    return c


class DB:
    def __init__(self, path=None):
        self.path = path or DATA / "casovaosa.db"
        self.lock = threading.RLock()
        self.c = _open(self.path)

    # -- meta
    def get(self, k, default=None):
        with self.lock:
            r = self.c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return json.loads(r[0]) if r else default

    def set(self, k, v):
        with self.lock, self.c:
            self.c.execute("REPLACE INTO meta VALUES(?,?)", (k, json.dumps(v)))

    def touch(self):
        """Data se změnila, příště je potřeba uložit do cloudu."""
        self.set("dirty", time.time())

    # -- dny
    def day(self, d):
        with self.lock:
            r = self.c.execute("SELECT data FROM days WHERE d=?", (d,)).fetchone()
        return json.loads(r[0]) if r else None

    def _put(self, d, rec, upd=None):
        self.c.execute("REPLACE INTO days VALUES(?,?,?,?)", (d, json.dumps(rec, ensure_ascii=False, separators=(",", ":")),
                       json.dumps(geo.summary(d, rec), ensure_ascii=False, separators=(",", ":")), upd or time.time()))

    def add_days(self, days, progress=lambda f: None):
        """Sloučí nové dny do databáze. Vrací počet změněných dnů."""
        n = 0
        with self.lock, self.c:
            for i, d in enumerate(sorted(days)):
                old = self.day(d)
                rec = geo.merge(old, days[d])
                if rec["segs"] or rec["pts"]:
                    if rec != old:
                        self._put(d, rec)
                        n += 1
                if i % 100 == 0:
                    progress(i / len(days))
        if n:
            self.touch()
        return n

    def fix(self, f):
        """Oprava nebo odpověď uživatele: uloží se ke každému dni, kterého se úsek týká."""
        with self.lock, self.c:
            for d in range(f["s"] // geo.DAY, (f["e"] - 1) // geo.DAY + 1):
                rec = self.day(d)
                if rec:
                    self._put(d, geo.fixed(rec, f))
        self.touch()

    def between(self, a, b):
        with self.lock:
            return [(d, json.loads(s)) for d, s in self.c.execute("SELECT d,data FROM days WHERE d BETWEEN ? AND ? ORDER BY d", (a, b))]

    def sums(self):
        with self.lock:
            return self.c.execute("SELECT d,sum FROM days ORDER BY d").fetchall()

    # -- místa
    def names(self):
        with self.lock:
            return [dict(zip(("key", "la", "lo", "name", "addr"), r)) for r in self.c.execute("SELECT key,la,lo,name,addr FROM places")]

    def addr(self, key):
        with self.lock:
            r = self.c.execute("SELECT addr FROM places WHERE key=?", (key,)).fetchone()
        return r[0] if r else ""

    def name(self, key, la, lo, name=None, addr=None):
        with self.lock, self.c:
            r = self.c.execute("SELECT name,addr,upd FROM places WHERE key=?", (key,)).fetchone() or ("", "", 0)
            # upd patří vlastnímu názvu: automatická adresa nesmí při slučování přebít název z jiného zařízení
            self.c.execute("REPLACE INTO places VALUES(?,?,?,?,?,?)",
                           (key, la, lo, r[0] if name is None else name, r[1] if addr is None else addr, r[2] if name is None else time.time()))
        self.touch()

    # -- fotky
    def set_photos(self, src, items):
        """Nahradí fotky jednoho zdroje výsledkem nového procházení."""
        now = time.time()
        with self.lock, self.c:
            self.c.execute("DELETE FROM photos WHERE src=?", (src,))
            self.c.executemany("REPLACE INTO photos VALUES(?,?,?,?,?,?,?,?,?)",
                               [(p["id"], src, p["w"], p.get("la"), p.get("lo"), p["name"], json.dumps(p.get("ref") or {}), int(p.get("video", 0)), now) for p in items])
            self._photo_days()
        self.touch()

    def _photo_days(self):
        """Dny bez historie polohy dostanou aspoň zastávky podle GPS z fotek."""
        by = {}
        for w, la, lo in self.c.execute("SELECT w,la,lo FROM photos WHERE la IS NOT NULL ORDER BY w"):
            by.setdefault(w // geo.DAY, []).append([w, la, lo])
        old = {}
        for d, data in self.c.execute("SELECT d,data FROM days WHERE data LIKE '%\"g\":2%' AND data NOT LIKE '%\"fix\"%'").fetchall():
            old[d] = data
        for d in set(old) - set(by):
            self.c.execute("DELETE FROM days WHERE d=?", (d,))
        for d, pts in by.items():
            if d not in old and self.c.execute("SELECT 1 FROM days WHERE d=?", (d,)).fetchone():
                continue
            self._put(d, {"segs": geo.derive(geo.clean(pts), 2), "pts": []})

    def photos(self):
        with self.lock:
            return self.c.execute("SELECT id,src,w,la,lo,name,video FROM photos ORDER BY w").fetchall()

    def photo(self, pid):
        with self.lock:
            r = self.c.execute("SELECT src,name,ref,video FROM photos WHERE id=?", (pid,)).fetchone()
        return {"src": r[0], "name": r[1], "ref": json.loads(r[2]), "video": r[3]} if r else None

    def photo_counts(self):
        with self.lock:
            return dict(self.c.execute("SELECT src,COUNT(*) FROM photos GROUP BY src").fetchall())

    # -- celek
    def wipe(self):
        with self.lock:
            with self.c:
                for t in ("days", "places", "photos", "meta"):
                    self.c.execute(f"DELETE FROM {t}")
            self.c.execute("VACUUM")

    def snapshot(self, path):
        """Konzistentní kopie databáze do jednoho souboru (pro cloud a zálohu). Fotky z disku se nepřenášejí."""
        with self.lock:
            dst = sqlite3.connect(str(path))
            try:
                self.c.backup(dst)
                with dst:
                    dst.execute("DELETE FROM photos WHERE src IN ('local','phone')")
                    dst.execute("DELETE FROM meta")
                dst.execute("VACUUM")
            finally:
                dst.close()

    def merge_file(self, path):
        """Sloučí jinou databázi Časové osy. Vrací počet změněných dnů."""
        with open(path, "rb") as f:
            if f.read(16) != b"SQLite format 3\0":
                raise geo.FormatError("Soubor není databáze Časové osy.")
        o = sqlite3.connect(f"file:{str(path).replace('?', '%3f').replace('#', '%23')}?mode=ro", uri=True)
        n = self.pics = self.addrs = 0           # pics: kolik cloudů má novější seznam fotek, addrs: kolik přibylo adres míst
        try:
            with self.lock, self.c:
                for d, data, upd in o.execute("SELECT d,data,upd FROM days"):
                    new = json.loads(data)
                    r = self.c.execute("SELECT data,upd FROM days WHERE d=?", (d,)).fetchone()
                    if not r:
                        self._put(int(d), new, upd)
                        n += 1
                        continue
                    old = json.loads(r[0])
                    if old == new:
                        continue
                    if all(g.get("g") == 2 for g in new["segs"]) and not new["pts"]:
                        continue
                    a, b = (old, new) if upd >= r[1] else (new, old)
                    m = geo.merge(a, b)
                    if m != old:
                        self._put(int(d), m, max(upd, r[1]))
                        n += 1
                for row in o.execute("SELECT key,la,lo,name,addr,upd FROM places"):
                    r = self.c.execute("SELECT name,addr,upd FROM places WHERE key=?", (row[0],)).fetchone() or ("", "", -1)
                    win = row if row[5] > r[2] else (*row[:3], *r)
                    new = (*win[:4], win[4] or row[4] or r[1], win[5])
                    self.addrs += bool(new[4] and not r[1])
                    if new[3:] != tuple(r):
                        self.c.execute("REPLACE INTO places VALUES(?,?,?,?,?,?)", new)
                # u každého cloudu platí novější procházení fotek
                have = dict(self.c.execute("SELECT src,MAX(upd) FROM photos GROUP BY src"))
                for src, upd in o.execute("SELECT src,MAX(upd) FROM photos WHERE src NOT IN ('local','phone','demo') GROUP BY src").fetchall():
                    if upd > have.get(src, 0):
                        self.c.execute("DELETE FROM photos WHERE src=?", (src,))
                        self.c.executemany("INSERT OR REPLACE INTO photos VALUES(?,?,?,?,?,?,?,?,?)", o.execute("SELECT id,src,w,la,lo,name,ref,video,upd FROM photos WHERE src=?", (src,)))
                        self.pics += 1
                self._photo_days()
        except (sqlite3.DatabaseError, KeyError, TypeError, ValueError) as e:
            raise geo.FormatError("Databázi se nepodařilo přečíst.") from e
        finally:
            o.close()
        return n
