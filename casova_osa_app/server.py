"""Místní server pro okno aplikace. Poslouchá jen na 127.0.0.1 a každý požadavek na data musí mít klíč tohoto spuštění."""
import hashlib
import http.server
import json
import mimetypes
import os
import secrets
import tempfile
import threading
import time
import traceback
import urllib.parse
from pathlib import Path

from . import cloud, config, demo, geo, photos
from .db import DB
from .names import Names

WEB = Path(__file__).parent / "web"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]     # druhý, když je první přetížený
WIKI = "https://cs.wikipedia.org/w/api.php"
THUMBS = config.CACHE / "nahledy"
THUMBS.mkdir(exist_ok=True)


class Core:
    """Vše, co umí aplikace mimo okno. Dlouhé práce běží ve vlákně, okno si čte jejich stav."""

    def __init__(self, open_url=lambda u: None, pick=lambda kind, name="": None, thumb=None):
        self.db, self.svc = DB(), cloud.services()
        self.open_url, self.pick, self.local_thumb = open_url, pick, thumb
        self.key = secrets.token_urlsafe(24)
        self.job, self.cancel, self.lock = {"id": 0, "on": False}, threading.Event(), threading.Lock()
        self.timer = None
        self.names = Names(self.db, self.autosync)

    # -- úlohy na pozadí
    def start(self, kind, fn, quiet=False):
        with self.lock:
            if self.job["on"]:
                if quiet:
                    return None
                raise cloud.CloudError("Ještě běží předchozí úloha.")
            self.cancel.clear()
            self.job = j = {"id": self.job["id"] + 1, "on": True, "kind": kind, "quiet": quiet, "f": 0}

        def run():
            try:
                j["msg"] = fn(j) or ""
                j["ok"] = True
            except (cloud.CloudError, geo.FormatError) as e:
                j["error"] = str(e)
            except MemoryError:
                j["error"] = "Na tak velký soubor nestačí paměť."
            except Exception as e:
                traceback.print_exc()
                j["error"] = f"Neočekávaná chyba: {e}"
            j["on"] = False
            if j.get("ok") and kind in ("import", "scan"):
                self.autosync()
        threading.Thread(target=run, daemon=True).start()
        return j["id"]

    def autosync(self, delay=4):
        """Po změně se databáze sama uloží do vybraného cloudu."""
        sid = config.load().get("autosync")
        if sid not in self.svc or not self.svc[sid].logged() or self.db.get("demo"):
            return
        if self.timer:
            self.timer.cancel()

        def go():
            if self.start("sync", lambda j: self.sync(sid), quiet=True) is None:
                self.autosync(15)
        self.timer = threading.Timer(delay, go)
        self.timer.daemon = True
        self.timer.start()

    def import_files(self, files, j):
        if self.db.get("demo"):
            self.db.wipe()
        n, bad = 0, []
        for i, f in enumerate(files):
            j["name"] = os.path.basename(f)

            def pr(x, lo=0, hi=.6, i=i):
                j["f"] = (i + lo + (hi - lo) * x) / len(files)
            try:
                with open(f, "rb") as h:
                    sql = h.read(15) == b"SQLite format 3"
                if sql:
                    n += self.db.merge_file(f)
                    self.db.touch()
                else:
                    n += self.db.add_days(geo.parse(f, pr), lambda v: pr(v, .6, 1))
            except (geo.FormatError, OSError) as e:
                bad.append(f"{os.path.basename(f)}: {e if isinstance(e, geo.FormatError) else 'soubor nejde otevřít'}")
        if bad and len(bad) == len(files):
            raise geo.FormatError(bad[0])
        msg = f"Načteno, nových nebo změněných dnů: {n}." if n else "Všechno už v databázi bylo."
        return msg + (f" Přeskočeno souborů: {len(bad)} ({bad[0]})" if bad else "")

    def scan(self, src, path, j):
        config.update(folders={**config.load()["folders"], src: path})      # hned, aby šlo přerušené procházení dokončit přes Aktualizovat
        def early(found):
            """Fotky se ukážou hned, čas a poloha ze souborů se doplní potom."""
            if found and not self.db.photo_counts().get(src):
                if self.db.get("demo"):
                    self.db.wipe()
                self.db.set_photos(src, found)
                j["part"] = 1
        items, sk = photos.scan_local(path, j, self.cancel) if src == "local" else photos.scan_cloud(self.svc[src], path, j, self.cancel, early)
        if self.db.get("demo"):
            self.db.wipe()
        self.db.set_photos(src, items)
        g = sum(p["la"] is not None for p in items)
        return f"Fotek a videí: {len(items)}, z toho s polohou: {g}." + (f" Přeskočeno bez data nebo snímků obrazovky: {sk}." if sk else "") + (f" Nepodařilo se přečíst: {j['bad']}, zkuste Aktualizovat." if j.get("bad") else "")

    def sync(self, sid):
        """Stáhne databázi z cloudu, pokud ji mezitím změnil jiný počítač, sloučí ji a nahraje zpátky."""
        if self.db.get("demo"):
            raise cloud.CloudError("Ukázková data se do cloudu neukládají.")
        s, folder = self.svc[sid], config.db_dir(sid)
        path, n = f"{folder}/{config.CLOUD_FILE}".strip("/"), 0
        fd, tmp = tempfile.mkstemp(suffix=".db", dir=config.DATA)
        os.close(fd)
        tmp = Path(tmp)
        try:
            rev = s.stat(path)
            if not rev and not self.db.sums():
                raise cloud.CloudError("V této složce databáze není a v aplikaci zatím nejsou žádná data.")
            need = not rev or self.db.get("dirty", 0) > (self.db.get("synced-" + sid) or 0)
            fresh = bool(rev) and rev != self.db.get("rev-" + sid)
            if fresh:
                tmp.write_bytes(s.download(path))
                n = self.db.merge_file(tmp)
                if n or self.db.pics:
                    self.db.touch()             # ostatní připojené cloudy tyhle dny ještě nemají
            start = time.time()
            if need:
                tmp.unlink()
                self.db.snapshot(tmp)
                rev = s.upload(folder, config.CLOUD_FILE, tmp.read_bytes())
            self.db.set("synced-" + sid, start)
            self.db.set("rev-" + sid, rev)
            self.db.set("last-" + sid, time.time())
        finally:
            tmp.unlink(missing_ok=True)
        return f"Databáze je synchronizovaná, cloud: {s.title}." + (f" Z cloudu přibylo nebo se změnilo dnů: {n}." if n else "") + (" Seznam fotek je aktualizovaný." if fresh and self.db.pics else "") + (f" Názvů míst přibylo: {self.db.addrs}." if fresh and self.db.addrs else "")

    # -- fotky
    def image(self, pid, big):
        p = self.db.photo(pid)
        if not p:
            return None
        if p["src"] == "demo":
            return demo.picture(pid)
        f = THUMBS / (hashlib.sha256(f"{pid}|{p['ref'].get('hash', '')}|{big}".encode()).hexdigest() + ".jpg")
        if f.exists():
            return f.read_bytes()
        if p["src"] == "local":
            b = self.local_thumb and self.local_thumb(p["ref"]["path"], 1600 if big else 400)
        else:
            s = self.svc[p["src"]]
            if not s.logged():
                raise cloud.CloudError(f"Tahle fotka je uložená v cloudu {s.title}, který tu není připojený. Připojte ho v části Cloud.", 401)
            try:
                b = s.thumb(p["ref"], big)
            except cloud.CloudError as e:
                if e.code == 401 or p["video"]:
                    raise
                b = self.shrink(s.original(p["ref"]), big)       # cloud náhled nemá: zmenšit originál
        if b:
            t = f.with_suffix("." + secrets.token_hex(4))
            t.write_bytes(b)
            t.replace(f)
        return b

    def shrink(self, data, big):
        fd, tmp = tempfile.mkstemp(dir=config.CACHE)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            b = self.local_thumb and self.local_thumb(tmp, 1600 if big else 400)
        finally:
            os.unlink(tmp)
        if not b:
            raise cloud.CloudError("Formát téhle fotky neumí aplikace zobrazit.", 404)
        return b

    # -- volání z okna
    def call(self, name, a):
        fn = getattr(self, "do_" + name, None)
        if not fn:
            raise KeyError(name)
        return fn(a)

    def do_state(self, a):
        s = config.load()
        s["local"] = {"key": "local", "title": "Tento počítač", "sub": "fotky ze složky na disku"}
        s.update(version=config.VERSION, demo=bool(self.db.get("demo")), counts=self.db.photo_counts(),
                 cloud={k: {"title": v.title, "on": v.logged(), "user": v.acc.get("user", ""), "last": self.db.get("last-" + k), "photos": v.has_photos, "dir": config.db_dir(k)} for k, v in self.svc.items()})
        return s

    def do_photoerror(self, a):
        """Proč se fotka neukázala."""
        try:
            return "" if self.image(a["id"], bool(a.get("big"))) else "Náhled není k dispozici."
        except (cloud.CloudError, OSError) as e:
            return str(e)

    def do_job(self, a):
        return self.job

    def do_cancel(self, a):
        self.cancel.set()

    def do_days(self, a):
        return {"days": [[d, json.loads(s)] for d, s in self.db.sums()], "names": self.db.names(), "photos": self.db.photos()}

    def do_day(self, a):
        d = int(a["d"])
        rec = self.db.day(d) or {"segs": [], "pts": []}
        return {"segs": rec["segs"], "track": geo.track(d, rec)}

    def do_year(self, a):
        """Zředěné trasy všech dnů: [[den, [[doprava, [čas, la, lo]…]…]]…]."""
        return [[d, [[t["m"], *geo.thin(t["pts"])] for t in geo.track(d, rec) if t["k"] == "a"]] for d, rec in self.db.between(int(a["from"]), int(a["to"]))]

    def do_wiki(self, a):
        """Zajímavost o okolí místa z české Wikipedie. Každé místo se zjišťuje jen jednou."""
        if not config.load()["wiki"] or self.db.get("demo"):
            return None
        key, have = str(a["key"]), self.db.get("wiki") or {}
        if key not in have:
            q = urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2, "generator": "geosearch", "ggsradius": 1500, "ggslimit": 6,
                                        "ggscoord": f"{float(a['la']):.3f}|{float(a['lo']):.3f}", "prop": "extracts", "exintro": 1, "explaintext": 1, "exchars": 320, "exlimit": 6})
            try:
                j = json.loads(cloud.request(WIKI + "?" + q, limit=500000, timeout=15)[0])
            except (cloud.CloudError, ValueError):
                return None
            best = max(((j.get("query") or {}).get("pages") or []), key=lambda p: len(p.get("extract") or ""), default={})
            have[key] = {"id": best["pageid"], "title": best["title"], "text": best["extract"].strip()} if len(best.get("extract") or "") > 80 else None
            self.db.set("wiki", have)
        return have[key]

    def do_fix(self, a):
        """Oprava úseku: jiná doprava (m), jiné místo (nm, pid, la, lo, sub), x = nebyl jsem tam, n = nevím, neptat se."""
        f = {"k": "a" if a["k"] == "a" else "v", "s": int(a["s"]), "e": int(a["e"]), "w": round(time.time(), 3)}
        f.update({k: a[k] for k in ("m", "nm", "pid", "la", "lo", "sub", "x", "n") if a.get(k)})
        self.db.fix(f)
        self.autosync(20)

    def do_near(self, a):
        """Podniky a místa v okolí z OpenStreetMap, když se uživatel rozhoduje, kde byl."""
        la, lo = float(a["la"]), float(a["lo"])
        q = (f'[out:json][timeout:15];nwr(around:100,{la:.5f},{lo:.5f})["name"][~"^(shop|amenity|leisure|tourism|office|craft|healthcare|historic|railway)$"~"."];out center tags 80;')
        for i, url in enumerate(OVERPASS):
            try:
                j = json.loads(cloud.request(url + "?" + urllib.parse.urlencode({"data": q}), limit=3000000, timeout=12)[0])
                break
            except (cloud.CloudError, ValueError) as e:
                if i == len(OVERPASS) - 1:
                    raise cloud.CloudError("Podniky v okolí se teď nepodařilo zjistit.") from e
        out = []
        for e in j.get("elements") or []:
            t, c = e.get("tags") or {}, e if "lat" in e else e.get("center") or {}
            kind = next((t[k] for k in ("shop", "amenity", "leisure", "tourism", "office", "craft", "healthcare", "historic", "railway") if t.get(k)), "")
            if not c or kind in ("parking", "bench", "recycling", "parking_entrance", "bicycle_parking", "vending_machine", "waste_basket", "atm", "charging_station", "memorial"):
                continue
            out.append({"pid": f"osm:{e['type']}/{e['id']}", "nm": t["name"], "la": c["lat"], "lo": c["lon"], "t": kind, "km": round(geo.dist(la, lo, c["lat"], c["lon"]), 4)})
        return sorted(out, key=lambda x: x["km"])[:40]

    def do_name(self, a):
        self.db.name(str(a["key"]), float(a["la"]), float(a["lo"]), a.get("name"), a.get("addr"))
        self.autosync(20)

    def do_address(self, a):
        """Adresa jednoho místa na kliknutí."""
        return {"addr": self.names.ask(str(a["key"]), float(a["la"]), float(a["lo"]))}

    def do_addrq(self, a):
        """Místa bez názvu: all = všechna podle důležitosti, first = ta, na která se uživatel právě dívá."""
        self.names.queue(a.get("first"), a.get("all"))

    def do_addrs(self, a):
        return self.names.state(int(a.get("n", 0)))

    def do_import(self, a):
        files = self.pick("files")
        return {"job": self.start("import", lambda j: self.import_files(files, j))} if files else None

    def do_demo(self, a):
        if self.db.sums():
            raise cloud.CloudError("Ukázka jde zapnout jen v prázdné aplikaci.")
        demo.fill(self.db)

    def do_wipe(self, a):
        config.update(autosync="")
        self.names.queue([], [])
        self.db.wipe()
        for f in THUMBS.iterdir():
            f.unlink(missing_ok=True)

    def do_login(self, a):
        s = self.svc[a["src"]]

        def go(j):
            if a["src"] == "dav":
                s.login(a.get("url", ""), a.get("user", ""), a.get("password", ""))
            else:
                s.login(self.open_url, self.cancel)
            if not config.load()["autosync"]:               # první připojený cloud je výchozí, dokud si uživatel nevybere jiný
                config.update(autosync=a["src"])
                self.autosync(5)
            return f"{s.title} je připojený."
        return {"job": self.start("login", go)}

    def do_logout(self, a):
        self.svc[a["src"]].logout()
        if config.load()["autosync"] == a["src"]:
            config.update(autosync="")

    def do_folders(self, a):
        """Podsložky; s db=True i to, jestli ve složce už databáze leží."""
        s, path = self.svc[a["src"]], a.get("path", "").strip("/")
        return {"dirs": s.folders(path), "db": bool(a.get("db") and s.stat(f"{path}/{config.CLOUD_FILE}".strip("/")))}

    def do_mkdir(self, a):
        name = a["name"].strip().strip(".")
        if not name or any(c in name for c in '"*:<>?/\\|'):
            raise cloud.CloudError("Název složky je prázdný nebo obsahuje nepovolené znaky.")
        path = f"{a.get('path', '').strip('/')}/{name}".strip("/")
        self.svc[a["src"]].mkdir(path)
        return path

    def do_scan(self, a):
        src = a["src"]
        path = a.get("path") or (self.pick("folder") if src == "local" else "")
        if src == "local" and not path:
            return None
        return {"job": self.start("scan", lambda j: self.scan(src, path, j))}

    def do_unscan(self, a):
        self.db.set_photos(a["src"], [])
        config.update(folders={k: v for k, v in config.load()["folders"].items() if k != a["src"]})

    def do_sync(self, a):
        return {"job": self.start("sync", lambda j: self.sync(a["src"]))}

    def do_set(self, a):
        config.update(**{k: a[k] for k in ("theme", "autosync", "names", "wiki") if k in a})
        if a.get("autosync"):
            self.autosync(2)

    def do_dbdir(self, a):
        """Jiná složka pro databázi: na nové místo se uloží celá, soubor na starém místě zůstane."""
        k = a["src"]
        config.update(dirs={**config.load()["dirs"], k: a["path"].strip("/")})
        self.db.set("rev-" + k, None)
        self.db.set("synced-" + k, 0)
        self.db.set("last-" + k, None)
    def do_open(self, a):
        """Odkaz ven: jen originál fotky v cloudu, soubor na disku nebo stránky projektu."""
        p = self.db.photo(a["photo"]) if a.get("photo") else None
        if p:
            u = p["ref"].get("web") or {"local": Path(p["ref"].get("path", "/")).absolute().as_uri(), "pc": "https://my.pcloud.com/"}.get(p["src"], "")
        else:
            u = {"osm": "https://www.openstreetmap.org/copyright", "repo": config.REPO, "wiki": f"https://cs.wikipedia.org/?curid={int(a.get('id') or 0)}"}.get(a.get("to"), "")
        if u.startswith(("https://", "file:")):
            self.open_url(u)

    def do_export(self, a):
        if a.get("d") is not None:
            d = int(a["d"])
            rec, names = self.db.day(d), {n["key"]: n["name"] for n in self.db.names()}
            if not rec:
                raise cloud.CloudError("Pro tento den není žádná trasa.")
            f = self.pick("save", f"casova-osa-{geo.day_iso(d)}.gpx")
            if f:
                Path(f).write_text(geo.to_gpx(d, rec, lambda g: names.get(g.get("pid")) or g.get("nm") or "Místo"), encoding="utf-8")
        else:
            f = self.pick("save", f"casovaosa-zaloha-{time.strftime('%Y-%m-%d')}.db")
            if f:
                Path(f).unlink(missing_ok=True)
                self.db.snapshot(f)
        return {"saved": os.path.basename(f)} if f else None


CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
       "img-src 'self' data: https://tile.openstreetmap.org; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def serve(core, port=0):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def out(self, code, body=b"", ctype="application/json", cache="no-store"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "origin")       # OpenStreetMap vyžaduje Referer
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, key):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}" and secrets.compare_digest(key.encode(), core.key.encode())

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            if u.path == "/photo":
                if not self.allowed(q.get("k", "")):
                    return self.out(403)
                try:
                    b = core.image(q.get("id", ""), q.get("s") == "l")
                except (cloud.CloudError, OSError):
                    b = None
                if not b:
                    return self.out(404)
                t = "image/svg+xml" if b[:4] == b"<svg" else "image/png" if b[:4] == b"\x89PNG" else "image/webp" if b[8:12] == b"WEBP" else "image/jpeg"
                return self.out(200, b, t, "private, max-age=86400")
            f = (WEB / (u.path.lstrip("/") or "index.html")).resolve()
            if not f.is_relative_to(WEB.resolve()) or not f.is_file():
                return self.out(404)
            t = "text/javascript" if f.suffix == ".js" else mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            return self.out(200, f.read_bytes(), t + ("; charset=utf-8" if t.startswith("text/") else ""))

        def do_POST(self):
            body = self.rfile.read(min(1_000_000, int(self.headers.get("Content-Length") or 0)))
            if not self.path.startswith("/api/") or not self.allowed(self.headers.get("X-Key") or ""):
                return self.out(403)
            try:
                r = {"ok": core.call(self.path[5:], json.loads(body or b"{}"))}
            except (cloud.CloudError, geo.FormatError) as e:
                r = {"error": str(e), "code": getattr(e, "code", 0)}
            except Exception as e:
                traceback.print_exc()
                r = {"error": f"Neočekávaná chyba: {e}"}
            return self.out(200, json.dumps(r, ensure_ascii=False).encode())

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
