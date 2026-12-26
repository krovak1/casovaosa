"""Testy bez okna a bez internetu: python3 tests/test_vse.py"""
import json
import os
import struct
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["CASOVA_OSA_HOME"] = str(TMP / "a")
os.environ["TZ"] = "Europe/Prague"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import time  # noqa: E402

if hasattr(time, "tzset"):
    time.tzset()
from casova_osa_app import cloud, config, geo, photos, server  # noqa: E402
from casova_osa_app.db import DB  # noqa: E402

PRAGUE = geo.local_off(1715500000) == 7200       # na Windows závisí na nastavení počítače


def put(name, x):
    p = TMP / name
    p.write_bytes(x if isinstance(x, bytes) else json.dumps(x).encode())
    return str(p)


D = 19855          # 12. 5. 2024
android = {"semanticSegments": [
    {"startTime": "2024-05-12T08:00:00.000+02:00", "endTime": "2024-05-12T10:00:00.000+02:00", "startTimeTimezoneUtcOffsetMinutes": 120,
     "visit": {"hierarchyLevel": 0, "topCandidate": {"placeId": "A", "semanticType": "INFERRED_HOME", "placeLocation": {"latLng": "49.2000°, 16.6000°"}}}},
    {"startTime": "2024-05-12T08:30:00.000+02:00", "endTime": "2024-05-12T09:00:00.000+02:00", "visit": {"hierarchyLevel": 1, "topCandidate": {"placeId": "X", "placeLocation": {"latLng": "49.2°, 16.6°"}}}},
    {"startTime": "2024-05-12T10:00:00.000+02:00", "endTime": "2024-05-12T12:00:00.000+02:00", "timelinePath": [
        {"point": "49.2000°, 16.6010°", "time": "2024-05-12T10:01:00.000+02:00"}, {"point": "49.1500°, 16.6500°", "time": "2024-05-12T10:30:00.000+02:00"}]},
    {"startTime": "2024-05-12T10:00:00.000+02:00", "endTime": "2024-05-12T11:00:00.000+02:00",
     "activity": {"start": {"latLng": "49.2000°, 16.6000°"}, "end": {"latLng": "49.1000°, 16.7000°"}, "distanceMeters": 15000, "topCandidate": {"type": "IN_PASSENGER_VEHICLE"}}},
    {"startTime": "2024-05-12T23:00:00.000+02:00", "endTime": "2024-05-13T07:00:00.000+02:00", "visit": {"topCandidate": {"placeId": "A", "placeLocation": {"latLng": "49.2°, 16.6°"}}}}],
    "rawSignals": [{"position": {"LatLng": "49.1200°, 16.6800°", "accuracyMeters": 12, "timestamp": "2024-05-12T10:45:00.000+02:00"}}, {"wifiScan": {}}]}
ios = [{"startTime": "2024-05-12T08:00:00.000+02:00", "endTime": "2024-05-12T10:00:00.000+02:00", "visit": {"hierarchyLevel": "0", "topCandidate": {"placeID": "A", "semanticType": "Home", "placeLocation": "geo:49.200000,16.600000"}}},
       {"startTime": "2024-05-12T10:00:00.000+02:00", "endTime": "2024-05-12T11:00:00.000+02:00", "activity": {"start": "geo:49.2,16.6", "end": "geo:49.1,16.7", "distanceMeters": "15000", "topCandidate": {"type": "in passenger vehicle"}}},
       {"startTime": "2024-05-12T10:00:00.000+02:00", "endTime": "2024-05-12T12:00:00.000+02:00", "timelinePath": [{"point": "geo:49.150000,16.650000", "durationMinutesOffsetFromStartTime": "30"}]}]
old = {"timelineObjects": [
    {"placeVisit": {"location": {"latitudeE7": 492000000, "longitudeE7": 166000000, "placeId": "A", "name": "Můj dům", "address": "Ulice 1\nBrno", "semanticType": "TYPE_HOME"}, "duration": {"startTimestamp": "2024-05-12T06:00:00Z", "endTimestamp": "2024-05-12T08:00:00Z"}}},
    {"activitySegment": {"startLocation": {"latitudeE7": 492000000, "longitudeE7": 166000000}, "endLocation": {"latitudeE7": 491000000, "longitudeE7": 167000000}, "duration": {"startTimestampMs": "1715500800000", "endTimestampMs": "1715504400000"}, "distance": 14000, "activityType": "IN_TRAIN", "waypointPath": {"waypoints": [{"latE7": 491500000, "lngE7": 166500000}]}}}]}
recs = {"locations": [{"timestampMs": str(1715500800000 + i * 60000), "latitudeE7": 492000000 + (max(0, i - 30)) * 100000, "longitudeE7": 166000000, "accuracy": 15} for i in range(60)]}


def test_formaty():
    a = geo.parse(put("android.json", android))
    assert set(a) == {D, D + 1}, a.keys()
    s = a[D]["segs"]
    assert [g["k"] for g in s] == ["v", "a", "v"], s
    assert s[0]["s"] == D * 86400 + 8 * 3600 and s[0]["ty"] == "HOME" and s[1]["m"] == "car" and s[1]["km"] == 15.0
    assert len(a[D]["pts"]) == 3
    assert geo.summary(D, a[D])["km"] == 15.0 and geo.summary(D + 1, a[D + 1])["v"][0]["s"] == (D + 1) * 86400
    i = geo.parse(put("ios.json", ios))[D]
    assert i["segs"][0]["pid"] == "A" and i["segs"][1]["m"] == "car" and i["pts"][0][0] == D * 86400 + 10 * 3600 + 1800
    if PRAGUE:
        o = geo.parse(put("old.json", old))[D]
        assert o["segs"][0]["nm"] == "Můj dům" and o["segs"][0]["s"] == s[0]["s"] and o["segs"][1]["m"] == "train" and len(o["pts"]) == 1
        m = geo.merge(o, a[D])
        assert len(m["segs"]) == 3 and m["segs"][0]["nm"] == "Můj dům" and m["segs"][1]["m"] == "car", m
        assert geo.merge(m, json.loads(json.dumps(a[D]))) == m, "opakovaný import nesmí nic změnit"
    r = geo.merge(None, geo.parse(put("Records.json", recs))[D])
    assert [g["k"] for g in r["segs"]] == ["v", "a"] and r["segs"][0]["g"] == 1, r["segs"]
    # cizina: čas v Tokiu zůstane místní i pro body bez správné zóny
    jp = {"semanticSegments": [{"startTime": "2024-05-12T03:00:00+02:00", "endTime": "2024-05-12T05:00:00+02:00", "startTimeTimezoneUtcOffsetMinutes": 540, "visit": {"topCandidate": {"placeId": "T", "placeLocation": {"latLng": "35.6°, 139.7°"}}}},
                               {"startTime": "2024-05-12T03:00:00+02:00", "endTime": "2024-05-12T05:00:00+02:00", "timelinePath": [{"point": "35.6°, 139.7°", "time": "2024-05-12T03:10:00+02:00"}]}]}
    j = geo.parse(put("jp.json", jp))[D]
    assert j["segs"][0]["s"] == D * 86400 + 36000 and j["pts"][0][0] == D * 86400 + 36600, j
    g = b'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>' + b"".join(b'<trkpt lat="%.4f" lon="16.6"><time>2024-05-12T%02d:%02d:00Z</time></trkpt>' % (49 + k * .002, 8 + k // 60, k % 60) for k in range(90)) + b"</trkseg></trk></gpx>"
    x = geo.merge(None, geo.parse(put("t.gpx", g))[D])
    assert x["segs"][0]["k"] == "a" and 18 < x["segs"][0]["km"] < 21
    for bad in (b"{", b"[]", b'{"a":1}', b"\xff\xfe\x00", b"<gpx>", b'<!DOCTYPE a><gpx/>'):
        try:
            geo.parse(put("bad", bad))
            raise AssertionError(bad)
        except geo.FormatError:
            pass


def test_trasa():
    rec = geo.merge(None, geo.parse(put("android.json", android))[D])
    t = geo.track(D, rec)
    assert [x["k"] for x in t] == ["v", "a", "v"] and len(t[1]["pts"]) == 5, t
    ts = [p[0] for x in t for p in x["pts"]]
    assert ts == sorted(ts) and ts[-1] == (D + 1) * 86400
    out = geo.to_gpx(D, rec, lambda g: "A & B")
    assert "A &amp; B" in out and out.count("<trkpt") == 9


def jpeg(en="<", pad=0):
    """Nejmenší JPEG s časem a GPS v EXIF."""
    def ent(tag, typ, n, v):
        return struct.pack(en + "HHI", tag, typ, n) + (v if isinstance(v, bytes) else struct.pack(en + "I", v)).ljust(4, b"\0")
    rat = lambda *v: b"".join(struct.pack(en + "II", int(x * 1000), 1000) for x in v)  # noqa: E731
    H = lambda n: struct.pack(en + "H", n)  # noqa: E731
    o0, oe = 8, 8 + 2 + 24 + 4
    og = oe + 2 + 12 + 4
    data = og + 2 + 48 + 4 + pad      # pad: rozsáhlé poznámky výrobce před údaji
    t = (b"II*\0" if en == "<" else b"MM\0*") + struct.pack(en + "I", o0) + H(2) + ent(0x8769, 4, 1, oe) + ent(0x8825, 4, 1, og) + b"\0" * 4
    t += H(1) + ent(0x9003, 2, 20, data) + b"\0" * 4
    t += H(4) + ent(1, 2, 2, b"N\0") + ent(2, 5, 3, data + 20) + ent(3, 2, 2, b"W\0") + ent(4, 5, 3, data + 44) + b"\0" * 4 + b"\0" * pad
    t += b"2024:05:12 14:30:00\0" + rat(49, 12, 0) + rat(16, 36, 0)
    return b"\xff\xd8\xff\xe1" + struct.pack(">H", len(t) + 8) + b"Exif\0\0" + t + b"\xff\xd9"


W = D * 86400 + 14 * 3600 + 1800


def test_fotky():
    for en in "<>":
        assert photos.exif(jpeg(en)) == (W, 49.2, -16.6), photos.exif(jpeg(en))
    assert photos.exif(b"\xff\xd8 nic") == (None, None, None) and photos.exif(b"Exif\0\0II*\0\xff\xff\xff\xff") == (None, None, None)
    assert photos.from_name("IMG_20240512_143000.jpg") == W == photos.from_name("2024-05-12 14.30.00.jpg") == photos.from_name("20240512_143000(1).heic")
    assert photos.from_name("IMG-20240512-WA0001.jpg") is None and photos.from_name("DSC01234.JPG") is None
    if PRAGUE:
        assert photos.from_name("PXL_20240512_123000123.jpg") == W
    base = {"video": False, "la": None, "lo": None}
    # OneDrive vydává místní čas za UTC -> pozná se to podle názvů
    o, _ = photos.finish([{**base, "name": f"IMG_20240512_14300{i}.jpg", "taken": f"2024-05-12T14:30:0{i}Z"} for i in range(3)] + [{**base, "name": "DSC1.JPG", "taken": "2024-05-12T14:30:00Z"}])
    assert o[3]["w"] == W
    if PRAGUE:
        o, sk = photos.finish([{**base, "name": "DSC1.JPG", "taken": "2024-05-12T12:30:00Z"}, {**base, "name": "Screenshot_20240512-143000.png"}, {**base, "name": "x.jpg"}])
        assert o[0]["w"] == W and sk == 2


class Fake(BaseHTTPRequestHandler):
    """Napodobenina OneDrivu a pCloudu nad společným slovníkem souborů."""
    files, dirs, ver, parts, hits = {}, {""}, [0], b"", []

    def log_message(self, *a):
        pass

    def js(self, x, code=200):
        b = json.dumps(x).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def raw(self, b, t="application/octet-stream"):
        self.send_response(200)
        self.send_header("Content-Type", t)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def save(self, p, b):
        Fake.ver[0] += 1
        self.files[p] = (b, f"v{Fake.ver[0]}")

    def handle_all(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        u = urllib.parse.urlsplit(self.path)
        p, host = urllib.parse.unquote(u.path), f"http://127.0.0.1:{self.server.server_port}"
        q = dict(urllib.parse.parse_qsl(u.query))
        self.hits.append((self.command, p))
        if p.startswith("/dav"):
            return self.dav(p[4:].strip("/"), body)
        if p == "/dl/stara":
            return self.js({"error": {"code": "unauthenticated"}}, 401)
        if p.startswith("/dl/"):
            assert "Authorization" not in self.headers, "token nesmí odejít na adresu souboru"
            b = self.files[p[4:]][0]
            r = self.headers.get("Range")
            return self.raw(b[:int(r.split("-")[1]) + 1] if r else b)
        if p == "/up":
            Fake.parts += body
            tot = int(self.headers["Content-Range"].split("/")[1])
            if len(Fake.parts) == tot:
                self.save(q["p"], Fake.parts)
                Fake.parts = b""
            return self.js({}, 202)
        if p.startswith("/graph/"):
            assert self.headers["Authorization"] == "Bearer tok"
            p = p[6:]
            if p == "/me/drive/items/F/children":
                if q.get("page"):
                    return self.js({"value": [{"id": "p2", "name": "IMG_20240512_150000.jpg", "file": {"mimeType": "image/jpeg"}, "photo": {}}, {"id": "t", "name": "a.txt", "file": {"mimeType": "text/plain"}}]})
                return self.js({"value": [{"id": "p1", "name": "DSC1.jpg", "file": {"mimeType": "image/jpeg"}, "photo": {}, "location": {"altitude": 0, "latitude": 0, "longitude": 0}, "webUrl": "https://onedrive.live.com/x", "@microsoft.graph.downloadUrl": host + "/dl/stara"},
                                          {"id": "p3", "name": "DSC3.jpg", "file": {"mimeType": "image/jpeg"}, "photo": {"takenDateTime": "2024-05-12T12:30:00Z"}, "location": {"latitude": 49.15, "longitude": 16.65}}],
                                "@odata.nextLink": f"{host}/graph/me/drive/items/F/children?page=2"})
            if p in ("/me/drive/items/p1", "/me/drive/items/p2"):
                return self.js({"id": p[-2:], "@microsoft.graph.downloadUrl": f"{host}/dl/{'odfoto' if p[-1] == '1' else 'bezexif'}"})
            if "/items/p2/thumbnails" in p:
                return self.js({"value": []})
            if "/thumbnails" in p:
                return self.js({"value": [{"c400x400": {"url": host + "/dl/thumb"}}]})
            assert p.startswith("/me/drive/root"), p
            path, _, op = p[len("/me/drive/root"):].lstrip(":").partition(":")
            path = path.strip("/")
            if not op and path == "children":
                path, op = "", "/children"
            if op == "/children" and self.command == "POST":
                self.dirs.add((path + "/" + json.loads(body)["name"]).strip("/"))
                return self.js({"id": "n"}, 201)
            if op == "/children":
                return self.js({"value": [{"name": d.split("/")[-1], "folder": {}} for d in self.dirs if d and d.rpartition("/")[0] == path]})
            if op == "/content":
                self.save(path, body)
                return self.js({}, 201)
            if op == "/createUploadSession":
                return self.js({"uploadUrl": f"{host}/up?p={urllib.parse.quote(path)}"})
            if path in self.files:
                return self.js({"id": "f", "cTag": self.files[path][1], "@microsoft.graph.downloadUrl": f"{host}/dl/{urllib.parse.quote(path)}"})
            return self.js({"id": "F"}) if path in self.dirs else self.js({"error": {"message": "itemNotFound"}}, 404)
        m = p.strip("/")
        a = {**q, **(dict(urllib.parse.parse_qsl(body.decode())) if m != "uploadfile" else {})}
        assert a["access_token"] == "pt"
        if m == "createfolderifnotexists":
            self.dirs.add(a["path"].strip("/"))
            return self.js({"result": 0, "metadata": {"folderid": sorted(self.dirs).index(a["path"].strip("/"))}})
        if m == "uploadfile":
            b = body.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            self.save(sorted(self.dirs)[int(a["folderid"])] + "/" + a["filename"], b)
            return self.js({"result": 0})
        if m == "stat":
            f = a["path"].strip("/")
            return self.js({"result": 0, "metadata": {"fileid": f, "hash": 2 ** 64 - 1 - int(self.files[f][1].strip("v"))}} if f in self.files else {"result": 2055, "error": "not found"})
        if m == "getfilelink":
            return self.js({"result": 0, "hosts": [host[7:]], "path": "/dl/" + urllib.parse.quote(a["fileid"])})
        if m == "getthumb":
            x, y = map(int, a["size"].split("x"))
            if not (16 <= x <= 2048 and 16 <= y <= 1024 and (x % 4 == 0 or x % 5 == 0) and (y % 4 == 0 or y % 5 == 0)):
                return self.js({"result": 1015, "error": "Invalid thumb size"})
            return self.raw(b"\xff\xd8\xffpc", "image/jpeg")
        if m == "listfolder":
            return self.js({"result": 0, "metadata": {"contents": [{"isfolder": True, "name": "2024", "contents": [{"fileid": "foto", "name": "DSC2.jpg", "hash": 18446744073709551557, "category": 1}]}, {"fileid": "nic", "name": "b.pdf", "category": 4}]}})
        return self.js({"result": 1, "error": m})

    def dav(self, p, body):
        import base64
        if self.headers.get("Authorization") != "Basic " + base64.b64encode("já:tajné".encode()).decode():
            return self.js({}, 401)
        if self.command == "PROPFIND":
            assert self.headers["Depth"] == "1"
            kids = [d for d in self.dirs if d and d.rpartition("/")[0] == p]
            x = "".join(f"<d:response><d:href>/dav/{urllib.parse.quote(d)}/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop></d:propstat></d:response>" for d in [p] + kids)
            return self.raw(f'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">{x}<d:response><d:href>/dav/a.txt</d:href><d:propstat><d:prop><d:resourcetype/></d:prop></d:propstat></d:response></d:multistatus>'.encode(), "application/xml")
        if self.command == "MKCOL":
            if p in self.dirs:
                return self.js({}, 405)
            assert p.rpartition("/")[0] in self.dirs, "nadřazená složka musí existovat"
            self.dirs.add(p)
            return self.js({}, 201)
        if self.command == "PUT":
            self.save(p, body)
            return self.js({}, 201)
        if p not in self.files:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        b, v = self.files[p]
        self.send_response(200)
        self.send_header("ETag", v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        return None if self.command == "HEAD" else self.wfile.write(b)

    do_GET = do_POST = do_PUT = do_HEAD = do_PROPFIND = do_MKCOL = handle_all


def wait(core, r):
    while core.job["on"]:
        time.sleep(.01)
    assert core.job["id"] == r["job"] and core.job.get("ok"), core.job
    return core.job["msg"]


def test_cloud():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    h = f"127.0.0.1:{srv.server_port}"
    cloud.GRAPH, cloud.PC_SCHEME = f"http://{h}/graph", "http"
    Fake.files.update({"thumb": (b"\xff\xd8\xffod", "1"), "foto": (jpeg() + b"\0" * 400000, "1"), "odfoto": (jpeg(pad=60000) + b"\0" * 400000, "1"), "bezexif": (b"\xff\xd8\xff\xda" + b"x" * 50000, "1")})
    Fake.dirs.add("Fotky")

    def core(db):
        c = server.Core(pick=lambda k, n="": [str(TMP / "android.json")])
        c.db = DB(TMP / db)
        c.svc["od"].acc, c.svc["od"]._acc = {"refresh": "r", "user": "m"}, ("tok", time.time() + 999)
        c.svc["dav"].acc = {"url": f"http://{h}/dav", "user": "já", "password": "tajné"}
        c.svc["pc"].acc = {"token": "pt", "host": h, "user": "m"}
        return c
    put("android.json", android)
    a, b = core("1.db"), core("2.db")
    assert "2" in wait(a, a.do_import({}))
    assert a.do_folders({"src": "od"}) == {"dirs": ["Fotky"], "db": False}
    try:
        a.svc["dav"].login(f"http://{h}/dav", "já", "spatne")
        raise AssertionError
    except cloud.CloudError as e:
        assert "jméno nebo heslo" in str(e) and a.svc["dav"].acc["password"] == "tajné", "původní účet musí zůstat"
    for u in ("http://example.com/dav", "ftp://x", "https://"):
        try:
            a.svc["dav"].login(u, "", "")
            raise AssertionError(u)
        except cloud.CloudError:
            pass
    wait(a, a.do_login({"src": "dav", "url": f"http://{h}/dav/", "user": "já", "password": "tajné"}))
    assert a.do_mkdir({"src": "dav", "path": "", "name": "Moje věci"}) == "Moje věci" and "Moje věci" in a.do_folders({"src": "dav"})["dirs"]
    assert a.do_folders({"src": "dav", "path": "Moje věci"})["dirs"] == []
    seen, orig = [], photos.read
    photos.read = lambda b: (seen.append(len(a.db.photos())), orig(b))[1]
    msg = wait(a, a.do_scan({"src": "od", "path": "Fotky"}))
    photos.read = orig
    assert seen and min(seen) == 2 and a.job["part"], ("fotky s časem mají být vidět ještě před čtením EXIF", seen)
    assert "3, z toho s polohou: 2" in msg, msg
    ph = {p[0]: p for p in a.db.photos()}
    assert ph["od:p1"][2:5] == (W, 49.2, -16.6), ph       # OneDrive údaje nedal, jsou z EXIF přes novou adresu a větší kus
    msg = wait(a, a.do_scan({"src": "pc", "path": "Foto"}))
    ph = {p[0]: p for p in a.db.photos()}
    assert "1, z toho s polohou: 1" in msg and ph["pc:foto"][2:5] == (W, 49.2, -16.6), (msg, ph)
    assert a.image("od:p1", False) == b"\xff\xd8\xffod" and a.image("pc:foto", False) == b"\xff\xd8\xffpc" == a.image("pc:foto", True) and a.image("x", False) is None
    a.local_thumb = lambda path, size: b"\xff\xd8\xffmaly" if Path(path).stat().st_size == 50004 else None
    assert a.image("od:p2", True) == b"\xff\xd8\xffmaly", "bez náhledu se zmenší originál"
    acc, a.svc["pc"].acc = a.svc["pc"].acc, {}
    for f in server.THUMBS.iterdir():
        f.unlink()
    assert "není připojený" in a.do_photoerror({"id": "pc:foto"}) and a.do_photoerror({"id": "od:p1"}) == ""
    a.svc["pc"].acc = acc
    a.do_name({"key": "A", "la": 49.2, "lo": 16.6, "name": "Doma"})
    for sid in ("od", "pc", "dav"):
        a.do_dbdir({"src": sid, "path": f"/Vlastní {sid}/data/"})
        path = f"Vlastní {sid}/data/{config.CLOUD_FILE}"
        e = core(f"0{sid}.db")
        j = e.do_sync({"src": sid})
        while e.job["on"]:
            time.sleep(.01)
        assert "databáze není" in e.job.get("error", ""), (j, e.job)
        c2 = core(f"2{sid}.db")
        wait(a, a.do_sync({"src": sid}))
        n = Fake.ver[0]
        assert Fake.files[path][0].startswith(b"SQLite format 3")
        wait(a, a.do_sync({"src": sid}))
        assert Fake.ver[0] == n, "beze změny se nesmí nahrávat"
        assert a.do_folders({"src": sid, "path": f"Vlastní {sid}/data", "db": True})["db"]
        assert "Z cloudu" in wait(c2, c2.do_sync({"src": sid}))
        assert Fake.ver[0] == n, "kdo jen stáhl, nemá co nahrávat"
        assert c2.db.day(D) == a.db.day(D) and c2.db.names()[0]["name"] == "Doma" and len(c2.db.photos()) == 4
        new = json.loads(json.dumps(android).replace("2024-05-1", "2024-06-1"))
        (TMP / "android.json").write_text(json.dumps(new))
        wait(c2, c2.do_import({}))
        wait(c2, c2.do_sync({"src": sid}))
        wait(a, a.do_sync({"src": sid}))
        assert a.db.day(D + 31) and a.db.day(D), "změny z druhého počítače"
    # nepovedené procházení: složka zůstane vybraná a dosavadní fotky taky
    keep, orig = len(a.db.photos()), a.svc["pc"].photos
    a.svc["pc"].photos = lambda *x: (_ for _ in ()).throw(cloud.CloudError("výpadek"))
    a.do_scan({"src": "pc", "path": "Obrázky"})
    while a.job["on"]:
        time.sleep(.01)
    a.svc["pc"].photos = orig
    assert a.job["error"] == "výpadek" and a.do_state({})["folders"]["pc"] == "Obrázky" and len(a.db.photos()) == keep
    # výchozí cloud: první připojený se nastaví sám, další už ne, a po změně se ukládá do vybraného
    w = core("w.db")
    w.autosync, calls = lambda d=0: calls.append(config.load()["autosync"]), []
    config.update(autosync="")
    for sid in ("dav", "pc"):
        w.svc[sid].login = lambda *x: None
        wait(w, w.do_login({"src": sid}))
    assert config.load()["autosync"] == "dav" and calls == ["dav"], calls
    w.do_set({"autosync": "pc"})
    assert calls == ["dav", "pc"]
    w.do_set({"autosync": "off"})
    wait(w, w.do_login({"src": "pc"}))
    assert config.load()["autosync"] == "off", "vypnuté se samo nezapne"
    del w.autosync
    w.autosync()
    assert w.timer is None
    config.update(autosync="")
    # velký soubor jde po částech
    big = os.urandom(12_000_000)
    b.svc["od"].upload("X/Y", "big.db", big)
    assert Fake.files["X/Y/big.db"][0] == big and {"X", "X/Y"} <= Fake.dirs
    # záloha neobsahuje cesty k fotkám na disku ani nastavení
    a.db.set_photos("local", [{"id": "local:/tajne/x.jpg", "w": W, "la": None, "lo": None, "name": "x.jpg", "ref": {"path": "/tajne/x.jpg"}}])
    a.db.snapshot(TMP / "z.db")
    assert b"tajne" not in (TMP / "z.db").read_bytes()
    srv.shutdown()


def test_nazvy():
    """Názvy míst se doplňují samy, otevřený den první, na nic se neptá dvakrát a výpadek nevadí."""
    from casova_osa_app import names
    hits, bad = [], [0]

    class N(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            la = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)["lat"][0]
            hits.append((la, time.monotonic(), self.headers["User-Agent"]))
            b = json.dumps({"error": "Unable to geocode"} if la == "3.0" else {"name": "", "address": {"road": "Ulice", "house_number": la, "city": "Brno"}}).encode()
            self.send_response(429 if bad[0] else 200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), N)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    assert (names.FAST, names.SLOW) == (1.1, 15.0), "pravidla Nominatim: nejvýš 1 za sekundu, dlouhodobě 4 za minutu"
    names.URL, names.FAST, names.SLOW = f"http://127.0.0.1:{srv.server_port}/reverse", .05, .3
    db, saved = DB(TMP / "n.db"), []
    x = names.Names(db, lambda: saved.append(1))

    def until(f):
        for _ in range(400):
            if f():
                return
            time.sleep(.02)
        raise AssertionError((hits, x.state(0)))
    config.update(names=False)
    x.queue(rest=[[str(i), i, 16] for i in range(1, 7)])
    time.sleep(.3)
    assert not hits and x.state(0)["left"] == 6 and not x.state(0)["on"], "vypnuté se neptá"
    config.update(names=True)
    x.queue(first=[["5", 5, 16]])
    until(lambda: x.state(0)["left"] == 0)
    assert [h[0] for h in hits] == ["5.0", "1.0", "2.0", "3.0", "4.0", "6.0"], hits
    assert min(b[1] - a[1] for a, b in zip(hits[1:], hits[2:])) >= .28 and "CasovaOsa" in hits[0][2]
    assert db.addr("5") == "Ulice 5.0, Brno" and [r[0] for r in x.state(4)["new"]] == ["6"] and db.get("noaddr") == ["3"]
    until(lambda: saved == [1])
    x.queue(rest=[[str(i), i, 16] for i in range(1, 7)])
    until(lambda: x.state(0)["left"] == 0)
    assert len(hits) == 6, "podruhé se neptá"
    bad[0] = 1
    x.queue(rest=[["9", 9, 16]])
    until(lambda: x.why)
    time.sleep(.5)
    assert len(hits) == 7 and "za hodinu" in x.why and x.state(0)["left"] == 1, "po odmítnutí se nesmí dotírat"
    # adresa z jednoho zařízení a vlastní název z druhého: zůstane obojí, ať se slučuje v kterémkoli pořadí
    a, b = DB(TMP / "na.db"), DB(TMP / "nb.db")
    b.name("K", 1, 2, name="Chata")
    time.sleep(.01)
    a.name("K", 1, 2, addr="Lesní 1")
    a.snapshot(TMP / "sa.db")
    b.snapshot(TMP / "sb.db")
    a.merge_file(TMP / "sb.db")
    b.merge_file(TMP / "sa.db")
    want = [{"key": "K", "la": 1, "lo": 2, "name": "Chata", "addr": "Lesní 1"}]
    assert a.names() == want == b.names() and (a.addrs, b.addrs) == (0, 1), (a.names(), b.names())
    srv.shutdown()


def test_rok_a_wiki():
    c, hits = server.Core(), []
    c.db = DB(TMP / "r.db")
    c.db.add_days(geo.parse(put("rok.json", android)))
    y = c.do_year({"from": D - 5, "to": D + 400})
    assert [d for d, _ in y] == [d for d, _ in c.db.sums()] and all(t[0] and len(t) > 2 for _, l in y for t in l) and c.do_year({"from": 0, "to": 9}) == []
    p = [[i, 49 + i * .0001, 16] for i in range(5000)]
    assert len(geo.thin(p)) < 45 and geo.thin(p)[0] == p[0] and geo.thin(p)[-1] == p[-1] and geo.thin(p[:2]) == p[:2]

    class W_(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            hits.append(q["ggscoord"][0])
            b = json.dumps({"query": {"pages": [] if q["ggscoord"][0].startswith("1") else [{"pageid": 5, "title": "Zastávka", "index": 1, "extract": "Krátké."}, {"pageid": 7, "title": "Zámek Lednice", "index": 2, "extract": "Zámek " * 30}]}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), W_)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    old, server.WIKI = server.WIKI, f"http://127.0.0.1:{srv.server_port}/w"
    a = {"key": "L", "la": 48.80212, "lo": 16.80587}
    assert c.do_wiki(a)["title"] == "Zámek Lednice" and c.do_wiki(a)["id"] == 7 and hits == ["48.802|16.806"], hits
    assert c.do_wiki({"key": "N", "la": 1, "lo": 2}) is None and c.do_wiki({"key": "N", "la": 1, "lo": 2}) is None and len(hits) == 2
    config.update(wiki=False)
    assert c.do_wiki({**a, "key": "X"}) is None and len(hits) == 2
    config.update(wiki=True)
    srv.shutdown()
    server.WIKI = old


def test_vrstvy():
    """Záznam z telefonu, export z Googlu a opravy uživatele: nic dvakrát, na pořadí nezáleží, nic se neztratí."""
    d, b = D + 40, (D + 40) * geo.DAY
    h = lambda x: b + int(x * 3600)
    v = lambda s, e, la, **k: {"k": "v", "s": h(s), "e": h(e), "la": la, "lo": 16.0, **k}
    a = lambda s, e, la, la2, m, **k: {"k": "a", "s": h(s), "e": h(e), "la": la, "lo": 16.0, "la2": la2, "lo2": 16.0, "m": m, "km": 5, **k}
    own = {"segs": [v(0, 8, 49, t=1), a(8, 8.5, 49, 49.1, "car", t=1, q=1), v(8.5, 16, 49.1, t=1, q=1), a(16, 16.5, 49.1, 49, "bus", t=1), v(16.5, 24, 49, t=1)],
           "pts": [[h(8) + i * 30, 49 + i / 600, 16.0] for i in range(1, 60)]}
    goo = {"segs": [v(0, 7.95, 49.0002, pid="H", ty="HOME"), a(7.95, 8.6, 49, 49.1, "bus"), v(8.6, 12, 49.1003, pid="W")], "pts": [[h(8.2), 49.03, 16.0]]}
    key = lambda r: [(g["k"], g["s"], g["e"], g.get("m"), g.get("nm")) for g in r["segs"]]
    one, two = geo.merge(geo.merge(None, own), goo), geo.merge(geo.merge(None, goo), own)
    assert key(one) == key(two) and one["pts"] == two["pts"], (key(one), key(two))
    assert [g["k"] for g in one["segs"]] == ["v", "a", "v", "a", "v"], key(one)
    assert all(x["e"] <= y["s"] for x, y in zip(one["segs"], one["segs"][1:])), "úseky se nesmí překrývat"
    assert one["segs"][1]["m"] == "bus" and one["segs"][2]["e"] == h(16) and one["segs"][2]["pid"] == "W" and one["segs"][3]["t"] == 1
    assert len(one["pts"]) > 50, "podrobnější trasa z telefonu zůstane"
    s = geo.summary(d, one)
    assert s["km"] == 10 and sum(x["e"] - x["s"] for x in s["v"]) + sum(m[1] for m in s["m"].values()) == geo.DAY, s
    for r in (own, goo, one, two):
        assert geo.merge(one, r) == one, "opakovaný import nic nezmění"
    # oprava přežije nový import, i když má Google jiné hranice úseků
    f1, f2 = {"k": "a", "s": h(8), "e": h(8.5), "w": 5, "m": "tram"}, {"k": "v", "s": h(8.5), "e": h(12), "w": 6, "nm": "Datart", "la": 49.1, "lo": 16.0, "sub": ["Albert"]}
    r = geo.fixed(geo.fixed(geo.merge(None, own), f1), f2)
    assert r["segs"][1]["m"] == "tram" and r["segs"][1]["u"] == 1 and "q" not in r["segs"][1] and r["segs"][2]["nm"] == "Datart"
    z = geo.merge(json.loads(json.dumps(r)), goo)
    assert z["segs"][1]["m"] == "tram" and z["segs"][2]["nm"] == "Datart" and z["segs"][2]["sub"] == ["Albert"] and "pid" not in z["segs"][2], z["segs"]
    assert geo.merge(geo.merge(None, goo), r) == z == geo.merge(z, r) == geo.merge(z, goo)
    r2 = geo.fixed(z, {**f1, "w": 9, "m": "car"})
    assert r2["segs"][1]["m"] == "car" and len(r2["fix"]) == 2 and geo.merge(r2, z) == geo.merge(z, r2) == r2, "novější odpověď platí"
    assert [g["k"] for g in geo.fixed(z, {**f1, "w": 9, "x": 1})["segs"]] == ["v", "v", "a", "v"]
    # starší verze programu vrstvy zahodí: záznam z telefonu se podle značek zase pozná
    flat = {"segs": z["segs"], "pts": z["pts"]}
    m = geo.merge(flat, goo)
    assert all(x["e"] <= y["s"] for x, y in zip(m["segs"], m["segs"][1:])) and geo.summary(d, m)["km"] == 10
    # den jen s fotkami a den bez Googlu
    ph = {"segs": [v(9, 9.1, 49.5, g=2)], "pts": []}
    assert key(geo.merge(ph, own)) == key(own) == key(geo.merge(own, ph)) and geo.merge(None, goo) == {"segs": goo["segs"], "pts": goo["pts"]}
    db = DB(TMP / "v.db")
    db.add_days({d: own})
    assert db.add_days({d: goo}) == 1 and db.add_days({d: goo}) == 0 and db.add_days({d: own}) == 0
    db.fix(f1)
    db.set_photos("od", [{"id": "od:1", "w": h(10), "la": 49.9, "lo": 16, "name": "x"}])
    assert db.day(d)["segs"][1]["m"] == "tram"


def test_jen_fotky():
    db = DB(TMP / "f.db")
    ph = [{"id": f"od:{i}", "w": W + i * 1200, "la": 49.2 + (i // 3) * .05, "lo": 16.6, "name": "x", "ref": {}} for i in range(6)]
    db.set_photos("od", ph)
    s = db.day(D)["segs"]
    assert [g["k"] for g in s] == ["v", "a", "v"] and all(g["g"] == 2 for g in s), s
    db.add_days(geo.parse(put("android2.json", android)))
    assert all(g.get("g") != 2 for g in db.day(D)["segs"])
    db.set_photos("od", [])
    assert db.day(D) and len(db.day(D)["segs"]) == 3


def test_prihlaseni():
    """Odpověď se špatným state se odmítne, správná projde."""
    import urllib.error
    import urllib.request
    seen = []

    def opener(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))

        def go():
            for st in ("spatne", q["state"]):
                try:
                    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{q['port']}/cb", data=f"code=abc&state={st}".encode()))
                    seen.append("ok")
                except urllib.error.HTTPError as e:
                    seen.append(e.code)
        threading.Thread(target=go).start()
    got, _ = cloud.browser_login(lambda p, s: f"http://x/?port={p}&state={s}", 0, opener, threading.Event(), 10)
    assert got["code"] == "abc" and seen == [400, "ok"], seen


def test_server():
    import urllib.error
    import urllib.request
    c = server.Core()
    srv = server.serve(c)
    u = f"http://127.0.0.1:{srv.server_port}"

    def code(path, **kw):
        try:
            return urllib.request.urlopen(urllib.request.Request(u + path, **kw)).status
        except urllib.error.HTTPError as e:
            return e.code
    assert code("/") == 200 and code("/../config.py") == 404 and code("/%2e%2e/config.py") == 404
    assert code("/api/state", data=b"{}") == 403 and code("/photo?id=x&k=spatne") == 403
    assert code("/api/state", data=b"{}", headers={"X-Key": c.key}) == 200
    assert code("/api/state", data=b"{}", headers={"X-Key": c.key, "Host": "zly.cz"}) == 403
    c.do_demo({})
    assert len(c.db.sums()) == 125 and c.do_day({"d": c.db.sums()[0][0]})["track"]
    srv.shutdown()


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("✔", n)
