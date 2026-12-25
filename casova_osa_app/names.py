"""Názvy míst z OpenStreetMap (Nominatim), postupně na pozadí.

Pravidla služby (operations.osmfoundation.org/policies/nominatim): nejvýš 1 dotaz za sekundu, u dlouhých úloh
nejvýš 4 za minutu, jedno vlákno, jedno zařízení, výsledky ukládat a na nic se neptat dvakrát.
"""
import json
import threading
import time
import urllib.parse

from . import cloud, config

URL = "https://nominatim.openstreetmap.org/reverse"      # jde změnit v nastaveni.json položkou „nominatim“
FAST, SLOW = 1.1, 15.0                                   # místo, na které se uživatel dívá / hromadné doplňování
BATCH = 120                                              # po kolika názvech uložit databázi do cloudu


class Unknown(cloud.CloudError):
    pass


class Names:
    def __init__(self, db, saved=lambda: None):
        self.db, self.saved = db, saved
        self.cv, self.net = threading.Condition(), threading.Lock()
        self.first, self.rest, self.new = [], [], []
        self.last, self.until, self.why, self.thread = -100.0, 0.0, "", None

    def on(self):
        return bool(config.load()["names"]) and not self.db.get("demo")

    def ask(self, key, la, lo):
        """Jeden dotaz. Volá se i ručně z detailu místa."""
        with self.net:
            time.sleep(max(0, self.last + FAST - time.monotonic()))
            self.last = time.monotonic()
            q = urllib.parse.urlencode({"format": "jsonv2", "lat": la, "lon": lo, "zoom": 18, "accept-language": "cs"})
            try:
                j = json.loads(cloud.request((config.load().get("nominatim") or URL) + "?" + q, limit=500000, timeout=20)[0])
            except ValueError:
                raise cloud.CloudError("OpenStreetMap odpověděla nesrozumitelně.") from None
        d = j.get("address") or {}
        street = " ".join(x for x in (d.get("road") or d.get("suburb") or d.get("hamlet"), d.get("house_number")) if x)
        town = d.get("city") or d.get("town") or d.get("village") or d.get("municipality") or ""
        addr = ", ".join(x for x in (j.get("name") if j.get("name") != d.get("road") else "", street, town) if x) or j.get("display_name", "")
        if not addr:
            raise Unknown("Pro tohle místo OpenStreetMap adresu nezná.")
        self.db.name(key, la, lo, addr=addr)
        return addr

    def queue(self, first=None, rest=None):
        skip = set(self.db.get("noaddr") or [])
        clean = lambda l: [(str(k), float(a), float(b)) for k, a, b in l if k not in skip]
        with self.cv:
            if first is not None:
                self.first = clean(first)
            if rest is not None:
                self.rest = clean(rest)
            if (self.first or self.rest) and not self.thread:
                self.thread = threading.Thread(target=self.run, daemon=True)
                self.thread.start()
            self.cv.notify_all()

    def state(self, n):
        with self.cv:
            return {"on": self.on(), "left": len({x[0] for x in self.first + self.rest}), "why": self.why, "n": len(self.new), "new": self.new[n:]}

    def run(self):
        fresh = 0
        while True:
            with self.cv:
                if not self.on() or not (self.first or self.rest):
                    if fresh:
                        fresh = 0
                        self.saved()
                    self.cv.wait(5)
                    continue
                now = time.monotonic()
                wait = max(self.until, self.last + (FAST if self.first else SLOW)) - now
                if wait > 0:
                    self.cv.wait(min(wait, 5))
                    continue
                item = (self.first or self.rest)[0]
            key, la, lo = item
            try:
                addr = self.db.addr(key)
                if not addr:
                    addr = self.ask(key, la, lo)
                    fresh += 1
                self.why = ""
            except Unknown:
                addr = ""
                self.db.set("noaddr", [*(self.db.get("noaddr") or []), key])
            except Exception as e:                       # bez internetu za minutu, při odmítnutí za hodinu
                busy = isinstance(e, cloud.CloudError) and e.code
                self.until = time.monotonic() + (3600 if busy else 60)
                self.why = "OpenStreetMap teď dotazy nepřijímá, zkusím to za hodinu." if busy else "Čekám na připojení k internetu."
                continue
            with self.cv:
                self.first = [x for x in self.first if x[0] != key]
                self.rest = [x for x in self.rest if x[0] != key]
                if addr:
                    self.new.append([key, la, lo, addr])
            if fresh >= BATCH:
                fresh = 0
                self.saved()
