"""OneDrive (Microsoft Graph) a pCloud: přihlášení v prohlížeči, procházení složek, náhledy a uložení databáze. Bez Qt.

Obě registrace patří Marku Chromému (stejné jako OneDrive Klient a pCloud Klient). Jsou veřejné a tajný klíč se nepoužívá.
"""
import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .config import APP, CONF, UA, write_private

OD_CLIENT = "e42f2a6e-a6ac-4eb8-8a51-2e8083291ecc"
OD_AUTH = "https://login.microsoftonline.com/common/oauth2/v2.0"
OD_SCOPE = "Files.ReadWrite offline_access"
GRAPH = os.environ.get("CASOVA_OSA_GRAPH", "https://graph.microsoft.com/v1.0")
PC_CLIENT = "FP1Y84oXQ18"
PC_REDIRECT = "http://localhost:53682/"
PC_HOSTS = ("api.pcloud.com", "eapi.pcloud.com")
PC_SCHEME = os.environ.get("CASOVA_OSA_PC_SCHEME", "https")
JS = {"Content-Type": "application/json"}
CHUNK = 16 * 327680                 # OneDrive chce násobky 320 KiB


class CloudError(Exception):
    def __init__(self, msg, code=0):
        super().__init__(msg)
        self.code, self.retry = code, None


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def request(url, data=None, headers=None, method=None, limit=400_000_000, timeout=40):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(limit), r.headers
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read(20000))
            x = j.get("error")
            m = j.get("error_description") or (x.get("message") if isinstance(x, dict) else x) or ""
        except (ValueError, AttributeError):
            m = ""
        err = CloudError(str(m).splitlines()[0] if m else f"Server odpověděl chybou {e.code}.", e.code)
        err.retry = e.headers.get("Retry-After")
        raise err from None
    except OSError as e:
        raise CloudError("Nepodařilo se připojit k internetu nebo ke cloudu.") from e


PAGE = """<!doctype html><html lang=cs><meta charset=utf-8><title>%s</title>
<body style="font:18px sans-serif;background:#0d1014;color:#e8ebf0;display:grid;place-items:center;height:90vh;text-align:center">
<div><h2 id=m>Dokončuji přihlášení…</h2>Pak se můžete vrátit do aplikace %s.</div>
<script>var q=location.hash.slice(1)||location.search.slice(1);history.replaceState(null,'','/');
fetch('/cb',{method:'POST',body:q}).then(function(r){document.getElementById('m').textContent=r.ok?'Hotovo, cloud je připojený.':'Přihlášení se nepovedlo.'})
.catch(function(){document.getElementById('m').textContent='Přihlášení se nepodařilo předat aplikaci.'})</script>""" % (APP, APP)


def browser_login(make_url, port, open_url, cancel, timeout=300):
    """Otevře přihlašovací stránku a počká na odpověď na místní adrese."""
    got, done, state = {}, threading.Event(), _b64(secrets.token_bytes(16))

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body, ctype):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if urllib.parse.urlsplit(self.path).path != "/":
                return self.send_error(404)
            return self._send(PAGE.encode(), "text/html; charset=utf-8")

        def do_POST(self):
            q = self.rfile.read(min(20000, int(self.headers.get("Content-Length") or 0))).decode()
            f = {k: v[0] for k, v in urllib.parse.parse_qs(q).items()}
            if not secrets.compare_digest(f.get("state", "").encode(), state.encode()):
                return self.send_error(400)
            got.update(f)
            self._send(b"ok", "text/plain")
            return done.set()

    try:
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    except OSError as e:
        raise CloudError(f"Port {port} pro přihlášení je obsazený. Neběží právě přihlášení v jiné aplikaci?") from e
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        open_url(make_url(srv.server_port, state))
        end = time.monotonic() + timeout
        while not done.wait(.3):
            if cancel.is_set():
                raise CloudError("Přihlášení bylo zrušeno.")
            if time.monotonic() > end:
                raise CloudError("Přihlášení nebylo dokončeno včas.")
        time.sleep(.3)
    finally:
        srv.shutdown()
        srv.server_close()
    if "error" in got:
        raise CloudError(got.get("error_description") or "Přístup nebyl povolen.")
    return got, srv.server_port


def is_image(b):
    return b[:3] == b"\xff\xd8\xff" or b[:4] in (b"\x89PNG", b"GIF8") or b[8:12] == b"WEBP"


class Service:
    has_photos = True

    def __init__(self):
        self.file = CONF / f"ucet-{self.id}.json"
        self.lock = threading.RLock()
        try:
            self.acc = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.acc = {}

    def _save(self, acc):
        self.acc = acc
        write_private(self.file, json.dumps(acc))

    def head(self, p, n):
        """Prvních n bajtů fotky. Adresa ze seznamu platí asi hodinu, pak se vyžádá nová."""
        for k in range(4):
            try:
                u = p.get("url") if k == 0 else None
                return request(u or self.file_url(p["ref"]), headers={"Range": f"bytes=0-{n - 1}"}, limit=n)[0]
            except CloudError as e:
                if k == 3 or e.code == 401 and not p.get("url"):
                    raise
                if e.code in (0, 429, 500, 502, 503, 504):
                    time.sleep(min(20, int(e.retry) if str(e.retry).isdigit() else 2 ** k))

    def original(self, ref):
        return request(self.file_url(ref), limit=60_000_000, timeout=120)[0]

    def logged(self):
        return bool(self.acc)

    def logout(self):
        self.acc = {}
        self.file.unlink(missing_ok=True)


class OneDrive(Service):
    id, title = "od", "OneDrive"

    def __init__(self):
        super().__init__()
        self._acc = (None, 0)

    def login(self, open_url, cancel):
        ver = _b64(secrets.token_bytes(48))

        def url(port, state):
            return OD_AUTH + "/authorize?" + urllib.parse.urlencode({
                "client_id": OD_CLIENT, "response_type": "code", "redirect_uri": f"http://localhost:{port}", "response_mode": "query",
                "scope": OD_SCOPE, "state": state, "code_challenge": _b64(hashlib.sha256(ver.encode()).digest()),
                "code_challenge_method": "S256", "prompt": "select_account"})
        q, port = browser_login(url, 0, open_url, cancel)
        t = self._token({"grant_type": "authorization_code", "code": q.get("code", ""), "redirect_uri": f"http://localhost:{port}", "code_verifier": ver})
        self._save({"refresh": t["refresh_token"], "user": ""})
        u = (self.api("/me/drive?$select=owner").get("owner") or {}).get("user") or {}
        self._save({**self.acc, "user": u.get("email") or u.get("displayName") or ""})

    def _token(self, d):
        body = urllib.parse.urlencode({"client_id": OD_CLIENT, "scope": OD_SCOPE, **d}).encode()
        t = json.loads(request(OD_AUTH + "/token", body)[0])
        self._acc = (t["access_token"], time.time() + int(t.get("expires_in", 3600)) - 120)
        return t

    def token(self):
        with self.lock:
            if not self.acc:
                raise CloudError("OneDrive není připojený.", 401)
            if time.time() > self._acc[1]:
                try:
                    t = self._token({"grant_type": "refresh_token", "refresh_token": self.acc["refresh"]})
                except CloudError as e:
                    if e.code == 400:
                        raise CloudError("Přihlášení k OneDrivu vypršelo, připojte ho znovu.", 401) from e
                    raise
                if t.get("refresh_token"):
                    self._save({**self.acc, "refresh": t["refresh_token"]})
            return self._acc[0]

    def api(self, url, data=None, method=None, headers=None):
        u = url if url.startswith(GRAPH + "/") else GRAPH + url
        for n in range(4):
            try:
                b, _ = request(u, data, {"Authorization": "Bearer " + self.token(), **(headers or {})}, method)
                return json.loads(b or b"{}")
            except CloudError as e:
                if e.code == 401 and n == 0 and self.acc:
                    self._acc = (None, 0)
                elif e.code in (429, 503, 504) and n < 3:
                    time.sleep(min(30, int(e.retry) if str(e.retry).isdigit() else 2 ** n))
                else:
                    raise
        raise CloudError("OneDrive neodpovídá.")

    @staticmethod
    def _p(path):
        """Adresa položky; u cesty končí dvojtečkou, aby šlo připojit /children apod."""
        p = "/".join(x for x in path.split("/") if x)
        return "/me/drive/root:/" + urllib.parse.quote(p) + ":" if p else "/me/drive/root"

    def _pages(self, url):
        while url:
            d = self.api(url)
            yield from d.get("value", [])
            url = d.get("@odata.nextLink")

    def folders(self, path):
        return sorted((i["name"] for i in self._pages(self._p(path) + "/children?$top=500&$select=name,folder") if "folder" in i), key=str.lower)

    def photos(self, path, tick, cancel):
        """Všechny fotky a videa pod složkou.

        OneDrive u osobních účtů často vrací photo i location prázdné (0, 0). Kde údaj chybí, přečte se ze začátku souboru (head).
        Bez $select, jen tak seznam obsahuje i adresy ke stažení.
        """
        todo, sel = [self.api(self._p(path) + "?$select=id")["id"]], "$top=200"
        while todo:
            for i in self._pages(f"/me/drive/items/{todo.pop()}/children?{sel}"):
                if cancel.is_set():
                    raise CloudError("Zrušeno.")
                if "folder" in i:
                    todo.append(i["id"])
                    continue
                mime = (i.get("file") or {}).get("mimeType") or ""
                if mime.startswith(("image/", "video/")):
                    loc = i.get("location") or {}
                    tick()
                    la, lo, taken = loc.get("latitude"), loc.get("longitude"), (i.get("photo") or {}).get("takenDateTime")
                    if not la and not lo:
                        la = lo = None
                    yield {"id": i["id"], "name": i["name"], "video": mime.startswith("video/"), "taken": taken, "la": la, "lo": lo,
                           "ref": {"id": i["id"], "web": i.get("webUrl"), "hash": ((i.get("file") or {}).get("hashes") or {}).get("quickXorHash") or i.get("cTag") or ""},
                           "head": not taken or la is None, "url": i.get("@microsoft.graph.downloadUrl")}

    def file_url(self, ref):
        u = self.api(f"/me/drive/items/{ref['id']}").get("@microsoft.graph.downloadUrl")
        if not u:
            raise CloudError("Soubor nejde stáhnout.", 404)
        return u

    def thumb(self, ref, big):
        want, std = ("c1600x1600", ("large", "medium")) if big else ("c400x400", ("medium", "large", "small"))
        for q in (f"?select={want}", ""):
            try:
                v = (self.api(f"/me/drive/items/{ref['id']}/thumbnails{q}").get("value") or [{}])[0]
            except CloudError as e:
                if e.code == 401:
                    raise
                continue
            for k in (want, *std):
                if (v.get(k) or {}).get("url"):
                    try:
                        b = request(v[k]["url"], limit=30_000_000)[0]
                    except CloudError:
                        continue
                    if is_image(b):
                        return b
        raise CloudError("Náhled není k dispozici.", 404)

    # -- soubor databáze
    def stat(self, path):
        """Označení verze souboru nebo složky, None když neexistuje."""
        try:
            i = self.api(self._p(path) + "?$select=id,cTag,eTag")
            return i.get("cTag") or i.get("eTag") or i["id"]
        except CloudError as e:
            if e.code == 404:
                return None
            raise

    def download(self, path):
        u = self.api(self._p(path)).get("@microsoft.graph.downloadUrl")
        if not u:
            raise CloudError("Databázi se nepodařilo stáhnout.")
        return request(u, timeout=120)[0]

    def mkdir(self, path):
        cur = ""
        for part in [x for x in path.split("/") if x]:
            nxt = f"{cur}/{part}".strip("/")
            if self.stat(nxt) is None:
                self.api(self._p(cur) + "/children", json.dumps({"name": part, "folder": {}, "@microsoft.graph.conflictBehavior": "fail"}).encode(), "POST", JS)
            cur = nxt

    def upload(self, folder, name, data):
        self.mkdir(folder)
        p = self._p(f"{folder}/{name}")
        if len(data) < 3_500_000:
            self.api(p + "/content", data, "PUT", {"Content-Type": "application/octet-stream"})
        else:
            s = self.api(p + "/createUploadSession", json.dumps({"item": {"@microsoft.graph.conflictBehavior": "replace"}}).encode(), "POST", JS)
            for a in range(0, len(data), CHUNK):
                b = data[a:a + CHUNK]
                request(s["uploadUrl"], b, {"Content-Range": f"bytes {a}-{a + len(b) - 1}/{len(data)}", "Content-Type": "application/octet-stream"}, "PUT", timeout=300)
        return self.stat(f"{folder}/{name}")


class PCloud(Service):
    id, title = "pc", "pCloud"

    def login(self, open_url, cancel):
        def url(_port, state):
            return "https://my.pcloud.com/oauth2/authorize?" + urllib.parse.urlencode(
                {"client_id": PC_CLIENT, "response_type": "token", "redirect_uri": PC_REDIRECT, "state": state})
        q, _ = browser_login(url, 53682, open_url, cancel)
        host = q.get("hostname") or PC_HOSTS[q.get("locationid") == "2"]
        if host not in PC_HOSTS or not q.get("access_token"):
            raise CloudError("pCloud nevrátil platné přihlášení.")
        self._save({"token": q["access_token"], "host": host, "user": ""})
        try:
            self._save({**self.acc, "user": self.api("userinfo").get("email", "")})
        except CloudError:
            self.logout()
            raise

    def api(self, method, **kw):
        if not self.acc:
            raise CloudError("pCloud není připojený.", 401)
        body = urllib.parse.urlencode({"access_token": self.acc["token"], **kw}).encode()
        for n in range(4):
            d = json.loads(request(f"{PC_SCHEME}://{self.acc['host']}/{method}", body, timeout=120)[0])
            r = d.get("result", -1)
            if r == 0:
                return d
            if r in (4000, 5000, 5001) and n < 3:
                time.sleep(2 ** n)
                continue
            if r in (1000, 2000, 2094, 2095):
                raise CloudError("Přihlášení k pCloudu vypršelo, připojte ho znovu.", 401)
            raise CloudError(d.get("error") or f"pCloud: chyba {r}", 404 if r in (2002, 2005, 2009, 2010, 2055) else r)
        raise CloudError("pCloud neodpovídá.")

    @staticmethod
    def _p(path):
        return "/" + "/".join(x for x in path.split("/") if x)

    def folders(self, path):
        c = self.api("listfolder", path=self._p(path), nofiles=1)["metadata"].get("contents", [])
        return sorted((i["name"] for i in c if i.get("isfolder")), key=str.lower)

    def photos(self, path, tick, cancel):
        """Seznam fotek. pCloud nevrací čas pořízení ani polohu, ty se pak čtou ze začátku souboru (head)."""
        todo = [self.api("listfolder", path=self._p(path), recursive=1)["metadata"]]
        while todo:
            for i in todo.pop().get("contents", []):
                if cancel.is_set():
                    raise CloudError("Zrušeno.")
                if i.get("isfolder"):
                    todo.append(i)
                elif i.get("category") in (1, 2):
                    tick()
                    yield {"id": str(i["fileid"]), "name": i["name"], "video": i["category"] == 2, "taken": None, "la": None, "lo": None,
                           "ref": {"id": i["fileid"], "hash": str(i.get("hash", ""))}, "head": True}

    def file_url(self, ref):
        return self._link(ref["id"])

    def _link(self, fileid):
        d = self.api("getfilelink", fileid=fileid)
        return f"{PC_SCHEME}://{d['hosts'][0]}{d['path']}"

    def thumb(self, ref, big):
        body = urllib.parse.urlencode({"access_token": self.acc.get("token", ""), "fileid": ref["id"], "size": "1600x1024" if big else "400x400"}).encode()      # pCloud: výška nejvýš 1024
        b, _ = request(f"{PC_SCHEME}://{self.acc.get('host', PC_HOSTS[0])}/getthumb", body, limit=30_000_000)
        if not is_image(b):
            raise CloudError("Náhled není k dispozici.", 404)
        return b

    def stat(self, path):
        try:
            m = self.api("stat", path=self._p(path))["metadata"]
            return str(m.get("hash") or m.get("modified"))
        except CloudError as e:
            if e.code == 404:
                return None
            raise

    def download(self, path):
        return request(self._link(self.api("stat", path=self._p(path))["metadata"]["fileid"]), timeout=120)[0]

    def mkdir(self, path):
        """Založí celou cestu a vrátí číslo poslední složky."""
        fid, cur = 0, ""
        for part in [x for x in path.split("/") if x]:
            cur += "/" + part
            fid = self.api("createfolderifnotexists", path=cur)["metadata"]["folderid"]
        return fid

    def upload(self, folder, name, data):
        fid = self.mkdir(folder)
        bd = "----casovaosa" + secrets.token_hex(12)
        body = (f"--{bd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{bd}--\r\n".encode()
        q = urllib.parse.urlencode({"folderid": fid, "filename": name, "nopartial": 1, "access_token": self.acc["token"]})
        d = json.loads(request(f"{PC_SCHEME}://{self.acc['host']}/uploadfile?{q}", body, {"Content-Type": f"multipart/form-data; boundary={bd}"}, "POST", timeout=600)[0])
        if d.get("result") != 0:
            raise CloudError(d.get("error") or "Databázi se nepodařilo nahrát.")
        return self.stat(f"{folder}/{name}")


class Dav(Service):
    """Vlastní server: Nextcloud, NAS nebo jiný WebDAV. Slouží jen pro databázi."""
    id, title, has_photos = "dav", "Server (WebDAV)", False

    def login(self, url, user, password):
        url = url.strip().rstrip("/")
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname or u.username:
            raise CloudError("Adresa serveru musí začínat https://")
        if u.scheme == "http" and not is_lan(u.hostname):
            raise CloudError("Přes nezabezpečené http jde připojit jen server v domácí síti. Použijte https://")
        old, self.acc = self.acc, {"url": url, "user": user, "password": password}
        try:
            self.folders("")
        except CloudError:
            self.acc = old
            raise
        self._save(self.acc)

    def req(self, path, method="GET", data=None, headers=None, timeout=60):
        if not self.acc:
            raise CloudError("Server není připojený.", 401)
        p = "/".join(urllib.parse.quote(x) for x in path.split("/") if x)
        p += "/" if p and path.endswith("/") else ""
        a = base64.b64encode(f"{self.acc['user']}:{self.acc['password']}".encode()).decode()
        try:
            return request(f"{self.acc['url']}/{p}", data, {"Authorization": "Basic " + a, **(headers or {})}, method, timeout=timeout)
        except CloudError as e:
            if e.code in (401, 403):
                raise CloudError("Server odmítl jméno nebo heslo.", e.code) from e
            raise

    def folders(self, path):
        q = b'<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>'
        b, _ = self.req(path + "/", "PROPFIND", q, {"Depth": "1", "Content-Type": "application/xml; charset=utf-8"})
        try:
            if b"<!DOCTYPE" in b[:2000]:
                raise ET.ParseError
            root = ET.fromstring(b)
        except ET.ParseError as e:
            raise CloudError("Na této adrese není WebDAV.") from e
        me = [x for x in (urllib.parse.unquote(urllib.parse.urlsplit(self.acc["url"]).path) + "/" + path).split("/") if x]
        out = []
        for r in root.iter("{DAV:}response"):
            h = [x for x in urllib.parse.unquote(urllib.parse.urlsplit(r.findtext("{DAV:}href") or "").path).split("/") if x]
            if h != me and h and r.find(".//{DAV:}collection") is not None:
                out.append(h[-1])
        return sorted(out, key=str.lower)

    def stat(self, path):
        try:
            _, h = self.req(path, "HEAD")
            return h.get("ETag") or h.get("Last-Modified") or "?"
        except CloudError as e:
            if e.code == 404:
                return None
            raise

    def download(self, path):
        return self.req(path, timeout=300)[0]

    def mkdir(self, path):
        cur = ""
        for part in [x for x in path.split("/") if x]:
            cur = f"{cur}/{part}".strip("/")
            try:
                self.req(cur + "/", "MKCOL")
            except CloudError as e:
                if e.code not in (405, 301, 403) or e.code == 403 and self.stat(cur) is None:      # 405 = už existuje
                    raise

    def upload(self, folder, name, data):
        self.mkdir(folder)
        self.req(f"{folder}/{name}", "PUT", data, {"Content-Type": "application/octet-stream"}, timeout=600)
        return self.stat(f"{folder}/{name}")


def is_lan(h):
    return h == "localhost" or "." not in h or h.endswith((".local", ".lan", ".home.arpa")) or bool(re.match(r"(10|127|192\.168|172\.(1[6-9]|2\d|3[01]))\.[\d.]+$", h))


def services():
    return {s.id: s for s in (OneDrive(), PCloud(), Dav())}
