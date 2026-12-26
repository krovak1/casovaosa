"""Verze, cesty a nastavení aplikace Časová osa."""
import json
import os
import sys
import threading
from pathlib import Path

VERSION = "1.2.2"
APP = "Časová osa"
SLUG = "casova-osa"
REPO = "https://github.com/krovak1/casovaosa"
UA = f"CasovaOsa/{VERSION} (+{REPO})"
CLOUD_DIR = "Moje Dokumenty/Databaze/casovaosa"
CLOUD_FILE = "casovaosa.db"

if os.environ.get("CASOVA_OSA_HOME"):
    DATA = CONF = CACHE = Path(os.environ["CASOVA_OSA_HOME"])
elif sys.platform == "win32":
    DATA = CONF = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "CasovaOsa"
    CACHE = DATA / "cache"
else:
    DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / SLUG
    CONF = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / SLUG
    CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / SLUG
for _d in (DATA, CONF, CACHE):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULTS = {"theme": "dark", "dirs": {}, "autosync": "",      # výchozí cloud: "" = ještě nevybraný, "off" = vypnuto
            "folders": {}, "names": True, "wiki": True}
_lock = threading.RLock()


def write_private(path, text):
    """Zapíše soubor čitelný jen pro přihlášeného uživatele."""
    tmp = Path(str(path) + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    tmp.replace(path)


def load():
    try:
        return {**DEFAULTS, **json.loads((CONF / "nastaveni.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return json.loads(json.dumps(DEFAULTS))


def db_dir(sid):
    """Složka databáze v daném cloudu; dokud si ji uživatel nevybere, platí výchozí."""
    s = load()
    return s["dirs"].get(sid, s.get("cloud_dir", CLOUD_DIR)).strip("/")


def update(**kw):
    with _lock:
        s = {**load(), **kw}
        write_private(CONF / "nastaveni.json", json.dumps(s, ensure_ascii=False, indent=1))
        return s
